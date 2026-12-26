"""Small angular clearance adjustments for recorded gestures, in the fitted rest frame."""
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.ndimage import gaussian_filter1d
from motion import BASIS,drive_supports

def normalized(v):
    return v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1.e-8)

def apply(m,v):
    return np.einsum('...ij,...j->...i',m,v)

def limit(x,c):
    return x*np.minimum(1.,c/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1.e-8))

def project(p,r):
    # Signed displacement along the normal of a local chest ellipsoid.
    u=p/r
    size=np.linalg.norm(u,axis=-1)
    surf=u/np.maximum(size[...,None],1.e-6)
    n=normalized(surf/r)
    return np.sum((p-surf*r)*n,axis=-1),n

def axes(k):
    n=np.arange(k)+.5
    z=2.*n/k-1.
    x=np.sqrt(1.-z*z)
    angle=n*2.399963
    return np.stack((np.cos(angle)*x,np.sin(angle)*x,z),axis=1)

class Clearance:
    def __init__(self,actor,fit,margin=.007,cap=17.,full=1.055,leg=1.12):
        names=list(fit['roles'])
        self.names=names
        self.parent=fit['parent']
        xyz=[];ids=[]
        for mesh in actor.doc['meshes']:
            for prim in mesh['primitives']:
                a=prim['attributes']
                if not {'POSITION','WEIGHTS_0','JOINTS_0'}<=a.keys():continue
                x=actor.array(a['POSITION'])@BASIS
                b=actor.array(a['JOINTS_0'])
                w=actor.array(a['WEIGHTS_0'])
                xyz.append(x)
                ids.append(b[np.arange(len(b)),np.argmax(w,axis=1)])
        data=np.vstack(xyz)
        owner=np.hstack(ids)
        h=np.ptp(data[:,2])
        if not np.isfinite(h) or h<1.e-6:raise ValueError('No usable stature for hand clearance.')
        self.p=p=fit['world_cm']*.01/h
        x=data/h
        core=np.isin(owner,[names.index(role) for role in ('pelvis','spine','chest','clavicle.L','clavicle.R')])
        waist=p[names.index('pelvis'),2]
        neck=p[names.index('neck'),2]
        self.samples=[]
        self.chest=[]
        self.cap=np.radians(cap)
        self.margin=margin
        self.height=h
        for t,role in [(.05,'pelvis'),(.34,'spine'),(.63,'chest'),(.83,'chest')]:
            z=waist+t*(neck-waist)
            q=x[core&(np.abs(x[:,2]-z)<.033)]
            if len(q)<18:continue
            lo,hi=np.quantile(q[:,:2],[.015,.985],axis=0)
            radius=np.clip((hi-lo)/2.,[.05,.032],[.122,.105])
            center=np.clip((hi+lo)/2.,p[0,:2]-.063,p[0,:2]+.063)
            self.chest.append((names.index(role),np.r_[center,z],np.r_[radius*full,.094 if t<.8 else .061]))
        # A thick torso relative to the reach leaves less room to fold
        # an arm in front of the chest. Measure this on the fitted actor.
        reach=np.mean([sum(np.linalg.norm(p[names.index(a+s)]-p[names.index(b+s)])
                     for a,b in (('upperarm','forearm'),('forearm','hand'))) for s in ('.L','.R')])
        depth=max((r[1] for _,_,r in self.chest),default=0.)
        self.bulk=float(np.clip((depth/max(reach,.001)-.345)/.068,0.,1.))
        for side in ('.L','.R'):
            # The front of a shirt, breastplate or overalls need not be an
            # ellipse. Use a separate, measured front patch on each side.
            sign=1. if side=='.L' else -1.
            lateral=(x[:,0]-p[0,0])*sign
            z=waist+.65*(neck-waist)
            front=x[core&(lateral>.028)&(lateral<.079)&(abs(x[:,2]-z)<.026)]
            if len(front)>20:
                y=float(np.quantile(front[:,1],.024))
                y=max(y,p[0,1]-.16)
                self.chest.append((names.index('chest'),np.array([p[0,0]+sign*.05,y+.041,z]),
                                    np.array([.054,.046,.064])))
            k=names.index('thigh'+side)
            end=p[names.index('shin'+side)]
            length=np.linalg.norm(end-p[k])
            if length>.09 and leg:
                # A seated or bowed actor can meet the hand at the front
                # of the trousers. Use the fitted thickness in the thigh frame.
                q=x[owner==k]
                frame=normalized(end-p[k])
                part=(q-p[k])@frame
                keep=(part>.17*length)&(part<.65*length)
                q=q[keep]
                if len(q)>15:
                    center=p[k]+.43*(end-p[k])
                    widths=(np.quantile(q[:,:2],.962,axis=0)-np.quantile(q[:,:2],.038,axis=0))*.5
                    center[:2]+=np.clip(np.median(q[:,:2],axis=0)-center[:2],-.021,.021)
                    self.chest.append((k,center,np.r_[leg*np.clip(widths,[.037,.044],[.085,.092]),.63*length]))
                # Use additional measured distal femur and patella samples.
                distal=[names.index(n+side) for n in ('thigh','kneeSupport','kneeQuarterSupport','kneeThreeQuarterSupport','shin') if n+side in names]
                q=x[np.isin(owner,distal)]
                for dz,anchor,span in ((.058,'thigh',.088),(0.,'kneeSupport',.067)):
                    z=end[2]+dz
                    slice_=q[np.abs(q[:,2]-z)<.018]
                    if len(slice_)<16 or anchor+side not in names:continue
                    lo,hi=np.quantile(slice_[:,:2],[.025,.975],axis=0)
                    center=np.clip((lo+hi)*.5,end[:2]-.025,end[:2]+.025)
                    radius=np.clip((hi-lo)*.5,.025,.060+.027*self.bulk)
                    span+=self.bulk*(.021 if dz else .032)
                    self.chest.append((names.index(anchor+side),np.r_[center,z],np.r_[radius*leg,span]))
            c,u,e,w=[names.index(role+side) for role in ('clavicle','upperarm','forearm','hand')]
            palm=[i for i,key in enumerate(names) if key.endswith(side) and key.startswith(
                ('hand','thumb','index','middle','ring','pinky','extra','grasp'))]
            fore=x[(owner==e)]
            hand=x[np.isin(owner,palm)]
            if min(len(hand),len(fore))<6:continue
            # Extremes along many directions include the sides of the thumb,
            # the fingertips, wrist and forearm. All lengths scale with stature.
            def boundary(q,count):
                return q[np.unique(np.argmax(axes(count)@q.T,axis=1))]
            axis=normalized(p[w]-p[e])
            def sections(q,axis):
                s=q@axis
                group=np.clip((s-s.min())*4./max(np.ptp(s),.001),0.,3.).astype(int)
                return np.vstack([boundary(q[group==i],15) for i in range(4) if np.any(group==i)])
            fore=sections(fore,axis)
            hand=sections(hand,normalized(hand.mean(0)-p[w]))
            upper=x[owner==u]-p[u]
            bone=p[e]-p[u]
            where=upper@bone/max(bone@bone,1.e-9)
            upper=upper[(where>.49)&(where<.948)]
            if len(upper):upper=sections(upper,normalized(bone))
            self.samples.append((c,u,e,w,fore-p[e],hand-p[w],upper))

    def adjust(self,local):
        if not self.chest or not self.samples:return {}
        p=self.p
        # Solve each arm with respect to the pelvis. Translation and root
        # motion cancel in this frame. The wrist keeps its original orientation.
        rot={0:np.broadcast_to(np.eye(3),(len(local),3,3))}
        pos={0:np.broadcast_to(p[0],(len(local),3))}
        for i in range(1,len(p)):
            if not self.names[i].startswith(('spine','chest','clavicle','upperarm','forearm','hand','thigh','kneeSupport')):continue
            k=self.parent[i]
            pos[i]=pos[k]+rot[k]@(p[i]-p[k])
            rot[i]=rot[k]@local[:,i]
        torso=[(rot[k],pos[k]+rot[k]@(center-p[k]),radius,self.names[k].startswith(('thigh','kneeSupport'))) for k,center,radius in self.chest]
        maximum=0.;moved=0;offset=0.
        for c,u,e,w,fore,hand,upper in self.samples:
            du=np.zeros((len(local),3))
            de=du.copy()
            v=pos[e]-pos[u]
            b=pos[w]-pos[e]
            fp=rot[e]@fore.T
            hp=rot[w]@hand.T
            up=rot[u]@upper.T
            sign=1. if self.names[w].endswith('.L') else -1.
            for iteration in range(13):
                a=Rotation.from_rotvec(du).as_matrix()
                g=a@Rotation.from_rotvec(de).as_matrix()
                elbow=pos[u]+apply(a,v)
                wrist=elbow+apply(g,b)
                patch=np.concatenate((elbow[:,None,:]+(g@fp).swapaxes(1,2),
                                   wrist[:,None,:]+hp.swapaxes(1,2),
                                   pos[u][:,None,:]+(a@up).swapaxes(1,2)),axis=1)
                depth=np.zeros(len(local))
                normal=np.zeros_like(du)
                at=np.zeros_like(du)
                high=np.zeros(len(local),bool)
                for r,center,radius,is_leg in torso:
                    q=(patch-center[:,None,:])@r
                    scaled=q/radius
                    close=np.einsum('ijk,ijk->ij',scaled,scaled)
                    ids=np.argmin(close,axis=1)
                    ix=np.arange(len(ids))
                    # Preserve neighboring guide samples for any active frame.
                    if np.all(close[ix,ids]>(1.+self.margin/min(radius))**2):continue
                    d,n=project(q[ix,ids],radius)
                    top=ids>=len(fore)+len(hand)
                    deficit=np.where(top,.0018,self.margin)-d
                    # Give any hand or forearm penetrations a final polish.
                    if iteration>=10:
                        deficit=np.where(top,0.,deficit)
                    if is_leg:
                        # Pick the exit side from the centre of the entire
                        # hand. A penetrating fingertip alone can alternate
                        # between the front and back of a thigh on a bow.
                        guide=normalized((q[:,len(fore):len(fore)+len(hand)].mean(axis=1)*.4+
                                   apply(r.swapaxes(1,2),wrist-center)*.6)/radius**2)
                        guide=normalized(gaussian_filter1d(guide,2.,axis=0,mode='nearest'))
                        lateral=np.column_stack((np.full(len(n),sign),-np.ones(len(n)),np.zeros(len(n))))
                        # A deep centre hit is especially unstable near the
                        # knee. Favour the outward, forward exit shared by the
                        # wrist and elbow until the shallow contact clears.
                        ahead=(guide*n).sum(1)
                        influence=np.clip((.85-ahead)/.65,0.,1.)
                        inner=np.clip((.002-d)/.026,0.,1.)
                        influence=np.maximum(influence,.80*inner)[:,None]
                        guide=normalized(guide+(.62+.58*inner)[:,None]*lateral)
                        n=normalized((1.-influence)*n+influence*guide)
                    pick=deficit>depth
                    normal[pick]=apply(r[pick],n[pick])
                    depth[pick]=deficit[pick]
                    high[pick]=top[pick]
                    at[pick]=np.where(((ids[pick]>=len(fore))&(~top[pick]))[:,None],wrist[pick],patch[ix[pick],ids[pick]])
                if not np.any(depth>1.e-4):break
                normal=normalized(gaussian_filter1d(normal,1.25,axis=0,mode='nearest'))
                j1=np.cross(at-pos[u],normal)
                j2=np.cross(at-elbow,normal)
                j2[high]=0.
                # A saturated elbow should not be asked to turn farther
                # just because the final iterations omit upper-arm samples.
                if iteration>=10:
                    depth*=np.clip((.785*self.cap-np.linalg.norm(de,axis=1))/(.10*self.cap),0.,1.)
                gain=.89*depth/(np.sum(j1*j1+.29*j2*j2,axis=1)+.001)
                du=limit(du+j1*gain[:,None],self.cap)
                de=limit(de+j2*(.29*gain)[:,None],self.cap*.8)
                if iteration in (1,4,7):
                    du=gaussian_filter1d(du,1.12,axis=0,mode='nearest')
                    de=gaussian_filter1d(de,1.12,axis=0,mode='nearest')
            if not np.any(du):continue
            du=gaussian_filter1d(du,1.85,axis=0,mode='nearest')
            de=gaussian_filter1d(de,1.85,axis=0,mode='nearest')
            a=Rotation.from_rotvec(du).as_matrix()
            g=a@Rotation.from_rotvec(de).as_matrix()
            # Realign the forearm toward the captured wrist without disturbing
            # the shoulder solution. Keep all samples at least as clear as the
            # original adjustment when the available space is already tight.
            elbow=pos[u]+apply(a,v)
            tip=apply(g,b)
            old=pos[w]-elbow
            cross=np.cross(normalized(tip),normalized(old))
            move=normalized(cross)*np.arcsin(np.clip(np.linalg.norm(cross,axis=1,keepdims=True),0.,1.))
            move=limit(move,self.cap*.80)
            if np.any(np.linalg.norm(move,axis=1)>.001):
                # A proximal collision often displaces the entire hand.
                # Restore its path only with the remaining elbow allowance.
                def probe(step):
                    delta=Rotation.from_rotvec(move*step[:,None]).as_matrix()
                    trial=delta@g
                    patch=np.concatenate((elbow[:,None,:]+(trial@fp).swapaxes(1,2),
                          (elbow+apply(trial,b))[:,None,:]+hp.swapaxes(1,2)),axis=1)
                    clearance=np.full(len(step),1.)
                    for r,center,radius,_ in torso:
                        q=(patch-center[:,None,:])@r
                        unit=q/radius
                        ids=np.argmin(np.einsum('nkj,nkj->nk',unit,unit),axis=1)
                        d,_=project(q[np.arange(len(ids)),ids],radius)
                        clearance=np.minimum(clearance,d)
                    turn=Rotation.from_matrix(a.swapaxes(1,2)@trial).magnitude()
                    return clearance,turn
                initial,_=probe(np.zeros(len(g)))
                floor=np.minimum(initial,self.margin*.75)-.00005
                score=np.zeros(len(g))
                for part in (.33,.66,1.):
                    free,turn=probe(np.full(len(g),part))
                    keep=(free>=floor)&(turn<self.cap*.80)&(score>part-.36)
                    score[keep]=part
                from scipy.ndimage import minimum_filter1d
                amount=gaussian_filter1d(minimum_filter1d(score,11),2.85,mode='nearest')
                g=Rotation.from_rotvec(move*amount[:,None]).as_matrix()@g
            # On a fast sweep a large clearance edit can look like a pause.
            # Limit the added wrist travel, leaving the captured motion intact.
            speed=np.linalg.norm(np.diff(pos[w],axis=0,prepend=pos[w][:1]),axis=1)
            speed=gaussian_filter1d(speed,2.,mode='nearest')
            shift=np.linalg.norm(apply(a,v)+apply(g,b)-v-b,axis=1)
            pace=np.clip((speed-.014)/.026,0.,1.)
            cap=(1.-pace)*.093+pace*.028
            gain=gaussian_filter1d(np.minimum(1.,cap/np.maximum(shift,1.e-8)),1.8,mode='nearest')
            if np.min(gain)<.9999:
                turn=Rotation.from_matrix(a.swapaxes(1,2)@g).as_rotvec()
                du=du*gain[:,None]
                a=Rotation.from_rotvec(du).as_matrix()
                g=a@Rotation.from_rotvec(turn*gain[:,None]).as_matrix()
            # A hand buried inside a loose costume can alternate between
            # opposite escape directions even with very little source motion.
            # Smooth only the correction near those discontinuities.
            if len(g)>1:
                from scipy.ndimage import maximum_filter1d
                bend=Rotation.from_matrix(a.swapaxes(1,2)@g).as_rotvec()
                for _ in range(3):
                    speed=np.linalg.norm(np.diff(Rotation.from_matrix(g).as_rotvec(),axis=0),axis=1)
                    if np.max(speed)<.080:break
                    hazard=np.clip((speed-.072)/.040,0.,1.)
                    gate=maximum_filter1d(np.maximum(np.r_[0.,hazard],np.r_[hazard,0.]),9)
                    mix=gaussian_filter1d(gate,1.65,mode='nearest')[:,None]
                    du+=mix*(gaussian_filter1d(du,2.65,axis=0,mode='nearest')-du)
                    bend+=mix*(gaussian_filter1d(bend,2.65,axis=0,mode='nearest')-bend)
                    a=Rotation.from_rotvec(du).as_matrix()
                    g=a@Rotation.from_rotvec(bend).as_matrix()
            # If the elbow and shoulder have run out of clearance on a
            # loose coat, move the shoulder root a little along its arc.
            # Preserve world rotations from the upper arm down.
            shoulder=a@rot[u]
            lower=g@rot[e]
            base=rot[c]
            extra=np.zeros_like(du)
            effort=np.clip((np.linalg.norm(du,axis=1)/self.cap-.78)/.20,0.,1.)
            if np.any(effort):
                elbow=pos[u]+apply(a,v)
                wrist=elbow+apply(g,b)
                patch=np.concatenate((elbow[:,None,:]+(g@fp).swapaxes(1,2),
                                      wrist[:,None,:]+hp.swapaxes(1,2),
                                      pos[u][:,None,:]+(a@up).swapaxes(1,2)),axis=1)
                axis=pos[u]-pos[c]
                numer=np.zeros_like(du)
                denom=np.zeros(len(du))
                for r,center,radius,is_leg in torso:
                    q=(patch-center[:,None,:])@r
                    unit=q/radius
                    idx=np.argmin(np.einsum('nki,nki->nk',unit,unit),axis=1)
                    d,n=project(q[np.arange(len(idx)),idx],radius)
                    amount=np.maximum(0.,-d-.001)
                    j=np.cross(axis,apply(r,n))
                    numer+=j*amount[:,None]**2
                    denom+=(np.sum(j*j,axis=1)+.00045)*amount
                lift=limit(numer/np.maximum(1.e-9,denom[:,None]),np.radians(6.))
                lift=gaussian_filter1d(lift*(effort*(1.-pace))[:,None],2.3,axis=0,mode='nearest')
                lift=Rotation.from_rotvec(lift).as_matrix()
                extra=apply(lift,axis)-axis
                base=lift@rot[c]
                local[:,c]=rot[self.parent[c]].swapaxes(1,2)@base
            # A saturated shoulder may still have room to lift the elbow.
            # Preserve both the captured hand orientation and the forearm
            # direction by moving the forearm as one rigid segment.
            if self.bulk and np.any(effort):
                arm=apply(a,v)
                shift=np.zeros_like(du)
                carried=np.concatenate(((g@fp).swapaxes(1,2),
                                      apply(g,b)[:,None,:]+hp.swapaxes(1,2)),axis=1)
                for _ in range(3):
                    reach=apply(Rotation.from_rotvec(shift).as_matrix(),arm)
                    patch=(pos[u]+extra+reach)[:,None,:]+carried
                    numer=np.zeros_like(shift)
                    denom=np.zeros(len(shift))
                    for r,center,radius,is_leg in torso:
                        q=(patch-center[:,None,:])@r
                        scaled=q/radius
                        idx=np.argmin(np.einsum('nki,nki->nk',scaled,scaled),axis=1)
                        d,n=project(q[np.arange(len(idx)),idx],radius)
                        gap=np.maximum(0.,.002-d)
                        tangent=np.cross(reach,apply(r,n))
                        numer+=tangent*gap[:,None]**2
                        denom+=(np.sum(tangent*tangent,axis=1)+.002)*gap
                    if not np.any(denom):break
                    shift=limit(shift+numer/np.maximum(1.e-9,denom[:,None]),np.radians(7.5)*self.bulk)
                shift=gaussian_filter1d(shift*(effort*(1.-pace))[:,None],2.4,axis=0,mode='nearest')
                a=Rotation.from_rotvec(shift).as_matrix()@a
                du=Rotation.from_matrix(a).as_rotvec()
                shoulder=a@rot[u]
            local[:,u]=base.swapaxes(1,2)@shoulder
            local[:,e]=shoulder.swapaxes(1,2)@lower
            local[:,w]=lower.swapaxes(1,2)@rot[w]
            turn=np.linalg.norm(du,axis=1)
            delta=extra+apply(a,v)+apply(g,b)-v-b
            maximum=max(maximum,float(np.rad2deg(turn.max())))
            offset=max(offset,float(self.height*1000.*np.linalg.norm(delta,axis=1).max()))
            moved+=int((turn>.001).sum())
        if moved:drive_supports(local,self.names)
        return dict(adjusted_arm_frames=moved,max_shoulder_offset_deg=round(maximum,3),wrist_mm=round(offset,3))
