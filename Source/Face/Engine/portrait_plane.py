"""Mirror-plane estimation on closed sculpts, partial scans and busts.

Opposing surface normals vote for a plane. Refine candidate planes with a
trimmed point-to-plane registration. This tolerates asymmetric crops and
parts below the neck which cannot be reflected about the head's midline.
"""
import numpy as np
from scipy.spatial import cKDTree
from surface import length,unit,welded,Frame
from orientation import local_axes,nearest

def samples(parts):
    xyz=np.vstack([p.xyz for p in parts])
    lo,hi=np.min(xyz,axis=0),np.max(xyz,axis=0)
    center=xyz.mean(0)
    width=2.4*np.sqrt(((xyz-center)**2).sum()/len(xyz))
    if width<1.e-12 or len(xyz)<188:return
    xyz=(xyz-center)/width
    n=unit(np.vstack([p.n for p in parts]).astype(float))
    # Collapse UV boundaries before counting edges. A material break should
    # not be mistaken for the base of an open scan.
    if len(xyz)<240000:
        first,ids=welded(xyz,1.e-6)
        edges=[];offset=0
        for p in parts:
            t=ids[p.tri+offset]
            edges.append(t[:,[[0,1],[1,2],[2,0]]].reshape(-1,2))
            offset+=len(p.xyz)
        e=np.sort(np.vstack(edges),axis=1).astype('i8')
        key=np.int64(len(first)+1)
        codes,count=np.unique(e[:,0]*key+e[:,1],return_counts=True)
        chosen=codes[count==1]
        boundary=xyz[first[np.unique(np.r_[chosen//key,chosen%key])]]
        xyz,n=xyz[first],n[first]
    else:
        boundary=np.empty((0,3))
    return xyz,n,boundary,center,width

def votes(x,n):
    # For two points on a reflected surface, the segment connecting the
    # pair is parallel to the difference between their unit normals.
    r=np.random.default_rng(7105)
    subset=r.choice(len(x),min(1717,len(x)),replace=False)
    a,b=x[subset],n[subset]
    choices=[]
    for i in range(0,len(a),100):
        d=a[i:i+100,None,:]-a
        dn=b[i:i+100,None,:]-b
        dp=np.einsum('ijk,ijk->ij',d,dn)
        dd=np.einsum('ijk,ijk->ij',d,d)
        nn=np.einsum('ijk,ijk->ij',dn,dn)
        j,k=np.where((dp*dp>.985*dd*nn)&(dd>.016)&(nn>.31)&(np.arange(len(a))<np.arange(i,min(i+100,len(a)))[:,None]))
        if len(k):
            u=unit(d[j,k])
            mid=.5*(a[j+i]+a[k])
            c=np.einsum('ij,ij->i',u,mid)
            choices.append(np.column_stack((u,c*2.3)))
    if not choices:return []
    rows=np.vstack(choices)
    if len(rows)>32000:rows=rows[r.choice(len(rows),32000,replace=False)]
    tree=cKDTree(np.vstack((rows,-rows)))
    ids=r.choice(len(rows),min(17000,len(rows)),replace=False)
    counts=tree.query_ball_point(rows[ids],.062,return_length=True)
    best=[]
    for i in ids[np.argsort(-counts)[:2200]]:
        u=rows[i]
        if any(abs(u[:3]@v)>.96 and abs(abs(u[3]/2.3)-abs(h))<.09 for v,h,_ in best):continue
        support=tree.data[tree.query_ball_point(u,.07)]
        mean=support.mean(0)
        best.append((unit(mean[:3]),mean[3]/2.3,len(support)))
        if len(best)>=7:break
    return best

def tangent(normal):
    v=np.eye(3)[np.argmin(abs(normal))]
    lateral=unit(np.cross(v,normal))
    return np.stack((lateral,np.cross(normal,lateral)),axis=1)

def refine(tree,normals,u,h):
    x=tree.data
    which=np.linspace(0,len(x)-1,min(4017,len(x))).astype(int)
    p=x[which]
    q=normals[which]
    for scale in (.053,.043,.031,.024,.018,.014,.01,.008,.006,.005,.004,.003):
        dist=p@u-h
        other=p-2.*dist[:,None]*u
        reflected=q-2.*(q@u)[:,None]*u
        d,index=tree.query(other)
        normal=normals[index]
        agreement=np.sum(normal*reflected,1)
        ok=(d<max(scale*3.,.024))&(agreement>.56)
        if ok.sum()<91:break
        residual=other-x[index]
        difference=np.sum(residual*normal,1)
        axes=tangent(u)
        projection=normal@u
        du=(dist[:,None]*(normal@axes)+projection[:,None]*(p@axes))
        J=2.*np.column_stack((-du,projection))
        weight=ok*(1.+(difference/scale)**2)**-1*np.clip((agreement-.5)*2.,0.,1.)
        a=(weight[:,None]*J).T
        delta=np.linalg.solve(a@J+.0001*np.eye(3),a@(-difference))
        u=unit(u+axes@delta[:2])
        h+=delta[2]
        if np.linalg.norm(delta)<2.e-5 and scale<.008:break
    strength=np.mean((np.maximum(0.,agreement)**2)/(1.+(d/.014)**2))
    return u,h,float(strength)

def planes(x,n):
    ids=np.linspace(0,len(x)-1,min(150000,len(x))).astype(int)
    x=x[ids];n=n[ids]
    candidates=votes(x,n)
    tree=cKDTree(x)
    best=[]
    for u,h,support in candidates:
        u,h,score=refine(tree,n,u,h)
        if best and np.max([abs(u@j) for j,*_ in best])>.996:continue
        best.append((u,h,score,support))
        if score>.56:break
    return sorted(best,key=lambda a:-a[2])

def cut_axis(x,b,u,h):
    # A crop at the neck is often slightly oblique and can cross the
    # shoulders. Identify the broadest supporting band on the open rim.
    if len(b)<33:return
    axes=tangent(u)
    if len(b)>3000:b=b[np.linspace(0,len(b)-1,3000).astype(int)]
    angles=np.linspace(0,2*np.pi,180,endpoint=False)
    directions=axes@np.array([np.sin(angles),np.cos(angles)])
    base=x[::max(1,len(x)//3700)]
    dy=base@directions
    z=b@directions
    # Median height below the bulk is robust against an asymmetric
    # portion of shoulder extending to one side of the open neck.
    avg=z.mean(0)
    spread=np.std(z,axis=0)
    lo,hi=dy.min(0),dy.max(0)
    size=np.maximum(hi-lo,.01)
    rank=(np.mean(dy,axis=0)-avg)/(spread+.081)
    j=np.argmax(rank)
    if rank[j]<.81:return
    return directions[:,j],float(rank[j])
def rim_planes(x,b,u,h):
    if len(b)<20:return []
    if len(b)>1550:b=b[np.linspace(0,len(b)-1,1550).astype(int)]
    rng=np.random.default_rng(2007)
    v0,v1,v2=b[rng.integers(len(b),size=(3,1283))]
    normals=unit(np.cross(v1-v0,v2-v0))
    distance=np.sum(v0*normals,axis=1)
    ok=(abs(normals@u)<.34)&(abs(distance)>.115)
    normals=normals[ok]*(-np.sign(distance[ok])[:,None])
    distance=abs(distance[ok])
    base=x[::max(1,len(x)//3000)]
    rank=[];picks=[]
    for i in range(0,len(normals),150):
        vectors=normals[i:i+150]
        d=distance[i:i+150]
        near=abs(b@vectors.T+d)
        proximity=np.sum(np.maximum(0.,1.-(near/.027)**2),axis=0)
        misaligned=np.mean((base@vectors.T+d)<-.02,axis=0)
        rank.extend(proximity/(1.+35.*misaligned))
    for j in np.argsort(-np.asarray(rank))[:300]:
        if rank[j]<max(10,len(b)*.055):break
        if picks and max(normals[j]@axis for axis,*_ in picks)>.965:continue
        near=b[abs(b@normals[j]+distance[j])<.028]
        eig,basis=np.linalg.eigh(np.cov(near.T))
        if eig[1]<.0004:continue
        n=basis[:,0]*np.sign(basis[:,0]@normals[j])
        if abs(n@u)>.36:continue
        vertical=unit(n-u*(n@u))
        if picks and max(vertical@axis for axis,*_ in picks)>.956:continue
        picks.append((vertical,rank[j]/len(b),np.std(near@n),float(-near.mean(0)@n)))
        if len(picks)>=4:break
    return picks

def cameras(x,n,b,u,h,base):
    # A neck ring constrains the vertical. A face-only surface usually
    # has a border behind the nose. Both interpretations are tested.
    proposals=[]
    mean=n.mean(0)
    mean=mean-u*(mean@u)
    open_mask=len(b)>25 and length(mean)>.39
    if open_mask:
        proposals.append((unit(mean),1.12))
        proposals.append((mask_front(b,u,mean),2.16))
    for axis,weight,scatter,depth in rim_planes(x,b,u,h):
        if open_mask and axis@unit(mean)>.954:proposals.append((axis,1.44))
        for v in (axis,np.cross(u,axis),np.cross(axis,u)):
            proposals.append((v,.36+min(.43,weight*.7)))
    seed=cut_axis(x,b,u,h)
    if seed:
        v,t=seed
        for a in (v,np.cross(u,v),np.cross(v,u)):
            proposals.append((a,.35+min(.35,t*.14)))
    # Cast and manufactured pieces may have no open rim. Add the most
    # frequent surface normals in the sagittal plane (flat shields).
    axes=tangent(u)
    angles=np.linspace(0,2*np.pi,96,endpoint=False)
    directions=axes@np.array([np.sin(angles),np.cos(angles)])
    normals=n[abs(n@u)<.42]
    if len(normals)>5000:normals=normals[::len(normals)//4900+1]
    density=((normals@directions)>.994).mean(0) if len(normals) else np.zeros(96)
    for j in np.argsort(-density)[:6]:
        if density[j]>.066:proposals.append((directions[:,j],min(.82,density[j]*5.)))
    for anchor in (np.eye(3),base):
        if nearest(anchor,u)@u<.9986:continue
        for e in anchor.T:
            if abs(u@e)<.075:
                v=unit(e-u*(e@u))
                proposals.extend([(v,.71),(-v,.71)])
    for t in range(0,len(angles),4):proposals.append((directions[:,t],.10))
    coords=x-u*h
    p=coords[::max(1,len(x)//18000)]
    xx=p@u
    # Find ends projecting out of the symmetry plane near the centre.
    # A strong decrease in width towards the tip suggests a muzzle.
    rows=[]
    for front,trust in proposals:
        q=p@front
        extent=q.max()
        if extent<.074:continue
        d=extent-q
        hit=d<.035
        if hit.sum()<3:continue
        offset=abs(np.median(xx[hit]))
        half=np.quantile(abs(xx[hit]),.91)
        full=np.quantile(abs(xx[d<.14]),.91)
        faces=(abs(xx)<.085)
        if faces.sum()<18:continue
        gap=q.max()-q[faces].max()
        if gap>.168:continue
        flat=float(np.mean((normals@front)>.99)) if len(normals) else 0.
        central=np.clip(1.15-7.5*offset-14.*gap,0.,1.)
        narrow=np.clip(1.5-6.5*full,.0,1.)
        rank=trust+central*.62+min(.45,flat*4.)+.19*narrow
        rows.append((float(rank),front,flat,half,full))
    choices=[]
    for row in sorted(rows,key=lambda r:-r[0]):
        if not choices or max(row[1]@a[1] for a in choices)<.991:choices.append(row)
        if len(choices)>=10:break
    return choices

def bases(parts):
    cloud=samples(parts)
    if cloud is None:return
    x,n,b,c,w=cloud
    base=local_axes(parts)
    open_mask=len(b)>25 and length(n.mean(0))>.39
    for u,h,score,k in planes(x,n)[:1]:
        if score<.195:return
        center=c+w*u*h
        for rank,front,flat,half,full in cameras(x,n,b,u,h,base):
            for sign in [1.,-1.]:
                up=unit(np.cross(front,u))*sign
                basis=np.column_stack((u*sign,up,front))
                v=(x-u*h)@basis
                z=v[:,2]
                top=v[:,1].max()
                tip=np.median(v[z>z.max()-.017,1])
                t=top-tip
                ratio=t/max(np.ptp(v[:,1]),.015)
                if ratio<.13 or ratio>.91:continue
                # The bottom of a portrait is more likely to have been cut.
                low=0.
                if len(b)>12:
                    low=np.clip(-np.mean(b@up)*1.35,-.31,.31)
                if open_mask:
                    fit=rank+.5*(ratio-.48)+.9*(front@n.mean(0))
                else:fit=rank+low-.28*abs(ratio-.59)
                yield fit,Frame(center,basis,w),score,flat,half,full,t,open_mask
def mask_front(boundary,axis,mean):
    # The rear edge of a thin scan often spans most of its height.
    # Use the supporting tangent to the rim instead of averaging the
    # normals of lips, nose, armour and hair at the front.
    front=unit(mean-axis*(axis@mean))
    up=unit(np.cross(front,axis))
    t=np.linspace(-.727,.727,161)
    axes=front[:,None]*np.cos(t)+up[:,None]*np.sin(t)
    plane=np.column_stack((up,front))
    q=boundary@plane
    origin=plane@(.5*(np.quantile(q,.075,axis=0)+np.quantile(q,.925,axis=0)))
    height=(boundary-origin)@axes
    floor=np.quantile(height,.022,axis=0)
    support=np.mean(abs(height-floor)<.049,axis=0)
    rank=floor+.085*support-.044*t*t
    return axes[:,np.argmax(rank)]
