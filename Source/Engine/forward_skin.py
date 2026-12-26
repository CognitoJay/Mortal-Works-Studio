"""Pose-dependent underarm relief for steep bent-arm forward reaches.

A local solve uses the actual skeleton and indexed render triangles. It
does not move the armature, replace weights or touch the exported GLB.
All distances are fractions of standing height. The driver contains only
arithmetic over Blender variables and runs without script auto-execution.
"""
import numpy as np


def norm(v):
    return np.sqrt(np.sum(v*v,axis=-1))


def unit(v):
    return v/np.maximum(norm(v)[...,None],1.e-14)


def dot(a,b):
    return np.einsum('ij,ij->i',a,b)


def angles(head,side,sign,target):
    """Rest-relative transforms at a forward direction and clavicle angle."""
    from mathutils import Vector,Quaternion
    def point(name):return head[name+'.'+side]
    collar=point('clavicle')
    upper=point('upperarm')
    elbow=point('forearm')
    hand=point('hand')
    x,z,sweep,lift,bend=target
    direction=unit(np.array([x*sign,-1.,z]))
    rot=Vector(elbow-upper).rotation_difference(Vector(direction))
    # Apply yaw first then collar elevation.
    r=Quaternion((0.,1.,0.),np.deg2rad(-sign*lift)) @ Quaternion((0.,0.,1.),np.deg2rad(-sign*sweep))
    half=r.slerp(rot,.5)
    hinge=unit(np.cross(np.array(rot.to_matrix())@(hand-elbow),[0.,0.,1.]))
    base=Quaternion(hinge,np.deg2rad(bend)) @ rot
    results={}
    def transform(role,q,b,parent):
        m=np.array(q.to_matrix())
        a,t=results[parent] if parent else (np.eye(3),np.zeros(3))
        results[role]=(m,(a-m)@b+t)
    transform('clavicle',r,collar,None)
    transform('shoulderSupport',half,point('shoulderSupport'),'clavicle')
    transform('upperarm',rot,upper,'clavicle')
    transform('elbowSupport',rot.slerp(base,.5),point('elbowSupport'),'upperarm')
    transform('forearm',base,elbow,'upperarm')
    horizontal=unit(head['clavicle.L']-head['clavicle.R'])
    vertical=unit(head['neck']-head['pelvis'])
    f=np.cross(horizontal,vertical)@direction
    h=horizontal@direction*sign
    strength=max(0.,min(1.,(vertical@direction-.355)/.24,(.36-abs(h+.091))/.17,(f-.35)/.19))
    return results,strength


def register_driver(key,rig,side):
    # Arm direction dotted with up and outward from squared distances.
    # The determinant supplies the signed forward component so a backwards
    # reach cannot activate this key even after a root or torso turn.
    d=key.driver_add('value').driver
    d.type='SCRIPTED'
    E,S,N,P='forearm.'+side,'upperarm.'+side,'neck','pelvis'
    L,R='clavicle.L','clavicle.R'
    a,b=(L,R) if side=='L' else (R,L)
    pairs=[(E,P),(E,N),(S,P),(S,N),(E,b),(E,a),(S,b),(S,a),(E,S),(a,b),(N,P)]
    for label,pair in zip('abcdefghuxz',pairs):
        v=d.variables.new()
        v.name=label
        v.type='LOC_DIFF'
        for target,bone in zip(v.targets,pair):
            target.id=rig
            target.bone_target=bone
            target.transform_space='WORLD_SPACE'
    for labels,pair in [('ijsvCD',(E,S)),('ABklop',(L,R)),('wyqrmn',(N,P))]:
        for axis,x,y in zip('XYZ',labels[::2],labels[1::2]):
            for label,bone in zip((x,y),pair):
                v=d.variables.new()
                v.name=label
                v.type='TRANSFORMS'
                target=v.targets[0]
                target.id=rig
                target.bone_target=bone
                target.transform_space='WORLD_SPACE'
                target.transform_type='LOC_'+axis
    for short,name in [('t','Shoulder crease relief'),('F','High forward reach relief')]:
        v=d.variables.new()
        v.name=short
        v.type='SINGLE_PROP'
        v.targets[0].id=rig
        v.targets[0].data_path='["'+name+'"]'
    d.expression=('F*t*max(0,min(1,((a*a-b*b-c*c+d*d)/max(1e-12,2*u*z)-.355)/.24,'
                  '(.36-abs((e*e-f*f-g*g+h*h)/max(1e-12,2*u*x)+.091))/.17,'
                  '(((i-j)*((k-l)*(m-n)-(o-p)*(q-r))+(s-v)*((o-p)*(w-y)-(A-B)*(m-n))'
                  '+(C-D)*((A-B)*(q-r)-(k-l)*(w-y)))/max(1e-12,u*x*z)-.35)/.19))')
    if not d.is_simple_expression or len(d.expression)>=255:raise ValueError('Arm driver could not be parsed')
    return d


def skinning(obj,head,ids,side,sign):
    # Use only existing deform influences, retaining every render vertex.
    bones=['clavicle','shoulderSupport','upperarm','elbowSupport','forearm']
    labels=[b+'.'+side for b in bones]
    decode={g.index:labels.index(g.name) for g in obj.vertex_groups if g.name in labels}
    weights=np.zeros((len(ids),len(bones)))
    for i,vid in enumerate(ids):
        for slot in obj.data.vertices[int(vid)].groups:
            if slot.group in decode:
                weights[i,decode[slot.group]]=slot.weight
    def matrices(target):
        results,strength=angles(head,side,sign,target)
        r=np.stack([results[b][0] for b in bones])
        t=np.stack([results[b][1] for b in bones])
        return (np.einsum('nk,kij->nij',weights,r-np.eye(3))+np.eye(3),
                np.einsum('nk,kj->nj',weights,t),strength)
    return matrices


def normal_data(v,t):
    a,b,c=v[t].transpose(1,0,2)
    u,w=b-a,c-a
    normal=np.cross(u,w)
    edge=norm(u)
    height=norm(normal)/edge
    along=dot(w,u)/edge**2
    first=np.column_stack((-1./edge,1./edge,np.zeros(len(t))))
    second=np.column_stack(((along-1.)/height,-along/height,1./height))
    return first,second,unit(normal)


def tangents(v,t,f,g):
    p=v[t]
    return np.einsum('ij,ijk->ik',f,p),np.einsum('ij,ijk->ik',g,p)


def principal(u,v):
    n=np.cross(u,v)
    area=np.sqrt(dot(n,n)+1.e-12)
    tr=dot(u,u)+dot(v,v)
    width=np.sqrt(np.maximum(tr*tr-4.*area*area,1.e-16))
    hi=np.sqrt(np.maximum(.5*(tr+width),1.e-12))
    return n,area,width,hi,area/hi


def operator(v,t,pose,reference):
    f,g,normal=reference
    matrix,travel,key=pose
    guide=unit(np.einsum('nij,nj->ni',matrix[t].mean(1),normal))
    p=np.einsum('nij,nj->ni',matrix,v)+travel
    u,w=tangents(p,t,f,g)
    n,a,_,hi,lo=principal(u,w)
    rating=(dot(n,guide)/a,lo,a)
    return (u,w,matrix*key,guide,np.clip(a+.155,.41,.536),np.maximum(a-.13,1.95)),rating


def descend(objective,count,steps=145):
    """Limited-memory BFGS with a monotone backtracking line search."""
    x=np.zeros((count,3))
    value,grad=objective(x)
    history=[]
    def inner(a,b):return float(np.sum(a*b))
    for k in range(steps):
        direction=-grad.copy()
        alpha=[]
        for s,y,rho in reversed(history):
            ratio=inner(s,direction)*rho
            alpha.append(ratio)
            direction-=ratio*y
        if history:
            s,y,rho=history[-1]
            direction/=max(1.e-14,rho*inner(y,y))
        for (s,y,rho),a in zip(history,reversed(alpha)):
            direction+=(a-rho*inner(y,direction))*s
        rate=inner(grad,direction)
        if rate>=-1.e-12:break
        step=1.
        for attempt in range(18):
            current,slope=objective(x+step*direction)
            if current<=value+1.e-4*step*rate:break
            step*=.5
        else:break
        delta=step*direction
        d=slope-grad
        denominator=inner(delta,d)
        if denominator>1.e-14:
            history.append((delta,d,1./denominator))
            if len(history)>8:history.pop(0)
        value,grad=current,slope
        x+=delta
    return x


def fit(v,t,group,free,poses):
    f,g,normal=reference=normal_data(v,t)
    terms=[operator(v,t,p,reference)[0] for p in poses]
    ix=t.ravel()
    diagonal=np.bincount(ix,(f*f+g*g).ravel(),minlength=len(v))
    count=int(group.max())+1
    largest=np.zeros(count)
    np.maximum.at(largest,group,diagonal)
    scale=(free/np.sqrt(50000.+largest))[:,None]

    # Penalize short-wavelength changes of the correction, particularly
    # where a folded region admits several equally valid surface slopes.
    a,b=group[t[:,[0,1,2]]].ravel(),group[t[:,[1,2,0]]].ravel()
    i,j=np.r_[a,b],np.r_[b,a]
    length=norm(v[t]-v[t[:,[1,2,0]]]).ravel()
    weight=1./np.clip(np.tile(length,2),.00035,.004)
    alpha=weight/np.maximum(np.bincount(i,weight,minlength=count)[i],1.e-12)
    def neighbor(x):
        return np.column_stack([np.bincount(i,alpha*c[j],minlength=count) for c in x.T])
    def reverse_neighbor(x):
        return np.column_stack([np.bincount(j,alpha*c[i],minlength=count) for c in x.T])

    # Resolve the high-frequency component of the central reach while
    # retaining its broader contour. Average only virtual seam copies.
    r0,t0,k0=poses[0]
    divisor=np.maximum(1.,np.bincount(group,minlength=count))[:,None]
    def average(y):
        return np.column_stack([np.bincount(group,d,minlength=count) for d in y.T])/divisor
    base=average(np.einsum('nij,nj->ni',r0,v)+t0)
    influence=average((r0*k0).reshape(-1,9)).reshape(-1,3,3)
    def objective(x):
        shift=(x*scale)[group]
        grad=np.zeros_like(shift)
        cost=0.
        for u0,w0,jac,guide,lower,upper in terms:
            delta=np.einsum('nij,nj->ni',jac,shift)
            du,dw=tangents(delta,t,f,g)
            u,w=u0+du,w0+dw
            n,a,spread,hi,lo=principal(u,w)
            shrink=np.minimum(lo-.299,0.)
            stretch=np.maximum(hi-3.1,0.)
            projected=dot(n,guide)
            reverse=np.minimum(projected-.26*a-.025,0.)
            low,high=np.minimum(a-lower,0.),np.maximum(a-upper,0.)
            width=projected/hi
            signed=np.minimum(0.,width-.154)
            cost+=np.sum(3.06*low**2+1.2*high**2+.043*(dot(du,du)+dot(dw,dw))+
                         45.*shrink**2+.15*stretch**2+5.*reverse**2+58.*signed**2)
            d_hi=.30*stretch-90.*shrink*lo/hi-116.*signed*width/hi
            d_trace=d_hi*hi/(2.*spread)
            d_area=(6.12*low+2.4*high+90.*shrink/hi-d_hi*a/(hi*spread)-2.6*reverse)
            d_normal=n*(d_area/a)[:,None]+guide*(10.*reverse+116.*signed/hi)[:,None]
            gu=2.*d_trace[:,None]*u+np.cross(w,d_normal)+.086*du
            gw=2.*d_trace[:,None]*w+np.cross(d_normal,u)+.086*dw
            result=np.empty_like(grad)
            for dim in range(3):
                adj=f*gu[:,dim,None]+g*gw[:,dim,None]
                result[:,dim]=np.bincount(ix,adj.ravel(),minlength=len(v))
            grad+=np.einsum('ni,nij->nj',result,jac)
        lap=x*scale-neighbor(x*scale)
        posed=base+np.einsum('nij,nj->ni',influence,x*scale)
        rough=posed-neighbor(posed)
        cost+=2.5e6*np.sum(lap*lap)+.28e6*np.sum(rough*rough)
        value=cost+.000018*np.sum(x*x)
        force=np.column_stack([np.bincount(group,k,minlength=count) for k in grad.T])
        force+=5.e6*(lap-reverse_neighbor(lap))
        force+=.56e6*np.einsum('ni,nij->nj',rough-reverse_neighbor(rough),influence)
        return value,force*scale+.000036*x

    solution=descend(objective,count)
    return (solution*scale)[group]

def joined(v):
    from mathutils.kdtree import KDTree
    tree=KDTree(len(v))
    for k,p in enumerate(v):tree.insert(p,k)
    tree.balance()
    index=np.arange(len(v))
    def root(i):
        while index[i]!=i:
            index[i]=index[index[i]]
            i=index[i]
        return i
    for i,p in enumerate(v):
        for _,j,_ in tree.find_range(p,.00008):
            if j<i:
                a,b=root(i),root(j)
                if a!=b:index[max(a,b)]=min(a,b)
    return np.unique([root(i) for i in range(len(v))],return_inverse=True)[1].ravel()


def score(v,t,delta,poses):
    f,g,normal=reference=normal_data(v,t)
    readings=[]
    for matrix,travel,key in poses:
        guide=unit(np.einsum('nij,nj->ni',matrix[t].mean(1),normal))
        raw=np.einsum('nij,nj->ni',matrix,v+delta*key)+travel
        n,a,_,hi,lo=principal(*tangents(raw,t,f,g))
        readings.append([int(m.sum()) for m in (dot(n,guide)<0.,lo<.20,a<.5,a>2.)])
    return np.array(readings)


def patch(obj,head,v,t,side,sign):
    pivot=head['upperarm.'+side]
    x,y,z=(v-pivot).T
    x=x*sign
    mask=(x>-.091)&(x<.07)&(z>-.19)&(z<.075)&(abs(y)<.1)
    select=t[mask[t].any(1)]
    if not 5000<len(select)<145000:return
    ids,back=np.unique(select.ravel(),return_inverse=True)
    points=v[ids]
    tri=back.reshape(-1,3)
    group=joined(points)
    if np.bincount(group).max()>24:return
    alpha=skinning(obj,head,ids,side,sign)
    # Include intermediate adduction and two different collar elevations.
    targets=[(-.32,1.04,17.,19.,61.),(-.22,1.32,19.,24.,59.),
             (-.24,.70,17.,14.,60.),(-.03,1.,17.,22.,59.),
             (.17,1.60,16.,29.,65.),(-.43,.94,20.,18.,57.),
             (.02,.64,13.,24.,47.),(.23,1.76,16.,30.,69.)]
    bank=[alpha(q) for q in targets]
    a,b,c=points[tri].transpose(1,0,2)
    tri=tri[norm(np.cross(b-a,c-a))>1.e-10]
    reference=normal_data(points,tri)
    affected=np.zeros(len(tri),bool)
    for p in bank:
        _,(alignment,width,area)=operator(points,tri,p,reference)
        affected|=(alignment<.235)|(width<.302)
    if not 180<=affected.sum()<=11000:return
    active=np.zeros(group.max()+1,bool)
    active[group[tri[affected]]]=True
    for _ in range(7):
        active[group[tri[active[group[tri]].any(1)]]]=True
    # Exclude a moving boundary cut through the outer ring.
    active[group[~mask[ids]]]=False
    faces=tri[active[group[tri]].any(1)]
    if not len(faces) or len(faces)>45000:return
    rows,ix=np.unique(faces.ravel(),return_inverse=True)
    local=ix.reshape(-1,3)
    base=points[rows]
    groups,inverse=np.unique(group[rows],return_inverse=True)
    training=[(r[rows],d[rows],scale) for r,d,scale in bank]
    def check(target):
        r,d,scale=alpha(target)
        return r[rows],d[rows],scale
    checks=[check(q) for q in [(-.22,.94,16.,21.,60.),(-.16,1.18,18.,22.,53.),
                               (-.36,.88,18.,19.,60.),(.04,.82,14.,21.,52.)]]
    before=score(base,local,np.zeros_like(base),checks)
    if before[:,:2].sum()<70:return
    delta=fit(base,local,inverse,active[groups],training)
    if not np.isfinite(delta).all() or norm(delta).max()>.016:return
    posed_peak=max(norm(np.einsum('nij,nj->ni',r,delta)*key).max() for r,d,key in training+checks)
    if posed_peak>.009:return
    after=score(base,local,delta,checks)
    # Check untrained directions on the original triangles. Reject a
    # local gain purchased by folding a different test pose.
    if (np.any(after[:,:2]>before[:,:2]) or after[:,:2].sum()>.22*before[:,:2].sum()
            or np.any(after[:,2:]>before[:,2:]) or after[:,2].sum()>.85*before[:,2].sum()):
        return
    return ids[rows],delta,dict(triangles=int(len(local)),peak=float(norm(delta).max()),
                               before=before.tolist(),after=after.tolist(),
                               posed_peak=float(posed_peak))


def attach(rig,meshes):
    if len(meshes)!=1 or 'Shoulder crease relief' not in rig:return {}
    obj=meshes[0]
    mesh=obj.data
    if not mesh.shape_keys or not 145000<=len(mesh.vertices)<=760000:return {}
    if 'High forward reach relief' in rig:return {}
    if any('Forward lift.'+s in mesh.shape_keys.key_blocks for s in 'LR'):return {}
    if not all('Arm lift.'+side in mesh.shape_keys.key_blocks for side in 'LR'):return {}
    if not all(np.allclose(o.matrix_world,np.eye(4),atol=1.e-6) for o in (obj,rig)):return {}
    co=np.empty((len(mesh.vertices),3),'f4')
    mesh.vertices.foreach_get('co',co.ravel())
    height=float(np.ptp(co[:,2]))
    if not .1<height<12.:return {}
    head={b.name:np.array(b.head_local)/height for b in rig.data.bones}
    roles=('upperarm','forearm','hand','clavicle','shoulderSupport','elbowSupport')
    if any(name+'.'+s not in head for s in 'LR' for name in roles):return {}
    if not {'pelvis','neck'}<=head.keys():return {}
    if min(norm(head['forearm.'+s]-head['upperarm.'+s]) for s in 'LR')<.095:return {}
    if min(norm(head['hand.'+s]-head['forearm.'+s]) for s in 'LR')<.06:return {}
    span=head['clavicle.L']-head['clavicle.R']
    spine=head['neck']-head['pelvis']
    if norm(span)<.015 or norm(spine)<.1 or norm(np.cross(unit(span),unit(spine)))<.80:return {}
    mesh.calc_loop_triangles()
    triangles=np.empty((len(mesh.loop_triangles),3),'i4')
    mesh.loop_triangles.foreach_get('vertices',triangles.ravel())
    corrections,stats={},{}
    for side,sign in [('L',1.),('R',-1.)]:
        result=patch(obj,head,co.astype(float)/height,triangles,side,sign)
        if result is None:return {}
        ids,delta,report=result
        stats[side]=report
        corrections[side]=(ids,delta)
    rig['High forward reach relief']=1.
    rig.id_properties_ui('High forward reach relief').update(min=0.,max=1.,soft_min=0.,soft_max=1.,
        description='Ease the underarm during steep forward reaches. Set to zero to disable this correction.')
    for side,(ids,delta) in corrections.items():
        key=obj.shape_key_add(name='Forward lift.'+side,from_mix=False)
        out=co.copy()
        out[ids]+=height*delta
        key.data.foreach_set('co',out.ravel())
        register_driver(key,rig,side)
    mesh.update()
    rig.update_tag()
    return stats
