"""Precompute a short walking drape on the new Blender timeline only.

The independent skirt already passed the weight-transfer checks. A sparse
surface solve follows the moving leg envelope and the floor. Preserve the
ordered UV splits. Decline the whole cache on an ambiguous fit, a contact,
a reversal, a severe area change or excessive step or support displacement.
"""
import json
import numpy as np
from numba import njit
from scipy.sparse import coo_matrix,diags
from scipy.sparse.linalg import splu
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import minimize
import garment_fit as gf
import garment_motion as gm
from garment_fit import Surface
from playback_skirt import _unique,_rotations,_bounds,_crossing,_stats,meshes
from motion import fk, skin
from face_sdk import Asset

class Sheet:
    def __init__(self,bodyFaces,body,cloth,tri,height,fit,bj):
        self.b=Surface(body,bodyFaces)
        self.c=Surface(cloth,tri)
        e=np.sort(tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1)
        e=np.unique(e,axis=0)
        a,b=self.edges=e.T
        diff=self.diff=cloth[a]-cloth[b]
        weights=np.clip((height*.012/np.maximum(gm.norm(diff),.00001))**2,.15,4.)
        c=coo_matrix((np.tile([1.,-1.],len(a)),(np.repeat(np.arange(len(a)),2),e.ravel())),shape=(len(a),len(cloth))).tocsc()
        self.ht=height
        self.grad=c.T@diags(weights)
        lap=self.grad@c
        z=(cloth[:,2].max()-cloth[:,2])/height
        pin=self.pin=.11+2.*np.clip(1.-z/.245,0.,1.)**2
        self.stiff=lap+diags(pin*.5)
        self.solve=splu((lap+diags(pin)).tocsc()).solve
        self.low=np.clip((.135-(cloth[:,2]-cloth[:,2].min())/height)/.12,0.,1.)**2
        self.solve_z=splu((lap+diags(pin+self.low*.18)).tocsc()).solve
        self.mask=(body[:,2]<height*.48)
        self.leg=np.flatnonzero(self.mask & np.array([s.startswith(("pelvis","thigh","shin","knee","foot","toe")) for s in fit["roles"]])[bj[:,0]])
        self.hands=np.flatnonzero(np.array([s.startswith(('thumb','index','ring','little','hand','middle','pinky','forearm')) for s in fit['roles']])[bj[:,0]])
        self.gap=splu((lap+diags(.095+.08*pin)).tocsc()).solve
        self.edges=a,b
        self.t=tri
        self.verts=cloth
    def metrics(self,x,skin,sR):
        c,b=self.c,self.b
        return (_crossing(x,c.tri,skin,b.tri,b.limits,b.index,False),_crossing(x,c.tri,x,c.tri,_bounds(x,c.tri,c.index),c.index,True),*gm._diagnose(self.verts,x,self.t,sR))
    def frame(self,v,R,bv):
        a,c=self.edges
        R1=(R[a]+R[c])*.5
        ideal=np.einsum('nij,nj->ni',R1,self.diff)
        x=self.solve(self.grad@ideal+self.pin[:,None]*v)
        x[:,2]=self.solve_z(self.grad@ideal[:,2]+(self.pin+self.low*.18)*v[:,2])
        base=x.copy()
        # Walkers in the pelvis frame, keeping the hem envelope.
        material=self.verts
        leg=bv[self.leg]
        x[:,2]+=self.low*(min(v[:,2].min(),bv[:,2].min())-x[:,2].min())
        side=material[:,1]+.012*self.ht
        use=(material[:,2]<.45*self.ht)&(abs(side)>.028*self.ht)
        sign=np.sign(side[use])
        best=boundary(x[use],leg,sign,self.ht)
        desired=best-x[use,1]*sign
        lift=np.zeros(len(x))
        lift[use]=np.maximum(0.,desired)
        lift*=np.clip((.45*self.ht-material[:,2])/(.054*self.ht),0.,1.)
        push=lift*np.sign(side)
        # smooth positive lift along the sheet
        low=push.copy()
        for _ in range(14):
            y=self.gap(low*.095)
            low=y+np.sign(push)*np.maximum(0.,(push-y)*np.sign(push))
        x[:,1]+=low
        return base,x
    def adjust(self,v,R,bv,base,x):
        side=self.verts[:,1]+.012*self.ht
        use=(self.verts[:,2]<.45*self.ht)&(abs(side)>.028*self.ht)
        sign=np.sign(side[use])
        b=self.b
        b.limits=_bounds(bv,b.tri,b.index)
        # Recheck after temporal filtering so that a fast foot is not clipped.
        best=boundary(x[use],bv[self.leg],sign,self.ht)
        desired=best-x[use,1]*sign
        push=np.zeros(len(x))
        push[use]=np.maximum(0.,desired)*sign
        push*=np.clip((.43*self.ht-self.verts[:,2])/(.054*self.ht),0.,1.)
        low=push.copy()
        for _ in range(8):
            y=self.gap(low*.095)
            low=y+np.sign(push)*np.maximum(0.,(push-y)*np.sign(push))
        x[:,1]+=low
        x[:,2]+=self.low*(min(v[:,2].min(),bv[:,2].min())-x[:,2].min())
        target=x.copy()
        rest=gm.faces(self.verts,self.t)
        length=gm.norm(rest)
        transported=np.einsum('nij,nj->ni',gm.cofactor(R[self.t].mean(1)),rest)
        reference=gm.unit(transported)
        scale=length*14.
        scale[length<1.e-10]=0.
        minz=min(v[:,2].min(),bv[:,2].min())
        floor=x[:,2].argmin()
        direction=target[use,1]-.001*self.ht*sign
        ids=np.flatnonzero(use)
        c=self.c
        c.vertices=x
        c.faces=x[c.tri]
        c.limits=_bounds(x,c.tri,c.index)
        c.normals=gf._normals(x,c.tri)
        hand=bv[self.hands]
        ht,bc,anchor,hn,dist=c.project(hand)
        close=(dist<.007*self.ht)&(gm.norm(hand-anchor)<.022*self.ht)
        ht=ht[close];bc=bc[close];hn=hn[close];dist=dist[close]-.005*self.ht
        def evaluate(z):
            delta=z.reshape(-1,3)
            mesh=target+delta
            grad=self.stiff@(mesh-base)
            value=np.sum(grad*(mesh-base))+.08*np.sum(delta*delta)
            grad+=.08*delta
            penetration=np.minimum(0.,(mesh[ids,1]-direction)*sign)
            g=np.minimum(0.,mesh[:,2]-minz)
            g[floor]=mesh[floor,2]-minz
            value+=12.*np.sum(penetration**2)+24.*np.sum(g*g)
            grad[ids,1]+=12.*penetration*sign
            grad[:,2]+=24.*g
            if len(ht):
                offset=np.einsum('ij,ijk,ik->i',bc,delta[ht],hn)
                error=np.maximum(0.,offset-dist)
                value+=7.*np.sum(error**2)
                np.add.at(grad,ht,(7.*error[:,None]*hn)[:,None,:]*bc[:,:,None])
            value+=gm.penalty(mesh,grad,self.t,reference,length,.70,1.61,.78,scale)
            return value*.5,grad.ravel()
        res=minimize(evaluate,np.zeros(x.size),method='L-BFGS-B',jac=True,options={'maxiter':160,'maxcor':6,'ftol':1.e-8})
        x+=res.x.reshape(-1,3)
        x[:,2]+=self.low*(minz-x[:,2].min())
        return x,base

@njit(cache=True)
def boundary(v,body,sign,h):
    out=np.full(len(v),-10.)
    for i,(x,y,z) in enumerate(v):
        for j in range(len(body)):
            m=sign[i]*body[j,1]
            if m<out[i]-.004*h:continue
            dx=max(0.,abs(body[j,0]-x)-.014*h)
            dz=max(0.,abs(body[j,2]-z)-.020*h)
            val=m+.011*h-2.5*dx-1.7*dz
            if val>out[i]:out[i]=val
    return out

def soften(rows,vertices,h,amount=1.16):
    mix=np.clip((.37-vertices[:,2]/h)/.14,0.,1.)
    original=np.array(rows)
    blurred=gaussian_filter1d(original,amount,axis=0,mode='nearest')
    return original+(blurred-original)*mix[None,None,:,None]

def refine_timing(sheet,keys,rotations,points,parent,bv,bj,bw,j,w):
    """Test 1/4, 1/2 and 3/4 between keys and correct a grazing interval.
    Additional absolute keys are expressed in rest space. An untouched
    midpoint gives identical linear interpolation to the original keys.
    """
    from scipy.spatial.transform import Rotation
    keys=np.asarray(keys)
    delta=rotations[1:]@rotations[:-1].swapaxes(-1,-2)
    rv=Rotation.from_matrix(delta.reshape(-1,3,3)).as_rotvec()
    def between(fraction):
        return Rotation.from_rotvec(fraction*rv).as_matrix().reshape(delta.shape)@rotations[:-1]
    quarter,half,late=[between(f) for f in (.25,.5,.75)]
    corrected=[]
    for i,(u,v) in enumerate(zip(keys[:-1],keys[1:])):
        samples=[]
        risk=False
        for fraction,pose in zip((.25,.5,.75),(quarter[i],half[i],late[i])):
            r,m=fk(points,parent,pose)
            b=skin(bv,points,bj,bw,r,m)
            cloth=skin(sheet.verts,points,j,w,r,m)
            R=np.einsum('nj,njik->nik',w,r[j])
            def grade(positions,R=R,b=b,cloth=cloth):
                sheet.b.limits=_bounds(b,sheet.b.tri,sheet.b.index)
                x=cloth+np.einsum('nij,nj->ni',R,positions-sheet.verts)
                return sheet.metrics(x,b,R)
            result=grade((1.-fraction)*u+fraction*v)
            risk=risk or any(result)
            samples.append((cloth,R,b,grade,result))
        if not risk:continue
        cloth,R,b,_,_=samples[1]
        if np.linalg.det(R).min()<.25:continue
        mid=(u+v)*.5
        start=cloth+np.einsum('nij,nj->ni',R,mid-sheet.verts)
        if not any(s[4][0] or s[4][1] for s in samples):
            # A triangle that just crosses an area threshold usually needs
            # only a small change in its edge. Minimize midpoint movement.
            terms=[]
            rest=gm.faces(sheet.verts,sheet.t)
            length=gm.norm(rest)
            for s,k,f in zip(samples,((u+mid)*.5,mid,(mid+v)*.5),(.5,1.,.5)):
                mesh=s[0]+np.einsum('nij,nj->ni',s[1],k-sheet.verts)
                terms.append((mesh,s[1]*f,gm.unit(gm.faces(mesh,sheet.t))))
            def smooth(z):
                d=z.reshape(-1,3)
                cost=float(np.sum(d*d))
                gradient=d.copy()
                for mesh,A,N in terms:
                    actual=mesh+np.einsum('nij,nj->ni',A,d)
                    g=np.zeros_like(mesh)
                    cost+=gm.penalty(actual,g,sheet.t,N,length,.55,1.88,0.,length*3.)
                    gradient+=np.einsum('nji,nj->ni',A,g)
                return cost*.5,gradient.ravel()
            adjustment=minimize(smooth,np.zeros(mid.size),method='L-BFGS-B',jac=True,
                                options={'maxiter':35,'ftol':1.e-11}).x.reshape(-1,3)
        else:
            base,_=sheet.frame(cloth,R,b)
            candidate,_=sheet.adjust(cloth,R,b,base,start.copy())
            adjustment=np.linalg.solve(R,(candidate-start)[...,None])[...,0]
        adjustment*=np.minimum(1.,.005*sheet.ht/np.maximum(gm.norm(adjustment),1.e-8))[:,None]
        for factor in (.4,.55,.70,.9,1.):
            trial=mid+factor*adjustment
            checks=[s[3](k) for s,k in zip(samples,((u+trial)*.5,trial,(v+trial)*.5))]
            if np.isfinite(trial).all() and not np.any(checks):
                corrected.append((i,trial))
                break
    if not corrected:return keys,[]
    out=np.empty((2*len(keys)-1,*keys.shape[1:]),'f4')
    out[::2]=keys
    out[1::2]=(keys[:-1]+keys[1:])*.5
    for i,trial in corrected:out[2*i+1]=trial
    return out,[i+1 for i,_ in corrected]

def candidate(actor,fit,body,skirt,target):
    names=fit['roles'].tolist()
    data=_rotations(actor,names)
    if not data:return {}
    rotations,spans=data
    if len(spans)!=1 or not 30<=len(rotations)<=200:return {}
    # Recheck the imported rest frame before using the forward direction.
    bv,bt,bj,bw,_=_unique(*meshes(actor,body))
    p,t,j,w,inv=_unique(*meshes(actor,[skirt]))
    if not 300<=len(p)<=6000 or not 300<=len(t)<=12000 or len(bv)>95000:return {}
    if len(inv)>32000:return {}
    h=float(np.ptp(bv[:,2]))
    if not .2<h<5.:return {}
    points=fit['world_cm']*.01
    if np.linalg.norm(points[0,:2])>.075*h:return {}
    if not .45*h<=p[:,2].max()<=.68*h or not -.01*h<=p[:,2].min()<.14*h:return {}
    if np.ptp(p[:,0])<.34*h or np.ptp(p[:,1])<.24*h:return {}
    if np.min(gm.norm(gm.faces(p,t)))<1.e-10*h*h:return {}
    print('  Checking the walking skirt on the Blender timeline.',flush=True)
    sheet=Sheet(bt,bv,p,t,h,fit,bj)
    if not len(sheet.leg):return {}
    frames=[fk(points,fit['parent'],q) for q in rotations]
    def deform(r,m):
        b=skin(bv,points,bj,bw,r,m)
        v=skin(p,points,j,w,r,m)
        R=np.einsum('nj,njik->nik',w,r[j])
        return v,R,b
    # Filter the surface targets in time before enforcing displacement,
    # clearance and support. Do not average through cuts between actions.
    path=[sheet.frame(*deform(r,m)) for r,m in frames]
    filtered=soften(path,p,h)
    poses=[]
    source=[]
    adjusted=[]
    original_checks=[]
    checks=[]
    floor_error=0.
    for i,(r,m) in enumerate(frames):
        v,R,b=deform(r,m)
        if np.linalg.det(R).min()<.25:return {}
        x,_=sheet.adjust(v,R,b,*filtered[i])
        if not np.isfinite(x).all():return {}
        shift=np.linalg.solve(R,(x-v)[...,None])[...,0]
        if gm.norm(shift).max()>.36*h:return {}
        position=(p+shift).astype('f4')
        result=v+np.einsum('nij,nj->ni',R,position-p)
        step=abs(min(result[:,2].min(),b[:,2].min())-min(v[:,2].min(),b[:,2].min()))
        floor_error=max(floor_error,step)
        if floor_error>.00008*h:return {}
        original_checks.append(sheet.metrics(v,b,R))
        checks.append(sheet.metrics(result,b,R))
        if any(checks[-1]):return {}
        poses.append(position)
        source.append(v)
        adjusted.append(result)
    before=_stats(np.asarray(original_checks))
    if not before['skin']['frames']:return {}
    def motion_stats(q):
        steps=gm.norm(np.diff(q,axis=0))
        accel=gm.norm(np.diff(q,n=2,axis=0))
        return np.array([steps.max(),np.quantile(steps,.99),accel.max(),np.quantile(accel,.99)])
    old=motion_stats(source)
    new=motion_stats(adjusted)
    if np.any(new>np.array([1.20,1.15,1.40,1.40])*old+.003*h):return {}
    sampled,intervals=refine_timing(sheet,poses,rotations,points,fit['parent'],bv,bj,bw,j,w)
    np.savez(target,rest=p.astype('f4'),index=inv,poses=sampled)
    return dict(frames=len(frames),surface=skirt,refined_intervals=intervals,before=before,after=_stats(np.array(checks)),
                floor_change_mm=float(floor_error*1000),motion_before_mm=(old*1000).tolist(),
                motion_after_mm=(new*1000).tolist())

def prepare(folder,glb,target):
    """Caller has just accepted an isolated walking skirt on this asset."""
    rows=json.loads((folder/'surfaces.json').read_text(encoding='utf8'))
    body=[s['mesh'] for s in rows if s.get('method')=='Body correspondence']
    skirt,=[s['mesh'] for s in rows if s.get('method')=='Motion-constrained lower garment']
    with np.load(folder/'skin.npz',allow_pickle=False) as raw:
        fit={k:raw[k] for k in ('roles','world_cm','parent')}
    return candidate(Asset(glb),fit,body,skirt,target)
