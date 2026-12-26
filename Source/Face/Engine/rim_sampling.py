"""Conform opposing open boundaries without collapsing original corners."""
import numpy as np
from surface import length,welded

def parameter(q):
    delta=np.diff(q,axis=0)
    # Emphasize the transverse coordinate near frontal creases, but
    # advance around returns as well. Keep stations in topological order.
    x=delta[:,0]
    if x.min()>=-.001 and np.ptp(q[:,0])>1.:
        step=np.maximum(.002,x)
    else:step=.73*np.maximum(.002,x)+.27*length(delta)
    s=np.r_[0.,np.cumsum(step)]
    return s/s[-1]

def alignment(top,bottom):
    """Recover shared stations including corners where x doubles back.

    Use ordered matches of transverse positions. Original bends have more
    evidence than new samples on a straight edge. Estimate slight yaw and
    roll from the paired tracks, then interpolate unmatched sections.
    """
    def bends(q):
        e=q[2:]-q[:-2]
        d=q[1:-1]-q[:-2]
        projection=(d*e).sum(1)/np.maximum(1.e-9,(e*e).sum(1))
        deviation=length(d-projection[:,None]*e)
        return np.r_[1.,np.minimum(1.,deviation/.003),1.]
    a,b=parameter(top),parameter(bottom)
    ta,tb=bends(top),bends(bottom)
    n=len(top);m=len(bottom)
    dist=np.minimum(abs(a[:,None]-b),1.)
    factor=max(.064,(top[-1,0]-top[0,0])*.0036)
    axis=np.array([1.,0.,0.])
    for iteration in range(3):
        dx=np.abs((top@axis)[:,None]-bottom@axis)
        reward=.7+.56*np.minimum(ta[:,None],tb)-.3*np.abs(ta[:,None]-tb)
        score=reward-(dx/factor)**1.16-dist*1.45
        cost=np.zeros((n,m))
        for i in range(1,n-1):
            fused=np.maximum(cost[i-1,1:],cost[i-1,:-1]+score[i,1:])
            cost[i,1:]=np.maximum.accumulate(fused)
        i,j=n-2,m-2
        anchor=[(n-1,m-1)]
        while i>0 and j>0:
            if cost[i,j]==cost[i-1,j]:i-=1
            elif cost[i,j]==cost[i,j-1]:j-=1
            else:
                anchor.append((i,j))
                i-=1;j-=1
        anchor.append((0,0))
        i,j=np.array(anchor[::-1]).T
        if len(i)<6:break
        delta=top[i]-bottom[j]
        d=delta[:,1:]
        coeff=np.linalg.solve(d.T@d+np.eye(2)*.18,-d.T@delta[:,0])
        axis[1:]=np.clip(coeff,-.037,.037)
        factor=max(.023,.61*factor)
    if len(i)<5 or len(i)<.23*min(n,m):return a,b
    # Both arcs pass the matched landmarks at exactly the same parameter.
    shared=.5*(a[i]+b[j])
    return np.interp(a,a[i],shared),np.interp(b,b[j],shared)

def pair(a,b):
    """Monotonically merge stations on the two piecewise linear arcs."""
    i=j=0
    def pitch(s,k):
        return min(s[k]-s[k-1] if k else 1.,s[k+1]-s[k] if k+1<len(s) else 1.)
    while i<len(a) and j<len(b):
        d=a[i]-b[j]
        tolerance=.24*min(pitch(a,i),pitch(b,j))
        if abs(d)<tolerance:
            yield i,j,a[i],b[j]
            i+=1;j+=1
        elif d<0:
            yield i,None,a[i],a[i]
            i+=1
        else:
            yield None,j,b[j],b[j]
            j+=1
    if i!=len(a) or j!=len(b):raise ValueError('Incomplete rim sampling.')

def origin(v,t,arcs):
    """Find the actual source edge in each UV chart."""
    region=np.concatenate(arcs)
    low=v[region].min(0)-.02
    high=v[region].max(0)+.02
    local=((v>=low)&(v<=high)).all(1)
    selected=np.flatnonzero(local[t].sum(1)>=2)
    tri=t[selected]
    e=tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2)
    mask=local[e].all(1)
    edges=e[mask];index=np.repeat(selected,3)[mask]
    ids=np.union1d(edges.ravel(),region)
    first,w=welded(v[ids],1.e-5)
    rep=ids[first]
    rep[w[np.searchsorted(ids,region)]]=region
    canon=rep[w[np.searchsorted(ids,edges)]]
    out={}
    border,n,c=np.unique(np.sort(canon,axis=1),axis=0,return_index=True,return_counts=True)
    for k in n[c==1]:
        i,j=canon[k]
        row=index[k]
        a,b=edges[k]
        out[i,j]=(row,a,b)
        out[j,i]=(row,b,a)
    return out

def conform(v,t,upper,lower):
    uv,lv=alignment(v[upper],v[lower])
    arcs=[upper,lower];params=[uv,lv]
    sides=[[],[]]
    oriented=origin(v,t,arcs)
    splits={};extend=[]
    for a,b,p,q in pair(uv,lv):
        for side,sample,spot in [(0,a,p),(1,b,q)]:
            span=arcs[side];s=params[side]
            if sample is not None:
                sides[side].append(span[sample]);continue
            k=np.searchsorted(s,spot)
            if not 0<k<len(s):raise ValueError('Unpaired lip corner.')
            part=(spot-s[k-1])/(s[k]-s[k-1])
            slot=span[k-1],span[k]
            if slot not in oriented:raise ValueError('The lip edge is nonmanifold.')
            row,i,j=oriented[slot]
            index=len(v)+len(extend)
            sides[side].append(index)
            extend.append((i,j,part))
            splits.setdefault(row,{}).setdefault((i,j),[]).append(index)
    # Split all original triangles that meet a new corner, in source
    # orientation. An old triangle may border the opening on two edges.
    new=[]
    for row,section in splits.items():
        triangles=[list(t[row])]
        for (i,j),extra in section.items():
            target=next((k for k,x in enumerate(triangles) if i in x and j in x),None)
            if target is None:raise ValueError('Could not refine the original lip triangle.')
            old=triangles.pop(target)
            at=old.index(i)
            forward=old[(at+1)%3]==j
            other=old[(at+2)%3] if forward else old[(at+1)%3]
            arc=[i,*extra,j]
            if not forward:arc.reverse()
            triangles.extend([[a,b,other] for a,b in zip(arc,arc[1:])])
        new.extend(triangles)
    source=np.asarray(extend).reshape(-1,3)
    x,y=source[:,:2].T.astype(int);ratio=source[:,2:3]
    if new:
        used=np.ones(len(t),bool);used[list(splits)]=False
        t=np.vstack((t[used],np.asarray(new,dtype=t.dtype)))
        v=np.vstack((v,v[x]*(1.-ratio)+v[y]*ratio))
    return v,t,*[np.asarray(z,int) for z in sides],x,y,ratio
