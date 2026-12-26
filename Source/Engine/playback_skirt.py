"""Fit an independent skirt to a short motion export on a playback copy.

Only the existing four joint channels can exchange mass. Preserve the whole
neutral mesh, body, skeleton and animation. Reject changes that move the
support plane or worsen a clip's quality checks.
"""
import hashlib
import json

import numpy as np
from numba import njit
from scipy.optimize import minimize
from scipy.spatial.transform import Rotation

import garment_motion as gm
from garment_contact import _direction, penetrates
from garment_fit import Surface
from garment_lower import LegPanel
from garment_stitch import pose_loss
from motion import BASIS, fk, skin
from playback_garment import meshes


class _MotionPanel(LegPanel):
    def configs(self):
        yield 'rest',np.tile(np.eye(3),(len(self.points),1,1)),self.points
        for i,pose in enumerate(self.fit['recorded']):
            yield str(i),*pose


def _select(poses,names,count=26):
    # Farthest-point selection in joint space retains both leg swings,
    # including asymmetrical poses and the instant the feet pass.
    ids=[i for i,k in enumerate(names) if k.partition('.')[0] in ('thigh','shin','spine','foot')]
    mass=np.array([1.35 if names[i].startswith('thigh') else
                   .74 if names[i].startswith('shin') else .48 for i in ids])
    features=((poses[:,ids]-np.eye(3))*mass[None,:,None,None]).reshape(len(poses),-1)
    score=(features**2).sum(1)
    out=[]
    for _ in range(count):
        i=int(np.argmax(score))
        if score[i]<.005:
            break
        out.append(i)
        score=np.minimum(score,((features-features[i])**2).sum(1))
    return out


def _rotations(actor,names):
    joints=actor.doc['skins'][0]['joints']
    if [actor.doc['nodes'][i]['name'] for i in joints]!=names:
        return
    clips=actor.doc['animations']
    if not 1<=len(clips)<=4:
        return
    paths=[]
    spans={}
    first=0
    for clip in clips:
        times=actor.array(clip['samplers'][0]['input']).ravel()
        if len(times)<3 or first+len(times)>320 or clip['name'] in spans:
            return
        pose=np.broadcast_to(np.eye(3),(len(times),len(names),3,3)).copy()
        for entry in clip['channels']:
            target=entry['target']
            if target['path']!='rotation':
                continue
            sampler=clip['samplers'][entry['sampler']]
            if not np.array_equal(times,actor.array(sampler['input']).ravel()):
                return
            i=joints.index(target['node'])
            rotation=Rotation.from_quat(actor.array(sampler['output'])).as_matrix()
            pose[:,i]=BASIS.T@rotation@BASIS
        paths.append(pose)
        spans[clip['name']]=slice(first,first+len(times))
        first+=len(times)
    poses=np.concatenate(paths)
    # A single static four-joint fit cannot represent kneeling or a deep
    # squat and also clear the legs on opposite strides.
    legs=[i for i,n in enumerate(names) if n.partition('.')[0] in ('thigh','shin')]
    if not legs or np.trace(poses[:,legs],axis1=-2,axis2=-1).min()<1.35:
        return
    return poses,spans


def _supports(panel,j,w,sf,pressure):
    """Keep every key's swinging hem close to its previous low point."""
    terms=[]
    p=panel.v
    idx=np.flatnonzero(p[:,2]<p[:,2].min()+panel.h*.15)
    scale=panel.scale
    original_j,original_w=panel.j[idx],panel.w[idx]
    for r,m in panel.fit['support']:
        axis=r[:,2]
        off=m[:,2]-(axis*panel.points).sum(1)
        def individual(k):
            return np.einsum('ncj,nj->nc',axis[k],p[idx])+off[k]
        old=(individual(original_j)*original_w).sum(1)
        mass=individual(j[idx])
        height=(mass*w[idx]).sum(1)
        near=np.flatnonzero((height<old.min()+.025)|(old<old.min()+.010))
        primary=np.argmin(old)
        rows=np.r_[idx[near],idx[primary]]
        dirs=(mass[:,1:]-mass[:,:1])/sf[idx]*scale
        rhs=(old.min()-height)*scale
        terms.append((rows,np.vstack([dirs[near],-dirs[primary]]),
                      np.r_[rhs[near],-rhs[primary]],np.full(len(rows),float(pressure))))
    return [np.concatenate(a,axis=0) for a in zip(*terms)]


def _adjust(panel,j,w,pressure):
    """Linearize vertex displacement around the current weights."""
    p,t,s=panel.v,panel.tri,panel.scale
    order=np.argsort(-w,axis=1,kind='stable')
    j=np.take_along_axis(j,order,axis=1)
    w=np.take_along_axis(w,order,axis=1).astype(float)
    sf=np.full((len(p),3),2.)
    edges=np.unique(np.sort(t[:,[[0,1],[0,2],[1,2]]].reshape(-1,2),axis=1),axis=0)
    lengths=gm.norm(p[edges[:,0]]-p[edges[:,1]])*s
    stiffness=.50*(6./np.maximum(3.,lengths))**2
    area=gm.norm(gm.faces(p*s,t))
    weight=np.where(area<1.e-7,0.,12000.)
    data=[]
    for name,mesh,r,m in panel.probes:
        posed=skin(p,panel.points,j,w,r,m)
        off=m-np.einsum('nij,nj->ni',r,panel.points)
        each=np.einsum('ncij,nj->nci',r[j],p)+off[j]
        dirs=(each[:,1:]-each[:,:1])*s
        dirs[w[:,1:]<1.e-6]=0.
        sf=np.maximum(sf,gm.norm(dirs))
        R=np.einsum('nj,njik->nik',w,r[j])
        data.append((mesh,posed,dirs,gm.cofactor(R[t].mean(1))))
    terms=[]
    margin=1.30
    # Share the same signed-normal, strain and edge pressure objective as
    # a sewn sleeve. Pin its three XYZ variables and omit the stitch terms.
    links=np.empty((0,4),int)
    empty=np.empty(0)
    pairs=np.empty((0,2,3),int)
    axes=np.empty((0,3))
    for mesh,pose,dirs,n in data:
        sens=np.zeros((len(p),6,3))
        sens[:,:3]=dirs/sf[:,:,None]
        _,_,_,normal,g=mesh.project(pose)
        ed=edges[g[edges].min(1)<.022]
        mid=pose[ed].mean(1)
        _,_,_,en,eg=mesh.project(mid)
        ok=eg*s<7.
        es,en,eg=ed[ok],en[ok],eg[ok]
        eg=eg*s-margin-np.einsum('nj,nj->n',mid[ok]*s,en)
        terms.append((np.arange(len(p)),pose*s,sens,normal,g*s-margin,t,n,area,weight,
                      edges,stiffness,links,empty,empty,0.,es,en,eg,pairs,axes,empty))
    enabled=(w[:,1:]>1.e-6)&(sf>2.)
    lo=-np.minimum(w[:,1:],.18)*sf
    hi=np.minimum(w[:,:1]/np.maximum(enabled.sum(1,keepdims=True),1),.18)*sf
    bounds=np.stack([lo,hi],axis=2)[enabled]
    if not len(bounds):
        return j,w
    base=p*s
    support=_supports(panel,j,w,sf,pressure)
    def objective(z):
        x=np.zeros((len(p),6))
        x[:,:3][enabled]=z
        grad=x*.009
        value=(x*grad).sum()
        value+=gm.linear_energy(x,grad,*support)
        hb=np.zeros_like(base)
        for term in terms:
            value+=pose_loss(x,grad,base,hb,*term)
        return value*.5,grad[:,:3][enabled]
    opt=minimize(objective,np.zeros(len(bounds)),jac=True,bounds=bounds,method='L-BFGS-B',
                 options=dict(maxiter=170,ftol=1.e-8,maxcor=8))
    delta=np.zeros_like(sf)
    delta[enabled]=opt.x
    delta/=sf
    w[:,1:]+=delta
    w[:,0]-=delta.sum(1)
    w=np.maximum(w,0.)
    w/=w.sum(1,keepdims=True)
    return j,w.astype('f4')


@njit(cache=True)
def _bounds(v,t,index):
    bounds = np.empty((len(index),2,3))
    for i in range(len(index)-1,-1,-1):
        a,b,axis = index[i]
        for k in range(3):
            if axis==-1:
                lo,hi = np.inf,-np.inf
                for s in range(a,b):
                    for c in range(3):
                        x = v[t[s,c],k]
                        lo = min(lo,x)
                        hi = max(hi,x)
            else:
                lo = min(bounds[a,0,k],bounds[b,0,k])
                hi = max(bounds[a,1,k],bounds[b,1,k])
            bounds[i,0,k],bounds[i,1,k] = lo,hi
    return bounds


@njit(cache=True)
def _crossing(v,tri,w,faces,bounds,index,self_test):
    stack = np.empty(64,'i4')
    lo = np.zeros(3)
    hi = np.zeros(3)
    count = 0
    for i in range(len(tri)):
        ia,ib,ic = tri[i]
        a,b,c = v[ia],v[ib],v[ic]
        for axis in range(3):
            lo[axis] = min(a[axis],b[axis],c[axis])
            hi[axis] = max(a[axis],b[axis],c[axis])
        stack[0] = 0
        top = 1
        while top:
            top -= 1
            node = stack[top]
            if (bounds[node,1,0]<lo[0] or bounds[node,0,0]>hi[0] or
                bounds[node,1,1]<lo[1] or bounds[node,0,1]>hi[1] or
                bounds[node,1,2]<lo[2] or bounds[node,0,2]>hi[2]):
                continue
            first,last,split = index[node]
            if split>=0:
                stack[top],stack[top+1] = first,last
                top += 2
                continue
            for j in range(first,last):
                if self_test and j<=i:
                    continue
                u,t,r = faces[j]
                if self_test and (u in (ia,ib,ic) or t in (ia,ib,ic) or r in (ia,ib,ic)):
                    continue
                d,e,f = w[u],w[t],w[r]
                skip = False
                for axis in range(3):
                    if (max(d[axis],e[axis],f[axis])<lo[axis] or
                        min(d[axis],e[axis],f[axis])>hi[axis]):
                        skip = True
                        break
                if skip:
                    continue
                if _direction(a,b,c,d,e,f) or _direction(d,e,f,a,b,c):
                    count += 1
    return count


_FIELDS=('skin','self','severe','reversed')


def _stats(values):
    return {key:dict(sum=int(v.sum()),peak=int(v.max()),frames=int((v>0).sum()))
            for key,v in zip(_FIELDS,values.T)}


def _compare(panel,frames,spans,body,j,w):
    """Check every exported rotation key, before and after, per clip."""
    p,t=panel.v,panel.tri
    cloth=Surface(p,t)
    ct,ci=cloth.tri,cloth.index
    bt,bi=body.tri,body.index
    grades=[]
    shift=0.
    for r,m in frames:
        b=skin(body.vertices,panel.points,panel.J,panel.W,r,m)
        bounds=_bounds(b,bt,bi)
        scores=[]
        base=None
        for bones,mass in [(panel.j,panel.w),(j,w)]:
            v=skin(p,panel.points,bones,mass,r,m)
            lower=min(b[:,2].min(),v[:,2].min())
            if base is None:
                base=lower
            else:
                shift=max(shift,abs(lower-base))
            R=np.einsum('nj,njik->nik',mass,r[bones])
            bad,flipped=gm._diagnose(p,v,t,R)
            skin_hits=_crossing(v,ct,b,bt,bounds,bi,False)
            folds=_crossing(v,ct,v,ct,_bounds(v,ct,ci),ci,True)
            scores.append([skin_hits,folds,bad,flipped])
        grades.append(scores)
    before,after=np.asarray(grades).transpose(1,0,2)
    # A key that was clear must remain clear in each individual category.
    keep=not np.any((before==0)&(after!=0))
    for start in spans.values():
        left,right=_stats(before[start]),_stats(after[start])
        if any(right[k][key]>left[k][key] for k in _FIELDS for key in left[k]):
            keep=False
    if shift>panel.h*.0003 or after[:,0].sum()>=before[:,0].sum()*.8:
        keep=False
    return dict(applied=bool(keep),frames=len(frames),samples=len(panel.probes)-1,
                floor_change_mm=round(float(shift)*1000.,4),before=_stats(before),after=_stats(after))


def _unique(v,t,j,w):
    points,first,ids=np.unique(v,axis=0,return_index=True,return_inverse=True)
    if not np.array_equal(j,j[first[ids]]) or not np.array_equal(w,w[first[ids]]):
        raise ValueError('Split skin at a shared garment point')
    return points,ids[t].astype('i4'),j[first],w[first],ids


def _candidate(actor,fit,body,skirt,poses,spans,chosen):
    bv,bt,bj,bw,_=_unique(*meshes(actor,body))
    p,t,j,w,ids=_unique(*meshes(actor,[skirt]))
    if not 300<=len(p)<=6000 or not 300<=len(t)<=12000 or len(bv)>95000:
        return {},None,None
    names=fit['roles'].tolist()
    h=np.ptp(bv[:,2])
    active=np.array([key.partition('.')[0] in ('pelvis','spine','chest','shin','thigh',
                      'foot','toe','kneeSupport','kneeQuarterSupport','kneeThreeQuarterSupport')
                     for key in names])
    dominant=bj[np.arange(len(bj)),np.argmax(bw,axis=1)]
    leg=Surface(bv,bt[active[dominant][bt].any(1)])
    frames=[fk(fit['world_cm']*.01,fit['parent'],pose) for pose in poses]
    selected=dict(fit,recorded=[frames[i] for i in chosen],support=frames)
    panel=_MotionPanel(p,p,p,t,leg,h,selected,bj,bw,j,w,False)
    if not any(penetrates(skin(p,panel.points,j,w,r,m),t,mesh)
               for _,mesh,r,m in panel.probes[1:]):
        return {},None,None
    jj,ww=j,w
    # Let the cloth first move away from the legs, then bring the lower
    # envelope back to the support plane that the motion export used.
    for pressure in (900.,2400.,8800.,28000.,95000.,210000.):
        jj,ww=_adjust(panel,jj,ww,pressure)
    if not np.isfinite(ww).all() or ww.min()<0 or np.max(abs(ww.sum(1)-1.))>1.e-5:
        return {},None,None
    if np.any(jj<0) or np.any(jj>=len(names)):
        return {},None,None
    # Retain part of the original swing. Transfer the result back to the
    # original channel order so no previously unused joint can be added.
    proposed=((j[:,:,None]==jj[:,None,:])*ww[:,None,:]).sum(2)
    proposed[w==0.]=0.
    ww=(.36*w+.64*proposed).astype('f4')
    jj=j
    if np.max(abs(ww.sum(1)-1.))>1.e-5 or gm.mass_change(j,w,jj,ww).max()>.50:
        return {},None,None
    verdict=_compare(panel,frames,spans,Surface(bv,bt),jj,ww)
    return verdict,jj[ids],ww[ids]


def refine(actor,fit,folder):
    """Restrict this playback pass to a fitted separate skirt on a body."""
    if not (folder/'surfaces.json').is_file() or not (folder/'fit.json').is_file():
        return {}
    rows=json.loads((folder/'surfaces.json').read_text(encoding='utf8'))
    if not isinstance(rows,list) or not all(isinstance(row,dict) for row in rows):
        return {}
    drape=[r for r in rows if r.get('method')=='Motion-constrained lower garment']
    body=[r['mesh'] for r in rows if r.get('method')=='Body correspondence']
    if len(drape)!=1 or not body or len(rows)!=len(body)+1:
        return {}
    layer=drape[0]
    label=layer['name']
    report=json.loads((folder/'fit.json').read_text(encoding='utf8'))
    item=next((s for s in report.get('garments',{}).get('surfaces',[]) if s.get('name')==label),{})
    if item.get('kind')!='skirt' or 'motion_fit' not in item.get('clearance',{}):
        return {}
    skirt=layer['mesh']
    models=actor.doc['meshes']
    if len(set(body+[skirt]))!=len(models) or len(models)!=len(rows):
        return {}
    for i in body+[skirt]:
        if not isinstance(i,int) or not 0<=i<len(models) or len(models[i]['primitives'])!=1:
            return {}
        if any(models[i].get('weights',[])) or (i==skirt and 'targets' in models[i]['primitives'][0]):
            return {}
    if any(any(node.get('weights',[])) for node in actor.doc['nodes']):
        return {}
    if any(ch['target']['path']=='weights' for clip in actor.doc['animations'] for ch in clip['channels']):
        return {}
    with (folder/'Body.glb').open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=report.get('body_sha256'):
            return {}
    names=fit['roles'].tolist()
    data=_rotations(actor,names)
    if not data:
        return {}
    poses,spans=data
    chosen=_select(poses,names)
    if len(chosen)<4:
        return {}
    print('  Testing skirt weights against this motion. The saved body is unchanged.',flush=True)
    report,j,w=_candidate(actor,fit,body,skirt,poses,spans,chosen)
    if not report:
        return {}
    report['surface']=label
    if report['applied']:
        prim=models[skirt]['primitives'][0]
        prim['attributes']['WEIGHTS_0']=actor.add_array(w.astype('f4'),'VEC4')
    return report
