"""Keep a shared bodice and sleeve seam closed through shoulder motion.

Diffuse weights along cloth edges so the near sides of a folded underarm
can move differently. At a self-crossing, use the side of a vertex-face
or edge-edge contact just before impact as a local inequality. Solve small
neutral-space and weight corrections together. Every trial is checked on
the original triangles after skinning and rounding to glTF precision.
"""
import numpy as np
from numba import njit
from scipy.optimize import minimize
from scipy.sparse import csr_matrix, diags, eye
from scipy.sparse.linalg import splu

from garment_motion import faces, norm, unit, cofactor, penalty, candidate_axes, separate
from garment_contact import overlaps
from motion import skin


def diffuse(raw,t,j,w,h,sigma=.018):
    """An implicit heat step shared by all channels and coincident UV rows."""
    from bind04 import reduce_cols
    mass={int(i):(w*(j==i)).sum(1) for i in np.unique(j[w>0])}
    pos,ids=np.unique(raw,axis=0,return_inverse=True)
    f=ids[t]
    edges=np.unique(np.sort(f[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
    rows=np.vstack([edges,edges[:,::-1]])
    length=norm(pos[rows[:,0]]-pos[rows[:,1]])/h
    k=1./np.maximum(length,.0015)**2
    rows_count=np.bincount(rows[:,0],minlength=len(pos))
    k=2.*k/np.maximum(rows_count[rows[:,0]],1)
    adj=csr_matrix((k,rows.T),shape=(len(pos),len(pos)))
    lap=diags(np.array(adj.sum(1)).ravel())-adj
    solver=splu((eye(len(pos))+(sigma**2/3.)*lap).tocsc())
    denominator=np.bincount(ids)
    field={}
    for key,value in mass.items():
        b=np.bincount(ids,weights=value)/np.maximum(1.,denominator)
        for _ in range(3):
            b=solver.solve(b)
        field[key]=b[ids]
    return reduce_cols(field,len(raw))[:2]


@njit(cache=True)
def vol_constraint(v,grad,indices,sign,margin,coeff):
    loss=0.
    for i in range(len(indices)):
        a,b,c,d=indices[i]
        ux,uy,uz=v[b,0]-v[a,0],v[b,1]-v[a,1],v[b,2]-v[a,2]
        vx,vy,vz=v[c,0]-v[a,0],v[c,1]-v[a,1],v[c,2]-v[a,2]
        wx,wy,wz=v[d,0]-v[a,0],v[d,1]-v[a,1],v[d,2]-v[a,2]
        nx,ny,nz=uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx
        t=sign[i]
        val=(nx*wx+ny*wy+nz*wz)*t
        rhs=margin[i]
        if val>=rhs:
            continue
        err=val-rhs
        loss+=coeff*err*err
        k=coeff*err*t
        x0,y0,z0=k*nx,k*ny,k*nz
        x1,y1,z1=k*(vy*wz-vz*wy),k*(vz*wx-vx*wz),k*(vx*wy-vy*wx)
        x2,y2,z2=k*(wy*uz-wz*uy),k*(wz*ux-wx*uz),k*(wx*uy-wy*ux)
        grad[d,0]+=x0
        grad[d,1]+=y0
        grad[d,2]+=z0
        grad[b,0]+=x1
        grad[b,1]+=y1
        grad[b,2]+=z1
        grad[c,0]+=x2
        grad[c,1]+=y2
        grad[c,2]+=z2
        grad[a,0]-=x0+x1+x2
        grad[a,1]-=y0+y1+y2
        grad[a,2]-=z0+z1+z2
    return loss


def onset_tets(p,q,t,pairs,active):
    """Find an approaching contact along the rest-to-pose chord.

    A shared vertex cannot cross itself, so each constraint must use four
    distinct welded vertices. Keep their original indices as points move.
    """
    if not len(pairs):
        return
    vertices=t[pairs]
    low,hi=np.zeros(len(pairs)),np.ones(len(pairs))
    rows=np.arange(len(pairs))
    C=vertices.reshape(-1,6)
    u=p[C]
    d=q[C]-u

    def gap(f):
        a,b=(u+d*f[:,None,None]).reshape(-1,2,3,3).transpose(1,0,2,3)
        e=a[:,[1,2,0]]-a
        g=b[:,[1,2,0]]-b
        n1=np.cross(e[:,0],e[:,1])[:,None]
        n2=np.cross(g[:,0],g[:,1])[:,None]
        axes=unit(np.concatenate([n1,n2,np.cross(e[:,:,None],g[:,None]).reshape(-1,9,3)],axis=1))
        side1=a@axes.transpose(0,2,1)
        side2=b@axes.transpose(0,2,1)
        g1=side2.min(1)-side1.max(1)
        g2=side1.min(1)-side2.max(1)
        diff=np.maximum(g1,g2)
        diff[norm(axes)<.5]=-1.e6
        k=diff.argmax(1)
        return k,diff[rows,k]
    for _ in range(15):
        f=.5*(low+hi)
        k,g=gap(f)
        inside=g< -1.e-9
        low=np.where(inside,low,f)
        hi=np.where(inside,f,hi)
    k,_=gap(low*.995)
    for axis,(a,b),f in zip(k,vertices,low):
        samples=[]
        if axis==0:
            samples.extend([(*a,c) for c in b])
        elif axis==1:
            samples.extend([(*b,c) for c in a])
        else:
            ia,ib=divmod(axis-2,3)
            i,j=a[ia],a[(ia+1)%3]
            k0,l=b[ib],b[(ib+1)%3]
            samples.append((i,j,k0,l))

        for sample in samples:
            if len(set(sample))<4:
                continue
            key=tuple(sorted(sample))
            if key in active:
                continue
            ids=list(key)
            rest=p[ids]
            dis=q[ids]-rest
            test=rest+f*.985*dis
            sign=np.sign(np.linalg.det(test[1:]-test[:1]))
            if not sign:
                continue
            vol=np.linalg.det(rest[1:]-rest[:1])*sign
            m=max(norm(np.cross(test[(i+1)%4]-test[i],test[(i+2)%4]-test[i])) for i in range(4))
            s=max(m,.01)
            rhs=np.clip(.25*vol/s,.001,.06)
            active[key]=(sign/s,rhs)



@njit(cache=True,inline='always')
def add_face(grad,a,b,c,v,x,y,z):
    ux,uy,uz=v[b,0]-v[a,0],v[b,1]-v[a,1],v[b,2]-v[a,2]
    vx,vy,vz=v[c,0]-v[a,0],v[c,1]-v[a,1],v[c,2]-v[a,2]
    gbx,gby,gbz=vy*z-vz*y,vz*x-vx*z,vx*y-vy*x
    gcx,gcy,gcz=y*uz-z*uy,z*ux-x*uz,x*uy-y*ux
    grad[b,0]+=gbx
    grad[b,1]+=gby
    grad[b,2]+=gbz
    grad[c,0]+=gcx
    grad[c,1]+=gcy
    grad[c,2]+=gcz
    grad[a,0]-=gbx+gcx
    grad[a,1]-=gby+gcy
    grad[a,2]-=gbz+gcz


@njit(cache=True,inline='always')
def normal_at(a,b,c,v):
    ux,uy,uz=v[b,0]-v[a,0],v[b,1]-v[a,1],v[b,2]-v[a,2]
    vx,vy,vz=v[c,0]-v[a,0],v[c,1]-v[a,1],v[c,2]-v[a,2]
    nx,ny,nz=uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx
    return nx,ny,nz


@njit(cache=True)
def coupled(v,h,base,hb,tri,ref,size,coeff):
    """Differentiate area and orientation against both moving surfaces."""
    loss=0.
    for i in range(len(tri)):
        a,b,c=tri[i]
        if coeff[i]<1.e-12:
            continue
        k=coeff[i]/(size[i]*size[i])
        nx,ny,nz=normal_at(a,b,c,v)
        x,y,z=normal_at(a,b,c,base)
        n=np.sqrt(nx*nx+ny*ny+nz*nz)
        m=np.sqrt(x*x+y*y+z*z)
        if m<1.e-9:
            continue
        R=ref[i]
        tx,ty,tz=(R[0,0]*x+R[0,1]*y+R[0,2]*z,
                  R[1,0]*x+R[1,1]*y+R[1,2]*z,
                  R[2,0]*x+R[2,1]*y+R[2,2]*z)
        u=max(np.sqrt(tx*tx+ty*ty+tz*tz),1.e-14)
        tx,ty,tz=tx/u,ty/u,tz/u
        dot=nx*tx+ny*ty+nz*tz
        slope=min(0.,dot-.225*m)
        border=.565 if n<m else 1.86
        ratio=min(0.,n-border*m) if n<m else max(0.,n-border*m)
        if slope==0. and ratio==0.:
            continue
        loss+=k*(slope*slope+ratio*ratio)
        a1=k*slope
        a2=k*ratio/max(n,1.e-14)
        add_face(h,a,b,c,v,a1*tx+a2*nx,a1*ty+a2*ny,a1*tz+a2*nz)
        q0,q1,q2=a1*(nx-tx*dot)/u,a1*(ny-ty*dot)/u,a1*(nz-tz*dot)/u
        factor=-k*(.225*slope+border*ratio)/m
        add_face(hb,a,b,c,base,
                 factor*x+R[0,0]*q0+R[1,0]*q1+R[2,0]*q2,
                 factor*y+R[0,1]*q0+R[1,1]*q1+R[2,1]*q2,
                 factor*z+R[0,2]*q0+R[1,2]*q1+R[2,2]*q2)
    return loss


@njit(cache=True)
def edge_pressure(v,h,samples,normal,gap):
    loss=0.
    for i in range(len(samples)):
        a,b=samples[i]
        value=gap[i]
        for c in range(3):
            value+=normal[i,c]*(v[a,c]+v[b,c])*.5
        if value<0.:
            loss+=500.*value*value
            for c in range(3):
                delta=250.*value*normal[i,c]
                h[a,c]+=delta
                h[b,c]+=delta
    return loss


@njit(cache=True)
def pose_loss(x,grad,base,hb,indices,loc,axes,normal,spare,t,ref,area,K,edges,edgeK,
              links,N,margin,push,es,en,eg,rs,rn,rg):
    p=loc.copy()
    h=np.zeros_like(p)
    loss=0.
    for i in range(len(indices)):
        row=indices[i]
        c=spare[i]
        for axis in range(3):
            delta=0.
            for a in range(6):
                delta+=x[row,a]*axes[i,a,axis]
            p[i,axis]+=delta
            c+=normal[i,axis]*delta
        if c<0.:
            loss+=360.*c*c
            for axis in range(3):
                h[i,axis]+=360.*c*normal[i,axis]
    for k in range(len(edges)):
        a,b=edges[k]
        for axis in range(3):
            diff=(p[a,axis]-loc[a,axis])-(p[b,axis]-loc[b,axis])
            w=edgeK[k]*diff
            loss+=w*diff
            h[a,axis]+=w
            h[b,axis]-=w
    loss+=coupled(p,h,base,hb,t,ref,area,K)
    loss+=edge_pressure(p,h,es,en,eg)
    loss+=separate(p,h,rs,rn,rg,push*.75)
    loss+=vol_constraint(p,h,links,N,margin,push)
    for i in range(len(indices)):
        for a in range(6):
            for axis in range(3):
                grad[indices[i],a]+=axes[i,a,axis]*h[i,axis]
    return loss


def hinges(v,t,posed):
    """Folded hems should not turn inside out as their dihedral closes."""
    e=np.sort(t[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1)
    u,rev,cnt=np.unique(e,axis=0,return_counts=True,return_inverse=True)
    order=np.argsort(rev,kind='stable')
    a,b=order[cnt[rev[order]]==2].reshape(-1,2).T//3
    edges=u[cnt==2]
    tet=np.column_stack([edges,t[a].sum(1)-edges.sum(1),t[b].sum(1)-edges.sum(1)])
    tri=unit(faces(v,t))
    normal=(tri[a]*tri[b]).sum(1)
    test=v[tet]
    vol=np.linalg.det(test[:,1:]-test[:,:1])
    size=np.zeros(len(tet))
    for i in range(4):
        size=np.maximum(size,norm(np.cross(test[:,(i+1)%4]-test[:,i],test[:,(i+2)%4]-test[:,i])))
    sign=np.sign(vol)
    width=abs(vol)/np.maximum(.01,size)
    known=(normal<.15)&(width>.005)
    bad=np.zeros(len(tet),bool)
    for q in posed:
        n=unit(faces(q,t))
        dot=(n[a]*n[b]).sum(1)
        test=q[tet]
        gap=np.linalg.det(test[:,1:]-test[:,:1])*sign/np.maximum(.01,size)
        bad|=(dot<-.74)&(gap<.16*width)
    ids=np.flatnonzero(known&bad)
    out={}
    for i in ids:
        key=tuple(sorted(tet[i]))
        p=v[list(key)]
        ori=np.sign(np.linalg.det(p[1:]-p[:1]))
        out[key]=(ori/size[i],np.clip(.25*width[i],.01,.08))
    return out


def seam_limits(panel,v,j,w):
    # At the top of a lift the two sides of a rolled hem can have already
    # passed all the way through one another. A clear end pose alone is
    # insufficient. Preserve the sign of the narrow hinge through the lift.
    _,first,ids=np.unique(panel.raw,axis=0,return_index=True,return_inverse=True)
    positions=[skin(v[first],panel.points,j[first],w[first],r,m)*panel.scale
               for _,_,r,m in panel.probes]
    limits=hinges(v[first]*panel.scale,ids[panel.tri],positions)
    return {name:limits.copy() for name,*_ in panel.probes}


def relax(panel,v,J,W,saved,push,restore=False):
    """Three weights relative to the dominant joint, plus XYZ offset."""
    strain,jitter,steps=250.,.72,500
    _,first,ids=np.unique(panel.raw,axis=0,return_index=True,return_inverse=True)
    p=v[first].copy()
    t=ids[panel.tri]
    scale=panel.scale
    j=J[first]
    w=W[first].astype(float)
    order=np.argsort(-w,axis=1,kind='stable')
    j=np.take_along_axis(j,order,axis=1)
    w=np.take_along_axis(w,order,axis=1)
    marked=np.zeros(len(p),bool)
    data=[]
    sf=np.full((len(p),3),2.)
    ref=faces(p*scale,t)
    area=norm(ref)
    a,b,c=p[t].transpose(1,0,2)*scale
    width=area/np.maximum(1.e-8,np.maximum(norm(a-b),np.maximum(norm(b-c),norm(c-a))))
    weight=strain*np.clip(width**2,.05,1.5)
    weight[area<1.e-9]=0.
    if restore:
        raw_ref=faces(panel.raw[first]*scale,t)
        raw_area=norm(raw_ref)
        bad=(area<.55*raw_area)|(area>1.91*raw_area)
        marked[t[bad].ravel()]=True
    for name,mesh,r,m in panel.probes:
        posed=skin(p,panel.points,j,w,r,m)
        off=m-np.einsum('nij,nj->ni',r,panel.points)
        each=np.einsum('ncij,nj->nci',r[j],p)+off[j]
        dirs=(each[:,1:]-each[:,:1])*scale
        sf=np.maximum(sf,norm(dirs))
        R=np.einsum('nj,njik->nik',w,r[j])
        x=posed[ids]
        current=overlaps(x,panel.tri,panel.sheets,include_adjacent=True)
        if len(current)>300:
            return None
        known=saved.setdefault(name,{})
        onset_tets(panel.raw[first]*scale if name=="rest" else p*scale,posed*scale,t,current,known)
        pairs=np.asarray(list(known),int).reshape(-1,4)
        if len(pairs):
            marked[pairs.ravel()]=True
        axes=np.asarray(list(known.values()),float).reshape(-1,2)
        marked[t[current].ravel()]=True
        n=cofactor(R[t].mean(1))
        data.append((current,mesh,posed,dirs,R,n,pairs,axes))
    # Let four rings of neighbouring triangles share a correction.
    for _ in range(2 if restore else 4):
        marked[t[marked[t].any(1)].ravel()]=True
    rows=np.flatnonzero(marked)
    if not len(rows) or len(rows)>3500:
        return None
    active=t[marked[t].any(1)]
    f=marked[t].any(1)
    near=marked.copy()
    near[active.ravel()]=True
    outer=np.flatnonzero(near&~marked)
    selected=np.r_[rows,outer]
    inv=np.full(len(p),-1,int)
    inv[selected]=np.arange(len(selected))
    edges=np.unique(np.sort(active[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
    stiffness=.01/np.maximum(.2,norm(p[edges[:,0]]-p[edges[:,1]])*scale)**2
    allow=(w[rows,1:]>1.e-6)&(sf[rows]>2.)
    var=np.hstack([allow,np.ones((len(rows),3),bool)])
    lower=np.hstack([-np.minimum(w[rows,1:],.16)*sf[rows],np.full((len(rows),3),-jitter)])
    upper=np.hstack([np.minimum(w[rows,:1]/3.,.16)*sf[rows],np.full((len(rows),3),jitter)])
    bounds=np.stack([lower,upper],axis=2)[var]
    terms=[]
    # A linearized step must not move the surrounding hem into the skin.
    for current,mesh,posed,dirs,R,n,pairs,axes in data:
        sens=np.concatenate([dirs[rows]/sf[rows,:,None],R[rows].transpose(0,2,1)],axis=1)
        _,_,_,normal,g=mesh.project(posed[rows])
        margin=np.maximum(0.,g*scale-.42)
        mid=posed[edges].mean(1)
        _,_,_,en,eg=mesh.project(mid)
        ok=eg*scale<3.
        es,en,eg=inv[edges[ok]],en[ok],eg[ok]
        eg=eg*scale-.32-np.einsum('nj,nj->n',mid[ok]*scale,en)
        rs=inv[t[current]]
        rn,gap=candidate_axes(posed*scale,current,t)
        rg=np.where(gap>-.35,.07,.0)
        ok=(gap>-.35)&(push>=1.)
        rs,rn,rg=rs[ok],rn[ok],rg[ok]
        links=pairs
        axes,sep=axes.T
        terms.append((np.arange(len(rows)),posed[selected]*scale,sens,normal,margin,inv[active],
                      n[f],area[f],weight[f],inv[edges],stiffness,inv[links],axes,sep,push,es,en,eg,rs,rn,rg))
    k0=np.array([.002,.002,.002,.20,.20,.20])
    rest_terms=(inv[active],unit(ref[f]),area[f],.68,1.44,.52,weight[f])
    if restore:
        # A narrow triangle can accumulate several individually acceptable
        # squeezes. Measure the final size against the supplied pattern too.
        raw_terms=(inv[active],unit(raw_ref[f]),raw_area[f],.58,1.82,.26,weight[f])

    def objective(delta):
        x=np.zeros((len(rows),6))
        x[var]=delta
        grad=x*k0
        value=(x*grad).sum()
        base=p[selected]*scale
        base[:len(rows)]+=x[:,3:]
        hb=np.zeros_like(base)
        value+=penalty(base,hb,*rest_terms)
        if restore:
            value+=penalty(base,hb,*raw_terms)
        for term in terms:
            value+=pose_loss(x,grad,base,hb,*term)
        grad[:,3:]+=hb[:len(rows)]
        return value*.5,grad[var]

    opt=minimize(objective,np.zeros(len(bounds)),jac=True,bounds=bounds,method='L-BFGS-B',
                 options=dict(maxiter=steps,ftol=1.e-9,maxcor=8))
    if not np.all(np.isfinite(opt.x)):
        return None
    x=np.zeros((len(rows),6))
    x[var]=opt.x
    p[rows]+=x[:,3:]/scale
    delta=x[:,:3]/sf[rows]
    w[rows,1:]+=delta
    w[rows,0]-=delta.sum(1)
    w=np.maximum(0.,w)
    w/=w.sum(1,keepdims=True)
    return p[ids],j[ids],w[ids].astype('f4')
