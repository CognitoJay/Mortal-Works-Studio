"""Conforming refinement of sparse expression regions, preserving source attributes."""
import numpy as np
from scipy.spatial import cKDTree
from surface import length, unit, column, triangles
from copy import deepcopy

def interpolate(a,ref,x,y,w,name,attr=True):
    desc=a.doc['accessors'][ref]
    v=a.array(ref)
    new=v[x].astype(float)*(1.-w)+v[y].astype(float)*w
    if attr and name in ('NORMAL','TANGENT'):
        new[:,:3]=unit(new[:,:3])
        if name=='TANGENT':new[:,3]=np.where(new[:,3]<0,-1.,1.)
    if v.dtype.kind in 'iu':new=np.rint(new)
    arr=np.vstack((v,new.astype(v.dtype)))
    index=a.add_array(arr,desc['type'],name=='POSITION')
    if desc.get('normalized'):a.doc['accessors'][index]['normalized']=True
    return index

def prolong(a,prim,newtri,x,y,w):
    """Append interpolated corners, including all morphs and joint sets.

    Merge joint IDs before interpolating skin mass. Interpolating an index
    numerically would invent a new bone at every inserted point.
    """
    attrs=prim['attributes']
    slots=sorted(k.split('_')[-1] for k in attrs if k.startswith('JOINTS_'))
    if slots:
        jj=np.column_stack([a.array(attrs['JOINTS_'+k]) for k in slots])
        ww=np.column_stack([column(a,attrs['WEIGHTS_'+k]) for k in slots])
        extj=jj[x].copy();extw=ww[x].copy()
        for i in np.flatnonzero((x!=y)&(w.ravel()>0)):
            ids,inv=np.unique(np.r_[jj[x[i]],jj[y[i]]],return_inverse=True)
            point=float(w[i,0])
            mass=np.bincount(inv,weights=np.r_[ww[x[i]]*(1-point),ww[y[i]]*point])
            use=np.argsort(-mass)[:jj.shape[1]]
            if mass[use].sum()<1.e-9:raise ValueError('An interpolated skin row has no influences.')
            extj[i]=0;extw[i]=0
            extj[i,:len(use)]=ids[use]
            extw[i,:len(use)]=mass[use]/mass[use].sum()
        for i,k in enumerate(slots):
            sel=slice(4*i,4*i+4)
            attrs['JOINTS_'+k]=a.add_array(np.vstack((jj[:,sel],extj[:,sel])),'VEC4')
            attrs['WEIGHTS_'+k]=a.add_array(np.vstack((ww[:,sel],extw[:,sel])).astype('f4'),'VEC4')
    for name,ref in list(attrs.items()):
        if name.startswith(('JOINTS_','WEIGHTS_')):continue
        attrs[name]=interpolate(a,ref,x,y,w,name)
    prim['indices']=a.add_array(newtri.ravel().astype('u4'),'SCALAR')
    for target in prim.get('targets',[]):
        for name,ref in list(target.items()):
            target[name]=interpolate(a,ref,x,y,w,name,attr=False)

def conform(v,tri,f,step,lips_only=False):
    """Midpoint subdivision with all one- and two-edge transition cases."""
    mx,my,width=f['mouth']
    x,y,z=v.T
    near=(abs(x-mx)<46.)&(y>my-27)&(y<20)&(z>f['nose'][2]-51.)
    indices=np.flatnonzero(near[tri].any(1))
    t=tri[indices]
    pairs=t[:,[[0,1],[1,2],[2,0]]]
    points=v[pairs]
    mid=points.mean(2)
    x,y,z=mid.transpose(2,0,1)
    lips=(abs(x-mx)<width+7)&(abs(y-my)<10.)&(z>f['nose'][2]-32.)
    if f.get('profile')=='animal' and 'profile_path' in f:
        from mandible import level
        rail=np.asarray(f['profile_path'])
        surface=level(f,rail,x,z)
        lips=(abs(x-mx)<width*1.38+3.)&(abs(y-surface)<6.)&(z>rail[0,0]-6.)
    eye=np.zeros_like(x,bool)
    for cx,cy,w,h,slope in f['eyes'].values():
        eye|=(abs(x-cx)<w+6)&(abs(y-cy)<max(8.,2.*h+2.))&(z>f['nose'][2]-36.)
    distance=length(points[:,:,1]-points[:,:,0])
    hit=(lips&(distance>step))|(eye&(distance>step*.88))
    if lips_only:hit=lips&(distance>step)
    ids=np.flatnonzero(hit.any(1))
    if not len(ids):return
    edges,inv=np.unique(np.sort(pairs[hit],axis=1),axis=0,return_inverse=True)
    offset=len(v)
    middle=np.full_like(hit,-1,dtype='i4')
    middle[hit]=offset+inv.ravel()
    a,b=edges.T
    newv=np.vstack((v,(v[a]+v[b])*.5))
    keep=np.ones(len(tri),bool)
    keep[indices[ids]]=False
    faces=[]
    for k in ids:
        hits=hit[k];count=int(hits.sum());abc=t[k];m=middle[k]
        if count==3:
            faces.extend([(abc[0],m[0],m[2]),(m[0],abc[1],m[1]),(m[2],m[1],abc[2]),(m[0],m[1],m[2])])
        elif count==1:
            i=int(hits.argmax());j=(i+1)%3;h=(i+2)%3
            faces.extend([(abc[i],m[i],abc[h]),(m[i],abc[j],abc[h])])
        else:
            i=(int(hits.argmin())+2)%3;j=(i+1)%3;h=(i+2)%3
            faces.append((abc[i],m[i],m[h]))
            if length(newv[m[i]]-newv[abc[h]])<=length(newv[abc[j]]-newv[m[h]]):
                faces.extend([(m[i],abc[j],abc[h]),(m[i],abc[h],m[h])])
            else:
                faces.extend([(m[i],abc[j],m[h]),(abc[j],abc[h],m[h])])
    return newv,np.vstack((tri[keep],np.asarray(faces,dtype='i4'))),a,b

def refine(a,key,v,tri,f,step=2.05,passes=3,lips_only=False):
    before=len(v)
    if 'KHR_draco_mesh_compression' in a.primitive(*key).get('extensions',{}):
        raise ValueError('Compressed topology cannot be refined in place.')
    for _ in range(passes):
        result=conform(v,tri,f,step,lips_only)
        if result is None:break
        newv,newtri,x,y=result
        if len(newv)-before>90000:break
        prolong(a,a.primitive(*key),newtri,x,y,np.full((len(x),1),.5))
        v,tri=newv,newtri
    return v,tri,len(v)-before
