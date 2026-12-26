"""Optimize static skin weights for local rigidity in a small family of poses."""
import numpy as np
from scipy.sparse import coo_matrix,bsr_matrix

def _material(q,faces,limit):
    # The squared tangent gradient of a piecewise-linear signal is the
    # edge-weighted Dirichlet integral. Bound thin triangle conditioning.
    a,b,c=q[faces].transpose(1,0,2)
    u,v=b-a,c-a
    g00=np.einsum('ij,ij->i',u,u)
    g01=np.einsum('ij,ij->i',u,v)
    g11=np.einsum('ij,ij->i',v,v)
    area=np.maximum(np.linalg.norm(np.cross(u,v),axis=1),1.e-11)
    s=np.maximum(area,limit*(g00+g11-g01))
    m=np.stack([(g11-g01)/s,(g00-g01)/s,g01/s],axis=1)
    i,j=faces[:,[0,0,1]].ravel(),faces[:,[1,2,2]].ravel()
    m=m.ravel()
    n=len(q)
    L=coo_matrix((np.r_[m,m,-m,-m],(np.r_[i,j,i,j],np.r_[i,j,j,i])),shape=(n,n)).tocsr()
    return L,i,j,m

def _project(a):
    # Closest mass-conserving nonnegative set of four weights.
    b=np.sort(a,axis=1)[:,::-1]
    d=(b.cumsum(axis=1)-1.)*np.array([1.,.5,1./3.,.25])
    return np.maximum(0.,a-d.max(axis=1,keepdims=True))

def _guards(faces,v,bones,initial,poses,scale,x,can,target,strength):
    """Linearize a lower bound on oriented area and an upper bound on actual
    area around the current solution. Treat them as one-sided penalties.
    Include each unlocked corner in the same constraint to avoid kinks.
    """
    from scipy.sparse import csr_matrix
    a,b,c=v[faces].transpose(1,0,2)
    rest=np.cross(b-a,c-a)
    area=np.linalg.norm(rest,axis=1)
    normal=rest/np.maximum(area,1.e-12)[:,None]
    rows=[];coef=[];rhs=[]
    for r,trans in poses:
        rot=r[bones].astype('f8')
        disp=np.einsum('nijk,nk->nij',rot,v)+trans[bones]
        moved=np.einsum('nij,ni->nj',disp,initial+x)
        near=np.einsum('nijk,ni->njk',rot,initial+x)
        change=np.einsum('nij,nj->ni',near[faces].mean(axis=1),normal)
        change/=np.maximum(np.linalg.norm(change,axis=1),.1)[:,None]
        aa,bb,cc=moved[faces].transpose(1,0,2)
        deformed=np.cross(bb-aa,cc-aa)
        mag=np.linalg.norm(deformed,axis=1)
        depth=np.einsum('ij,ij->i',change,deformed)
        expanding=(mag>1.54*area)&(depth>.39*area)
        change[expanding]=-deformed[expanding]/np.maximum(mag[expanding],1.e-12)[:,None]
        depth[expanding]=-mag[expanding]
        flagged=((depth<(target+.21)*area)|expanding)&(area>1.e-10)
        if not flagged.any():continue
        tri=faces[flagged]
        t=change[flagged]
        u=bb[flagged]-aa[flagged];v2=cc[flagged]-aa[flagged]
        g=np.stack([np.cross(t,v2-u),np.cross(v2,t),np.cross(t,u)],axis=1)
        direction=np.einsum('nfbc,nfc->nfb',disp[tri],g)
        direction-=direction.mean(axis=-1,keepdims=True)
        direction*=can[tri,None]
        factor=strength/(scale*np.sqrt(np.maximum(area[flagged],1.e-7)))
        factor[expanding[flagged]]*=.36
        bounds=np.where(expanding[flagged],-1.647,target)
        rhs.append((bounds*area[flagged]-depth[flagged]+np.sum(direction*x[tri],axis=(1,2)))*factor)
        coef.append(direction*factor[:,None,None])
        rows.append(tri)
    if not rows:return None
    rows=np.vstack(rows)
    col=rows[:,:,None]*4+np.arange(4)
    A=csr_matrix((np.concatenate(coef).ravel(),col.ravel(),np.arange(len(rows)+1)*12),shape=(len(rows),4*len(v)))
    top=np.asarray(A.power(2).sum(axis=0)).reshape(-1,4).sum(1)
    return A,np.concatenate(rhs),top

def solve(q,t,j,w,poses,free,*,scale,pin,keep,steps=80,thin=.07,guard=2,goal=.37,strength=4.,ties=None):
    # Solve for stencil weights. Never add an influence to a locked or
    # unrelated row. The rest pose is exact for every feasible solution.
    use=np.any(free[t],axis=1)
    if not np.any(use):return w
    ids,idx=np.unique(t[use].ravel(),return_inverse=True)
    faces=idx.reshape(-1,3)
    v=q[ids].astype('f8')
    bones=j[ids]
    initial=w[ids].astype('f8')
    can=free[ids]
    L,i,jj,m=_material(v,faces,thin)
    n=len(v)
    # Optional short-range constraints on pairs that cross during the
    # test poses. Add their forces to the same tangent-gradient system.
    if ties is not None:
        a0,b0,c0=ties
        mask=np.full(len(q),-1,dtype=int)
        mask[ids]=np.arange(n)
        a,b1=mask[a0],mask[b0]
        use=(a>=0)&(b1>=0)
        a,b1,c0=a[use],b1[use],c0[use]
        L+=coo_matrix((np.r_[c0,c0,-c0,-c0],(np.r_[a,b1,a,b1],np.r_[a,b1,b1,a])),shape=(n,n)).tocsr()
    b=np.zeros((n,4))
    d=np.empty((n,4,3*len(poses)))
    for k,(r,trans) in enumerate(poses):
        rot=r[bones].astype('f8')
        disp=np.einsum('nijk,nk->nij',rot,v)+trans[bones]
        base=np.einsum('nij,ni->nj',disp,initial)
        delta=disp-disp.mean(axis=1,keepdims=True)
        d[:,:,3*k:3*k+3]=delta
        near=np.einsum('nijk,ni->njk',rot,initial)
        target=near[faces].mean(axis=1)
        local=(base[i]-base[jj])-np.einsum('tij,tkj->tki',target,(v[i]-v[jj]).reshape(-1,3,3)).reshape(-1,3)
        residual=local*m[:,None]
        grad=np.zeros_like(v)
        np.add.at(grad,i,residual)
        np.add.at(grad,jj,-residual)
        if ties is not None:
            error=base[a]-base[b1]-np.einsum('tij,tj->ti',.5*(near[a]+near[b1]),v[a]-v[b1])
            np.add.at(grad,a,error*c0[:,None])
            np.add.at(grad,b1,-error*c0[:,None])
        b-=np.einsum('nkj,nj->nk',delta,grad)
    d=d/scale
    b=b/(scale*scale)
    # Block matrix for all training poses together. No pose sampling or
    # extra runtime solver is needed in Blender or the exported file.
    row=np.repeat(np.arange(n),np.diff(L.indptr))
    col=L.indices
    blocks=np.empty((len(col),4,4))
    for k in range(0,len(col),10000):
        sl=slice(k,k+10000)
        blocks[sl]=np.einsum('ijk,ilk->ijl',d[row[sl]],d[col[sl]])*L.data[sl,None,None]
    ix=np.flatnonzero(row==col)
    reg=np.broadcast_to(pin,(len(w),))[ids]*(len(poses)*keep)
    blocks[ix]+=np.eye(4)*reg[:,None,None]
    top=np.linalg.eigvalsh(blocks[ix])[:,-1]
    gain=np.where(can,.318/np.maximum(top,1.e-12),0.)[:,None]
    H=bsr_matrix((blocks,col,L.indptr),shape=(4*n,4*n))
    x=np.zeros_like(initial)
    y=x
    for k in range(steps):
        grad=b-(H@y.ravel()).reshape(n,4)
        trial=_project(initial+y+grad*gain)-initial
        y=trial+(k/(k+3.))*(trial-x)
        x=trial
    for iteration in range(guard):
        rule=_guards(faces,v,bones,initial,poses,scale,x,can,goal,strength)
        if rule is None:break
        A,target,side=rule
        gain=np.where(can,.72/np.maximum(2.1*top+3.*side,1.e-12),0.)[:,None]
        y=x
        for k in range(50):
            grad=b-(H@y.ravel()).reshape(n,4)
            grad+=(A.T@np.maximum(target-A@y.ravel(),0.)).reshape(n,4)
            trial=_project(initial+y+grad*gain)-initial
            y=trial+(k/(k+3.))*(trial-x)
            x=trial
    if not np.isfinite(x).all():return w
    result=w.copy()
    result[ids[can]]=(initial+x)[can]
    return result

def pack(j,w,mask):
    """Merge repeated slots used as padding and restore canonical sort."""
    idx=np.flatnonzero(mask)
    a=j[idx]
    values=w[idx]
    for i in range(1,4):
        for k in range(i):
            same=a[:,i]==a[:,k]
            values[same,k]+=values[same,i]
            values[same,i]=0.
    rank=np.argsort(-values,axis=1,kind='stable')
    a=np.take_along_axis(a,rank,axis=1)
    values=np.take_along_axis(values,rank,axis=1)
    values[values<1.e-6]=0.
    a[values==0]=0
    j[idx]=a
    w[idx]=values/values.sum(1,keepdims=True)
