"""Infer a working vertical from distributed, nearly coplanar support.

Only the search views change. Leave vertex coordinates, bone transforms,
node hierarchy, clips and the source's world coordinate system untouched.
"""
from dataclasses import replace
import numpy as np
from scipy.spatial import ConvexHull, QhullError
from surface import unit,length,Frame

def sample(parts,n=10613):
    """Regular stratified samples weighted by surface area, independent of seam duplication."""
    groups=[]
    total=0.
    for p in parts:
        idx=p.tri
        # Estimate area from the same small number of faces on each run.
        ids=idx[::max(1,len(idx)//9000)]
        if not len(ids):continue
        a,b,c=(p.xyz[ids[:,k]] for k in range(3))
        area=length(np.cross(b-a,c-a))
        total+=float(area.sum())*len(idx)/len(ids)
        groups.append((p,ids,area,total))
    if total<1.e-17:return
    rv=np.arange(n,dtype=float)+.5
    offset=rv*total/n
    seq1=np.sqrt(np.remainder(rv*.7548776662,1.))
    seq2=np.remainder(rv*.5698402909,1.)
    weights=np.column_stack((1.-seq1,seq1*(1.-seq2),seq1*seq2))
    vertices=[]
    prev=0.
    for p,ids,area,end in groups:
        mask=(offset>=prev)&(offset<end)
        if mask.any():
            tri=np.searchsorted(np.cumsum(area),(offset[mask]-prev)*(len(ids)/len(p.tri)))
            points=p.xyz[ids[np.minimum(len(ids)-1,tri)]]
            vertices.append((points*weights[mask,:,None]).sum(1))
        prev=end
    x=np.vstack(vertices)
    x-=x.mean(0)
    return x/np.sqrt((x*x).sum()/len(x))

def support(x):
    try:hull=ConvexHull(x)
    except QhullError:return []
    tri=hull.simplices
    a,b,c=(x[tri[:,k]] for k in range(3))
    area=length(np.cross(b-a,c-a))
    ids=np.argsort(-area)[:140]
    normals=-hull.equations[ids,:3]
    keep=[]
    for n in normals:
        if keep and max(keep@n)>.99976:continue
        keep.append(n)
    normals=np.array(keep)
    result=[]
    z=x@normals.T
    lo,hi=z.min(0),z.max(0)
    for i,n in enumerate(normals):
        h=hi[i]-lo[i]
        if h<1.42 or not .12< -lo[i]/h<.84:continue
        foot=x[z[:,i]<lo[i]+h*.015]
        if len(foot)<.00135*len(x):continue
        # A sole, base or set of paws should carry the figure at both
        # ends of its own footprint, without an arm or a tail as support.
        e,axes=np.linalg.eigh(np.cov(foot.T))
        u,v=axes[:,-2:].T
        w1,w2=np.sqrt(np.maximum(e[-2:],0.))
        if w1<.022 or w2<.09:continue
        p=foot.mean(0)
        q=np.array([abs(p@u)/(w1+.056),abs(p@v)/(w2+.073)])
        small=np.sqrt(min(.06,len(foot)/len(x))/.016)
        spread=min(w2,.61)*min(.215,w1)
        score=small**.74*spread**.72/(1.+.76*np.sum(q*q))
        result.append((score,n,h))
    return sorted(result,key=lambda r:-r[0])

def broad(x,up):
    projector=np.eye(3)-np.outer(up,up)
    e,axes=np.linalg.eigh(projector@np.cov(x.T)@projector)
    v=axes[:,-1]
    return v,float(e[-1]/e[-2]) if e[-2]>1.e-12 else 1.

def local_axes(parts):
    p=max(parts,key=lambda p:len(p.tri))
    u,_,v=np.linalg.svd(p.matrix[:3,:3])
    return u@v

def nearest(base,v):
    dots=v@base
    i=np.argmax(abs(dots))
    return base[:,i]*(1 if dots[i]>=0 else -1)

def soles(parts,vertical):
    # Refine on the original bottom vertices. A hull triangle can span
    # a toe and a heel with a small but important angle between them.
    contacts=[]
    for p in parts:
        y=p.xyz@vertical
        contacts.append((y.min(),y.max(),y))
    lo=min(q[0] for q in contacts)
    h=max(q[1] for q in contacts)-lo
    x=np.vstack([p.xyz[q[2]<lo+.035*h] for p,q in zip(parts,contacts) if q[0]<lo+.035*h])
    up=vertical
    for thickness in (.015,.0075,.004,.002,.001,.0005):
        z=x@up
        close=x[z<z.min()+thickness*h]
        if len(close)<25:break
        vals,vec=np.linalg.eigh(np.cov(close.T))
        if vals[1]<.00015*h*h or vals[0]>vals[1]*.04:break
        normal=vec[:,0]*np.sign(vec[:,0]@up)
        if normal@vertical<.996:break
        up=normal
    return up

def estimate(parts):
    pts=sample(parts)
    if pts is None:return
    candidates=support(pts)
    animal=animal_basis(pts,candidates)
    if animal:
        basis,reason,quality=animal
        if basis[1,1]>.997 and max(abs(basis[:,0]))>.999:return
        base=local_axes(parts)
        if basis[:,1]@base[:,1]>.997 and max(abs(basis[:,0]@base))>.999:
            return base@np.diag([np.linalg.det(base),1.,1.]),'mesh axes',quality
        return animal
    if not candidates or candidates[0][0]<.044:return
    score,up,height=candidates[0]
    base=local_axes(parts)
    right,ratio=broad(pts,up)
    if ratio<1.65:
        # On a short portrait the nose, back of the skull and hair can
        # have a longer combined span than the distance between the ears.
        # Use the shoulder or pedestal direction to disambiguate it.
        y=pts@up
        low=pts[y<y.min()+.14*height]
        if len(low)>90:
            v,r=broad(low,up)
            if r>1.58:right=v
    for axes,source in ((np.eye(3),'scene'),(base,'mesh')):
        n=nearest(axes,up)
        u=nearest(axes,right)
        if n@up>.9965 and (u@right>.995 or (ratio<1.65 and u@right>.953)):
            if n[1]>.999999 and max(abs(u))>.999999:return
            # Prefer the source's original X direction on a carried object.
            side=axes[:,0] if abs(n@axes[:,0])<.2 else axes[:,2]
            return np.column_stack((side,n,np.cross(side,n))),source+' axes',score
    if ratio<1.65 and up[1]>.9965:return
    up=soles(parts,up)
    if ratio>1.65:right=broad(pts,up)[0]
    if right[np.argmax(abs(right))]<0.:right=-right
    front=unit(np.cross(right,up))
    return np.column_stack((np.cross(up,front),up,front)),'ground contact',score

def working_view(parts,basis):
    return [replace(p,xyz=p.xyz@basis,n=(p.n@basis).astype('f4')) for p in parts]

FLIP=np.diag([-1.,1.,1.])

def mirror(features):
    # Optical assemblies are solved in world space. The other profiles
    # admit a reflected search view. Put left and right in actor space.
    side={'L':'R','R':'L'}
    features['eyes']={side[k]:[-x,y,r,h,-s] for k,(x,y,r,h,s) in features['eyes'].items()}
    if features.get('orbit_depth'):
        features['orbit_depth']={side[k]:v for k,v in features['orbit_depth'].items()}
    if features.get('outlines'):
        features['outlines']={side[k]:{label:np.asarray(row)[::-1]*[-1.,1.] for label,row in eye.items()}
                              for k,eye in features['outlines'].items()}
    for key in ('mouth','chin','nose'):
        features[key][0]*=-1.
    features['curve']=(np.asarray(features['curve'])[::-1]*[-1.,1.]).tolist()
    features['evidence']['reflected_view']=True

def restore(parts,survey,features,basis,source,score):
    frame=survey.frame
    orientation=basis@frame.axes
    origin=basis@frame.origin
    if np.linalg.det(orientation)<0:
        from raster import render
        mirror(features)
        survey=render(parts,Frame(origin,orientation@FLIP,frame.scale))
    else:survey.frame=Frame(origin,orientation,frame.scale)
    features['evidence'].update(alignment=source,support_score=round(float(score),5),search_axes=basis.tolist())
    return survey,features

def reversed_surface(parts):
    if np.linalg.det(local_axes(parts))<0.:return True
    # Some importers bake the reflection into points and normals but
    # leave the index order untouched. Use the more reliable of two
    # illumination directions for such an inside-out polygon soup.
    main=max(parts,key=lambda p:len(p.tri))
    tri=main.tri[::1+len(main.tri)//2000]
    if len(tri)<20:return False
    x=main.xyz[tri]
    face=np.cross(x[:,1]-x[:,0],x[:,2]-x[:,0])
    lighting=main.n[tri].mean(1)
    return bool(np.mean(np.sum(face*lighting,axis=1)<0.)>.91)

def carriers(parts):
    aligned=estimate(parts)
    negative=reversed_surface(parts)
    if aligned:
        basis,reason,score=aligned
        if negative:
            base=local_axes(parts)
            if reason=='mesh axes' and np.linalg.det(base)<0 and base[:,1]@basis[:,1]>.9999:basis=base
            else:basis=basis@FLIP
        yield basis,reason,score
    elif negative:
        yield FLIP,'reflected mesh',0.
def bilateral(x):
    from scipy.spatial import cKDTree
    eig,axes=np.linalg.eigh(np.cov(x.T))
    if eig[1]<1.54*eig[0] or eig[0]<1.e-8:return
    local=x@axes
    error=cKDTree(local).query(local[::8]*[-1.,1.,1.],distance_upper_bound=.063)[0]
    if np.mean(error<.038)<.91:return
    return eig,axes

def fins(x,eig,axes):
    # For a laterally compressed body with no feet, distinguish the two
    # ends by the width of the head vs the thin edge of the caudal fin.
    if eig[2]<eig[1]*7.5:return
    side,up,front=axes.T.copy()
    lateral,y,z=(x@axes).T
    span=np.ptp(z)
    if span<2.1*np.ptp(y):return
    near=z<z.min()+span*.07
    far=z>z.max()-span*.07
    w0,w1=np.ptp(lateral[near]),np.ptp(lateral[far])
    if min(w0,w1)>.54*max(w0,w1):return
    if w0>w1:front=-front
    # The paired lateral fins sit below the midline.
    outer=y[abs(lateral)>np.quantile(abs(lateral),.985)]
    mean=outer.mean()
    if abs(mean)<.067*np.ptp(y):return
    if mean>0.:up=-up
    return np.column_stack((np.cross(up,front),up,front))

def perch(x,side):
    # Search the measured bilateral plane. A stable pair of feet has
    # two narrow contact patches beneath the trunk, away from the tail.
    lateral=x@side
    width=np.ptp(lateral)
    lateral/=width
    root=unit(np.cross(np.eye(3)[np.argmin(abs(side))],side))
    perp=np.cross(side,root)
    angles=np.deg2rad(np.arange(0.,360.,1.))
    best=None
    for up in np.sin(angles)[:,None]*root+np.cos(angles)[:,None]*perp:
        z=x@np.cross(up,side)
        span=np.ptp(z)
        if span<1.75*width:continue
        y=x@up
        h=np.ptp(y)
        if span<.81*h:continue
        u=(y-y.min())/h
        z=(z-z.min())/span
        g=u<.022
        feet=lateral[g]
        if len(feet)<11 or np.mean(feet>0)<.18 or np.mean(feet<0)<.18:continue
        wide=np.ptp(z[g])
        if wide<.085 or wide>.355:continue
        ends=[u[z<.028].mean(),u[z>.972].mean()]
        if min(ends)<.065 or max(ends)<.69:continue
        above=u<.145
        paired=np.mean(abs(feet)>.083)*np.mean(abs(feet)>.068)*np.mean(abs(lateral[above])>.068)
        center=np.mean((z[g]>.16)&(z[g]<.84))*np.mean((z[above]>.13)&(z[above]<.87))
        score=center*paired*min(1.,wide*6.)*min(1.,np.mean(u<.012)/.013)**.44
        score*=np.exp(-((max(ends)-.86)/.105)**2)*min(1.,(np.mean(u<.004)+.00075)/.005)**.35
        if score>.085 and (not best or score>best[0]):best=float(score),up
    return best

def animal_basis(pts,candidates):
    symmetry=bilateral(pts)
    if not symmetry:return
    eig,axes=symmetry
    if not candidates or candidates[0][0]<.044:
        basis=fins(pts,eig,axes)
        if basis is not None:return basis,'fin plane',0.
        return
    score,up,height=candidates[0]
    side=axes[:,0]
    if abs(side@up)<.15:
        y=pts@up
        z=pts@np.cross(up,side)
        contact=z[y<y.min()+.022*height]
        if .39*np.ptp(z)<np.ptp(contact)<.73*np.ptp(z):return
    result=perch(pts,side)
    if result:
        score,n=result
        return np.column_stack((side,n,np.cross(side,n))),'paired perch',score
