"""Relax long spans sewn between the two legs at the bottom of a single panel."""
import numpy as np
from scipy.sparse import coo_matrix,diags
from scipy.sparse.linalg import spsolve
def refine(q,t,names,j,w,amplitude=16.,radius=.028,clip=.105,width=.022):
    z=q[:,2]
    usable=(z>.052)&(z<.30)
    tri=t[usable[t].any(1)]
    a,b=tri.ravel(),tri[:,[1,2,0]].ravel()
    seq=np.unique(np.stack((np.minimum(a,b),np.maximum(a,b)),1),axis=0)
    a,b=seq.T
    side=np.array([1 if n.endswith('.L') else -1 if n.endswith('.R') else 0 for n in names])
    left=(side[j]==1)
    right=(side[j]==-1)
    ids=np.flatnonzero(usable)
    x=(left*w).sum(1)
    y=(right*w).sum(1)
    keep=np.minimum(x,y)
    # High tension on unusually long edges indicates that a single piece
    # of material follows two diverging shins. Modify only side shares.
    d=abs(x[a]-x[b])
    length=np.linalg.norm(q[a]-q[b],axis=1)
    lift=np.clip((length-width)/.021,0.,1.)
    stress=np.maximum(0.,d-clip-length*1.65)
    trigger=(stress>.036)&(d>.226)&(length>width)&(np.minimum(keep[a],keep[b])>.011)
    if not np.any(trigger):return 0
    # Diffuse the change into neighbouring faces, pin single-leg patches.
    unlock=np.minimum(1.,keep/.081)*usable
    grain=np.minimum(1.,.007/np.maximum(length,1.e-6))
    g=grain*(radius/.011)**2
    h=amplitude*lift*trigger
    edge=g+h
    n=len(q)
    A=coo_matrix((np.r_[edge,edge,-edge,-edge],(np.r_[a,b,a,b],np.r_[a,b,b,a])),shape=(n,n)).tocsr()
    b0=h*np.sign(x[b]-x[a])*stress
    rhs=np.bincount(a,b0,minlength=n)-np.bincount(b,b0,minlength=n)
    movable=np.flatnonzero(unlock>.02)
    B=A[movable,:][:,movable]+diags(1./unlock[movable]**2)
    delta=spsolve(B,rhs[movable])
    delta=np.clip(delta,-.73*x[movable],.73*y[movable])
    w[movable]+=np.where(left[movable],delta[:,None]/x[movable,None],-delta[:,None]/y[movable,None])*w[movable]
    return int(trigger.sum())
