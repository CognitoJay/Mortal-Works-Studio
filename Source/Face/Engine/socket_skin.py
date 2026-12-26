"""Match a moving lid to the original projected triangles underneath it."""
import numpy as np
from numba import njit
from surface import triangles

@njit(cache=True)
def project(xyz,faces,q,order):
    xs=q[order,0]
    depth=np.full(len(q),-np.inf)
    ids=np.zeros((len(q),3),np.int32)
    weights=np.zeros((len(q),3))
    for a,b,c in faces:
        x0,y0,z0=xyz[a]
        x1,y1,z1=xyz[b]
        x2,y2,z2=xyz[c]
        det=(x1-x0)*(y2-y0)-(x2-x0)*(y1-y0)
        if abs(det)<1.e-9:continue
        first=np.searchsorted(xs,min(x0,x1,x2))
        last=np.searchsorted(xs,max(x0,x1,x2),side='right')
        lo=min(y0,y1,y2);hi=max(y0,y1,y2)
        for slot in range(first,last):
            i=order[slot]
            x,y,z=q[i]
            if y<lo or y>hi:continue
            v=((x-x0)*(y2-y0)-(y-y0)*(x2-x0))/det
            if v<-.00001 or v>1.00001:continue
            w=((x1-x0)*(y-y0)-(y1-y0)*(x-x0))/det
            u=1.-v-w
            if w<-.00001 or u<-.00001:continue
            at=u*z0+v*z1+w*z2
            if at>depth[i] and z-6.<at<z+2.1:
                depth[i]=at
                ids[i,0]=a;ids[i,1]=b;ids[i,2]=c
                weights[i,0]=u;weights[i,1]=v;weights[i,2]=w
    return depth,ids,weights

def anchor(a,key,v,q,neighbors,weights):
    faces=triangles(a,a.primitive(*key))
    lo=q.min(0)-8.;hi=q.max(0)+8.
    active=((v>=lo)&(v<=hi)).all(1)
    relevant=faces[active[faces].any(1)]
    if not len(relevant):return neighbors,weights
    depth,ids,amount=project(np.ascontiguousarray(v,dtype='f8'),relevant,np.ascontiguousarray(q,dtype='f8'),np.argsort(q[:,0]))
    valid=np.isfinite(depth)
    if not valid.any():return neighbors,weights
    combined=neighbors.copy()
    mixed=weights.copy()
    # Preserve the strongest corner first for the discrete skin binding.
    order=np.argsort(-amount,axis=1)
    combined[valid,:3]=np.take_along_axis(ids,order,axis=1)[valid]
    mixed[valid]=0.
    mixed[valid,:3]=np.take_along_axis(amount,order,axis=1)[valid]
    return combined,mixed
