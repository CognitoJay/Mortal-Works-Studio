"""Weight an independent hem or fitted leg layer against a finished body.

Use the actual leg motion of the exported armature. Work once per unique
rest point, then restore the original row order and split shading attributes.
Only weights are returned. All candidate checks use the stored float32 values.
"""
import numpy as np
from scipy.spatial.transform import Rotation
from garment_contact import overlaps, penetrates
from garment_layers import blur
from garment_motion import Panel, balance, _diagnose, main_sheet, candidate_axes
from motion import drive_supports, fk, skin


def ramp(x,lo,hi,softness):
    t=np.clip((x-lo)/(hi-lo),0.,1.)
    return t*t*(3.-2.*t)*softness+t*(1.-softness)


def skirt_weights(v,j,w,panel):
    """Carry a wide open skirt over both legs. Avoid a split in the middle
    and eliminate the unwanted toe and heel motion of nearest-skin transfer.
    """
    from bind04 import reduce_cols
    names=panel.fit['roles'].tolist()
    x,y,z=((v-panel.center)/panel.h).T
    pelvis=panel.points[names.index('pelvis')]
    knees=[panel.points[names.index('shin.'+s)] for s in ('L','R')]
    knee=(np.mean(knees,axis=0)[2]-panel.center[2])/panel.h
    hip=(pelvis[2]-panel.center[2])/panel.h
    width=np.clip(np.ptp(x[z<knee])*.216,.085,.14)
    spread=np.clip((hip-knee)*.81,.14,.205)
    left=ramp(x,-width,width,.45)
    q=ramp(z,knee+spread,knee-spread,.55)
    legs=ramp(z,hip+.044,hip-.11,.8)
    a,b=np.clip(q*2.,0.,1.),np.clip(q*2.-1.,0.,1.)
    fields={k:(w*(j==k)).sum(1)*(1.-legs) for k in np.unique(j)}
    for side,amount in [('L',left),('R',1.-left)]:
        for role,mass in [('thigh',1.-a),('kneeSupport',a-b),('shin',b)]:
            k=names.index(role+'.'+side)
            fields[k]=fields.get(k,0.)+mass*amount*legs
    return reduce_cols(fields,len(v))[:2]


class LegPanel(Panel):
    short_edges=True
    contact_margin=.55

    def configs(self):
        yield 'rest',np.tile(np.eye(3),(len(self.points),1,1)),self.points
        for name in ('Stride','Knees'):
            yield name,*fk(self.points,self.fit['parent'],self.clips[name][1][2])
        walk=self.clips.get('Walk in place')
        if walk is not None:
            for i in range(0,len(walk[1])-1,max(1,(len(walk[1])-1)//12)):
                yield 'walk'+str(i),*fk(self.points,self.fit['parent'],walk[1][i])

    def bend_samples(self,residual):
        if not residual:
            return []
        local=self.clips['Knees'][1][2]
        axes=Rotation.from_matrix(local).as_rotvec()
        tests=[]
        for amount in (.35,.46,.60,.9):
            r,m=fk(self.points,self.fit['parent'],Rotation.from_rotvec(axes*amount).as_matrix())
            tests.append(('sweep',None,r,m))
        return tests


class Trousers(LegPanel):
    """Check both the forward swing and the moment the feet pass."""

    def configs(self):
        yield from super().configs()
        names=self.fit['roles'].tolist()
        for passing in (False,True):
            for side,other in (('L','R'),('R','L')):
                pose=np.tile(np.eye(3),(len(names),1,1))
                def angle(key,x,y=0.,z=0.):
                    pose[names.index(key)]=Rotation.from_rotvec(np.deg2rad([x,y,z])).as_matrix()
                if passing:
                    name='pass'+side
                    angle('spine',3.)
                    angle('chest',1.14)
                    front=(-25.,2.,5.,54.,-5.)
                    back=(9.,12.,0.,4.,-7.)
                else:
                    name='step'+side
                    front=(-30.,2.,6.,12.,4.)
                    back=(25.,5.,2.,12.,-7.)
                # Keep a small outward toe angle on the planted foot so
                # the two boot soles have space as the raised leg passes.
                for leg,(pitch,roll,yaw,knee,foot) in ((side,front),(other,back)):
                    sign=1 if leg=='L' else -1
                    angle('thigh.'+leg,pitch,roll*sign,yaw*sign)
                    angle('shin.'+leg,knee)
                    angle('foot.'+leg,foot)
                    if passing and leg==other:
                        swivel=Rotation.from_rotvec([0.,0.,np.deg2rad(4.*sign)]).as_matrix()
                        index=names.index('foot.'+leg)
                        pose[index]=swivel@pose[index]
                yield name,*fk(self.points,self.fit['parent'],drive_supports(pose,names))


class Drape(LegPanel):
    short_edges=False
    # A wide pleat can intersect the leg between its corners.
    contact_margin=1.75

    def configs(self):
        yield from super().configs()
        # Check the rear waistband against the small of the back when
        # the torso leans or tilts away from the hips.
        names=self.fit['roles'].tolist()
        for direction in (-1.,1.):
            pose=np.tile(np.eye(3),(len(self.points),1,1))
            def angle(role,x,y=0.):
                pose[names.index(role)]=Rotation.from_rotvec(np.deg2rad([x,y,0.])).as_matrix()
            angle('spine',-9.,direction*6.)
            angle('chest',-4.,direction*3.)
            for side in ('.L','.R'):
                angle('thigh'+side,5.)
                angle('shin'+side,4.)
                angle('foot'+side,-9.)
            yield 'lean'+str(direction),*fk(self.points,self.fit['parent'],drive_supports(pose,names))

    def bend_samples(self,residual):
        samples=super().bend_samples(residual)
        local=self.clips['Knees'][1][2]
        for name,side in [('left','.L'),('right','.R')]:
            moving=np.char.endswith(self.fit['roles'],side)
            pose=np.where(moving[:,None,None],local,np.eye(3))
            samples.append((name,None,*fk(self.points,self.fit['parent'],pose)))
        return samples


def _mix(left,right,fraction):
    """Mix channels by their joint index, then restore the four-weight cap."""
    from bind04 import reduce_cols
    fields={}
    for (j,w),amount in [(left,1.-fraction),(right,fraction)]:
        for k in np.unique(j):
            fields[k]=fields.get(k,0.)+(w*(j==k)).sum(1)*amount
    return reduce_cols(fields,len(fraction))[:2]


def _press(panel,v,j,w):
    if isinstance(panel,Drape):
        j,w=balance(panel,v,j,w,conditioned=True,playback=True)
    for _ in range(2):
        j,w=balance(panel,v,j,w,conditioned=True,residual=True,playback=True)
    return j,w


class _Floor:
    """For the contact solver, use the nearer of the skin and support plane."""
    def __init__(self,mesh,margin):
        self.mesh=mesh
        self.z=mesh.vertices[:,2].min()+margin

    def project(self,p):
        a,b,c,n,g=self.mesh.project(p)
        gap=p[:,2]-self.z
        mask=gap<g
        n[mask]=[0.,0.,1.]
        g[mask]=gap[mask]
        return a,b,c,n,g


def _floor_gap(panel,v,j,w):
    gaps=[]
    for name,mesh,r,m in panel.probes:
        if name.startswith('walk'):
            hem=skin(v,panel.points,j,w,r,m)[:,2].min()
            gaps.append(hem-mesh.vertices[:,2].min())
    return min(gaps,default=np.inf)


def _hem(panel,v,j,w):
    """Solve the knee fold without foot motion. If the hem sweeps through
    the floor, give just that region access to the ankle channels. The floor
    follows the lowest point of each walk pose, independent of root motion.
    """
    from bind04 import reduce_cols
    from copy import copy
    j,w=skirt_weights(v,j,w,panel)
    folded=_press(panel,v,j,w)
    if _floor_gap(panel,v,*folded)>=panel.h*.003:
        return folded
    z=(v[:,2]-panel.center[2])/panel.h
    share=ramp(z,.15,.04,.6)*.9
    names=panel.fit['roles'].tolist()
    fields={k:(w*(j==k)).sum(1) for k in np.unique(j)}
    for side in ('.L','.R'):
        shin,foot=names.index('shin'+side),names.index('foot'+side)
        if shin in fields:
            fields[foot]=fields.get(foot,0.)+fields[shin]*share
            fields[shin]*=1.-share
    walking=copy(panel)
    walking.probes=[(name,_Floor(mesh,.003*panel.h) if name.startswith('walk') else mesh,r,m)
                    for name,mesh,r,m in panel.probes]
    hem=_press(walking,v,*reduce_cols(fields,len(v))[:2])
    return _mix(folded,hem,ramp(z,.24,.12,.8))


def _drape(panel,v,j,w):
    """Keep waistband pressure local so it cannot pull the walking hem."""
    from copy import copy
    swing=copy(panel)
    swing.probes=[pose for pose in panel.probes if not pose[0].startswith('lean')]
    fitted=_hem(swing,v,j,w)
    for name,mesh,r,m in panel.probes:
        if name.startswith('lean') and penetrates(skin(v,panel.points,*fitted,r,m),panel.tri,mesh):
            waist=fitted
            for _ in range(2):
                waist=balance(panel,v,*waist,conditioned=True,residual=True,playback=True)
            z=(v[:,2]-panel.center[2])/panel.h
            return _mix(fitted,waist,ramp(z,.44,.49,.85))
    return fitted


def _prepare(kind,part,j,w,height,center):
    if kind not in ('skirt','bottom','shoe') or part.get('has_morphs'):
        return
    v=part['position'].astype('f4').astype(float)
    if not 80<=len(v)<=400000 or not len(part['triangles']):
        return
    if not np.isfinite(v).all() or not np.isfinite(w).all():
        return
    p,first,ids=np.unique(v,axis=0,return_index=True,return_inverse=True)
    if not 80<=len(p)<=60000:
        return
    tri=ids[part['triangles']].astype('i4')
    # Composite outfits can contain a second shell and embedded fasteners.
    # Leave these with their existing transfer unless all belong to one sheet.
    if main_sheet(p,tri).max()>0:
        return
    x,y,z=((p-center)/height).T
    if kind=='shoe':
        if z.max()>.20 or np.min(np.abs(x))<.005 or x.min()*x.max()<=0.:
            return
    elif kind=='bottom':
        if z.max()<.46 or z.min()>.23 or x.min()>-.03 or x.max()<.03:
            return
        low=z<.26
        if not low.any() or np.min(np.abs(x[low]))<.006:
            return
    else:
        if (len(p)>20000 or not .01<z.min()<.27 or not .45<z.max()<.68 or
                not .28<np.ptp(x)<.66 or np.ptp(y)>.52):
            return
        low=z<z.min()+.085
        high=z>z.max()-.045
        if min(low.sum(),high.sum())<12 or np.ptp(x[low])<np.ptp(x[high])*1.18:
            return
        if not (x[low].min()<-.105 and x[low].max()>.105 and np.min(abs(x[low]))<.026):
            return
    if not np.array_equal(j,j[first[ids]]) or not np.array_equal(w,w[first[ids]]):
        return
    return p,tri,j[first],w[first],ids


def crosses(v,t):
    labels=np.zeros(len(v),dtype='i4')
    pairs=overlaps(v,t,labels,include_adjacent=True)
    if not len(pairs):
        return False
    # A flat sole may be a fan with perfectly coplanar spokes. Round-off
    # can make an edge touching the common centre appear to pass through it.
    # Require geometric penetration on a separating axis for such neighbours.
    a,b=t[pairs].transpose(1,0,2)
    shared=(a[:,:,None]==b[:,None,:]).any((1,2))
    if not shared.all():
        return True
    return bool(np.any(candidate_axes(v,pairs,t)[1] < -1.e-10))


def verify(panel,p,tri,j,w):
    """Check skin, within-panel folds and contacts between the two layers."""
    if not np.isfinite(w).all() or w.min()<0. or np.max(np.abs(w.sum(1)-1.))>1.e-5:
        return
    for name,mesh,r,m in panel.probes:
        v=skin(p,panel.points,j,w,r,m)
        if name!='rest':
            A=np.einsum('nj,njik->nik',w,r[j])
            if _diagnose(p,v,tri,A)!=(0,0):
                return
        if penetrates(v,tri,mesh) or crosses(v,tri):
            return
    return dict(probes=len(panel.probes),skin_pairs=0,self_pairs=0,severe=0,reversed=0)


def fit_lower(entries,surface,height,fit,J,W):
    if not entries or len(entries)>3:
        return
    names=fit['roles'].tolist()
    required=['pelvis','spine','chest']+[role+side for side in ('.L','.R')
            for role in ('thigh','kneeSupport','shin','foot')]
    if not all(k in names for k in required):
        return
    center=fit['world_cm'][names.index('pelvis')].copy()*.01
    center[2]=surface.vertices[:,2].min()
    kinds=[row['kind'] for row in entries]
    if kinds.count('shoe')>2 or kinds.count('bottom')+kinds.count('skirt')>1:
        return
    pieces=[]
    for row in entries:
        item=_prepare(row['kind'],row['part'],row['j'],row['w'],height,center)
        if item is None:
            return
        if row['kind']=='skirt':
            v=item[0]
            # The two-leg spread below the knee is undefined on short skirts.
            knees=fit['world_cm'][[names.index('shin.L'),names.index('shin.R')]]*.01
            if v[:,2].min()>=np.mean(knees,axis=0)[2]:
                return
            rim=v[v[:,2]>v[:,2].max()-.045*height]
            _,_,anchor,_,gap=surface.project(rim)
            if np.quantile(np.linalg.norm(rim-anchor,axis=1),.95)>.035*height or gap.min()<-.001*height:
                return
        pieces.append(item)
    starts=np.cumsum([0]+[len(x[0]) for x in pieces])
    if starts[-1]>75000:
        return
    p=np.vstack([x[0] for x in pieces])
    tri=np.vstack([x[1]+offset for x,offset in zip(pieces,starts)])
    allj,allw=[np.vstack([x[k] for x in pieces]) for k in (2,3)]
    model=Drape if 'skirt' in kinds else Trousers if 'bottom' in kinds else LegPanel
    panel=model(p,p,p,tri,surface,height,fit,J,W,allj,allw,False)
    # Retain every original panel if the independent layers were already
    # tangled at rest. The solver cannot unpick a supplied pattern.
    if penetrates(p,tri,surface) or crosses(p,tri):
        return
    floor_gap=None
    for k,(v,t,j,w,_) in enumerate(pieces):
        kind=kinds[k]
        panel.tri=t
        if kind=='skirt':
            j,w=_drape(panel,v,j,w)
            floor_gap=_floor_gap(panel,v,j,w)
            if floor_gap<0.:
                return
        elif kind=='shoe':
            j,w=blur(v,j,w,height,.006)
        else:
            adjusted=_press(panel,v,*blur(v,j,w,height,.010))
            if 'shoe' in kinds:
                # Keep the tighter local transfer beneath the boot collar.
                z=(v[:,2]-panel.center[2])/height
                adjusted=_mix((j,w),adjusted,ramp(z,.115,.18,.85))
            j,w=adjusted
        span=slice(starts[k],starts[k+1])
        allj[span],allw[span]=j,w
    proof=verify(panel,p,tri,allj,allw)
    if proof:
        if floor_gap is not None and np.isfinite(floor_gap):
            proof['walk_clearance_mm']=round(float(floor_gap)*1000.,3)
        result=[]
        for k,entry in enumerate(entries):
            rows=starts[k]+pieces[k][-1]
            result.append((entry,allj[rows],allw[rows],proof))
        return result
