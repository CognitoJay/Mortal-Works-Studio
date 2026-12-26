"""Recover orientation from a compact portrait when feet and shoulders are absent.

Search a few views of the full head. Quarter turns reuse each projection and
keep the measured depth surface in registration. Confirm promising directions
in new, upright views before sending them to the normal anatomy solver.
"""
from itertools import product
from dataclasses import replace
import numpy as np
from scipy.spatial.transform import Rotation
from surface import unit,length,bounds,Frame,Survey
from orientation import sample,local_axes,working_view,restore,nearest,reversed_surface,FLIP
from landmarks import inspect_hypothesis,orient,clay_depth,locate
from raster import render
from anatomy import classify

def compact(parts):
    x=sample(parts,5077)
    if x is None:return False
    eig,directions=np.linalg.eigh(np.cov(x.T))
    if eig[-1]<1.e-12 or eig[1]<.16*eig[-1]:return False
    span=np.ptp(x@directions,axis=0)
    return bool(eig[0]>.15*eig[2] or span[0]>.351*span[2] and eig[1]>.235*eig[-1])

def axes_list(base):
    used=[]
    for source in [np.eye(3),base]:
        for sign in [1,-1]:
            yield_axes=source@np.diag([sign,1.,sign])
            if not used or max(yield_axes[:,2]@axis for axis in used)<.996:
                used.append(yield_axes[:,2])
                yield yield_axes
    # Axial, corner and edge views cover any orientation with a second
    # nearby perspective available when the first is foreshortened.
    for count in (1,3,2):
        for v in product((-1.,0.,1.),repeat=3):
            if np.count_nonzero(v)!=count:continue
            front=unit(np.array(v))
            if max(front@axis for axis in used)>.996:continue
            up=[0.,1.,0.] if abs(front[1])<.92 else [0.,0.,1.]
            used.append(front)
            yield orient(front,up)

def snap(basis,base):
    # Keep an authored orientation when it agrees with the facial plane.
    for anchor in [np.eye(3),base]:
        up=nearest(anchor,basis[:,1])
        right=nearest(anchor,basis[:,0])
        if basis[:,1]@up>.976 and basis[:,0]@right>.981:
            return np.column_stack((right,up,np.cross(right,up))),True
    return basis,False

def coarse(parts,base,detector):
    hypotheses=[]
    turns=[Rotation.from_euler('z',-k*np.pi*.5).as_matrix() for k in range(4)]
    for i,axes in enumerate(axes_list(base)):
        lo,hi=bounds(parts,axes)
        size=hi-lo
        scale=max(size[:2])/145.
        if scale<1.e-12:continue
        frame=Frame(axes@((hi+lo)*.5),axes,scale)
        s=render(parts,frame,span=160.,size=(312,312))
        for k in range(4):
            p=Frame(frame.origin,axes@turns[k],scale)
            view=Survey(p,np.rot90(s.rgb,k),np.rot90(s.depth,k),s.pitch)
            items=detector.observe(view.rgb)
            for uv,pose in items:
                if not np.isfinite(pose).all():continue
                h=inspect_hypothesis(view,uv)
                if not h or h.score<.52:continue
                span=max(size[:2])/h.frame.scale
                if span<57. or span>308.:continue
                # A face needs a brow, lower lip and chin below the eyes,
                # with the nose near the centreline of the measured relief.
                if abs(h.marks[152,1])<30.:continue
                if abs(pose[2,2])<.46:continue
                raw=p.axes@Rotation.from_matrix(pose).as_matrix()
                basis,fixed=snap(raw,base)
                rank=h.score+.13*pose[2,2]+.12*fixed-.15*max(0.,span/170.-1.)
                hypotheses.append((rank,basis,h,fixed,i,k))
                if fixed and rank>1.04 and pose[2,2]>.94 and i<4:
                    yield hypotheses.pop()
            if hypotheses and len(hypotheses)>=4:break
        if hypotheses and (len(hypotheses)>=4 or i in (5,13)):
            yield from sorted(hypotheses,key=lambda r:-r[0])
            hypotheses=[]
    yield from sorted(hypotheses,key=lambda r:-r[0])

def refine(parts,basis,candidate,detector):
    # Recover a more frontal eye plane and camera pitch from a second
    # observation. Depth fitting in the final solver handles residual yaw.
    for _ in range(2):
        view=render(parts,Frame(candidate.frame.origin,basis,candidate.frame.scale),span=164.,size=(352,352))
        estimates=[]
        for uv,pose in detector.observe(view.rgb):
            h=inspect_hypothesis(view,uv)
            if h and length(candidate.frame.local(h.frame.origin))<14.:
                estimates.append((h.score,pose,h))
        if not estimates:break
        _,pose,candidate=max(estimates,key=lambda r:r[0])
        r=Rotation.from_matrix(pose)
        if r.magnitude()<.018 or r.magnitude()>.53:break
        basis=basis@r.as_matrix()
    return basis

def search(parts,detector,profile):
    if not hasattr(detector,'observe') or not compact(parts):return
    # A face-only surface can look like a different person or a limb
    # when viewed through the back of the exposed mask.
    import head_relief
    mean=sum(q.n.astype(float).sum(0) for q in parts)/sum(len(q.n) for q in parts)
    mask=length(mean)>.39
    if mask:
        fit=head_relief.search(parts,detector,profile)
        if fit:return fit
    found=portrait(parts,detector,profile) if profile!='animal' else None
    if found:
        s,f=found
        if f['profile']=='human' and f['nose'][2]>7.2 and f['quality']['strength']>.17:return found
    return found if mask else head_relief.search(parts,detector,profile) or found

def portrait(parts,detector,profile):
    base=local_axes(parts)
    base=base@np.diag([np.linalg.det(base),1.,1.])
    negative=reversed_surface(parts)
    tested=[];best=None
    for rank,basis,h,fixed,idx,turn in coarse(parts,base,detector):
        if any(np.linalg.norm(basis-a)<.28 for a in tested):continue
        if len(tested)>=6:break
        tested.append(basis)
        if not fixed:basis=refine(parts,basis,h,detector)
        if negative:basis=basis@FLIP
        subset=working_view(parts,basis)
        found=locate(subset,detector,'+Z','+Y')
        if not found or found.evidence.get('additional_faces'):continue
        try:s,f=classify(subset,found,profile)
        except ValueError:continue
        ev=found.evidence
        agreement=ev.get('consensus',0)>=2 and ev.get('lip_disagreement',100)<5.5
        value=found.score+.16*agreement+.05*fixed+.1*min(1.,f['quality'].get('strength',0.))
        size=max(bounds(subset)[1]-bounds(subset)[0])/s.frame.scale
        if size>317. or size<57.:continue
        if value<.815:continue
        if best is None or value>best[0]:
            f['evidence'].update(portrait_view=idx,portrait_turn=turn,axes_confirmed=fixed)
            best=(value,restore(parts,s,f,basis,'portrait camera',value))
        if value>1.06 and agreement:break
    return best[1] if best else None
