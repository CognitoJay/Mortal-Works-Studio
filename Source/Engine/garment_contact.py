"""Strict segment crossings. Boundary-only contact is not penetration."""
import numpy as np
from numba import njit


@njit(cache=True)
def _direction(a,b,c,d,e,f):
    ux,uy,uz = e[0]-d[0],e[1]-d[1],e[2]-d[2]
    vx,vy,vz = f[0]-d[0],f[1]-d[1],f[2]-d[2]
    nx,ny,nz = uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx
    at = (a[0]-d[0])*nx+(a[1]-d[1])*ny+(a[2]-d[2])*nz
    bt = (b[0]-d[0])*nx+(b[1]-d[1])*ny+(b[2]-d[2])*nz
    ct = (c[0]-d[0])*nx+(c[1]-d[1])*ny+(c[2]-d[2])*nz
    if min(at,bt,ct)>=0. or max(at,bt,ct)<=0.:
        return False
    for i in range(3):
        r,s = (a,b) if i==0 else (b,c) if i==1 else (c,a)
        tx,ty,tz = s[0]-r[0],s[1]-r[1],s[2]-r[2]
        hx,hy,hz = ty*vz-tz*vy,tz*vx-tx*vz,tx*vy-ty*vx
        det = hx*ux+hy*uy+hz*uz
        if abs(det)<=1.e-16:
            continue
        x,y,z = r[0]-d[0],r[1]-d[1],r[2]-d[2]
        u = (x*hx+y*hy+z*hz)/det
        if u<=1.e-7 or u>=1.-1.e-7:
            continue
        px,py,pz = y*uz-z*uy,z*ux-x*uz,x*uy-y*ux
        v = (tx*px+ty*py+tz*pz)/det
        if v<=1.e-7 or u+v>=1.-1.e-7:
            continue
        t = (vx*px+vy*py+vz*pz)/det
        if t>1.e-7 and t<1.-1.e-7:
            return True
    return False


@njit(cache=True)
def _crossing(v,tri,w,faces,bounds,index,labels,include_adjacent=False):
    stack = np.empty(64,'i4')
    lo = np.zeros(3)
    hi = np.zeros(3)
    self_test = labels.size>0
    pairs = []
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
                if self_test and labels[u]!=labels[ia]:
                    continue
                if self_test and not include_adjacent and (
                        u in (ia,ib,ic) or t in (ia,ib,ic) or r in (ia,ib,ic)):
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
                    pairs.append((i,j))
                    if not self_test or len(pairs)>1024:
                        return pairs
    return pairs



def penetrates(positions,tri,surface):
    body = surface
    return bool(_crossing(positions,tri,body.vertices,body.tri,body.limits,body.index,
                          np.empty(0,dtype='i4')))


def overlaps(positions,tri,labels,include_adjacent=False):
    from garment_fit import Surface
    mesh = Surface(positions,tri)
    pairs = _crossing(positions,mesh.tri,positions,mesh.tri,mesh.limits,mesh.index,labels,include_adjacent)
    if not pairs:
        return np.empty((0,2),dtype='i4')
    order = np.lexsort(tri.T)
    sorted_order = np.lexsort(mesh.tri.T)
    source = np.empty_like(order)
    source[sorted_order] = order
    return np.sort(source[np.asarray(pairs,dtype='i4')],axis=1)
