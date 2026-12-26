"""Probe a few independent articulation patterns at fit time.

All displacements are evaluated in rest space, as a fraction of the subject's
height. Only the skin coefficients survive the solve. Export uses standard
linear blend skinning, including the editable Blender rig.
"""
import numpy as np
from scipy.spatial.transform import Rotation
from anatomy04 import unit
from bendfield import ramp
from motion import aimed,drive_supports,fk
from pose_strain import solve,pack

def _world(points,parent,local):
    r,m=fk(points,parent,local)
    return r,m-np.einsum('ijk,ik->ij',r,points)

def _stance(names,pts,stride):
    # Fixed ankle targets and forward-facing knees. Solve the two-link
    # triangle independently on each side. These are stress poses only.
    m=np.broadcast_to(np.eye(3),(len(names),3,3)).copy()
    if stride:
        move=np.array([.025*stride,-.119,-.131])
        m[0]=Rotation.from_euler('x',6,degrees=True).as_matrix()
    else:
        move=np.array([0.,.076,-.135])
        m[0]=Rotation.from_euler('x',14,degrees=True).as_matrix()
    for s,sign in [('.L',1),('.R',-1)]:
        u,v,b=[names.index(k+s) for k in ('thigh','shin','foot')]
        hip,knee,foot=pts[[u,v,b]]
        root=pts[0]+move+m[0]@(hip-pts[0])
        goal=foot.copy()
        if stride==sign:goal[1]-=.216
        x,y=np.linalg.norm(knee-hip),np.linalg.norm(foot-knee)
        length=np.clip(np.linalg.norm(goal-root),abs(x-y)+1.e-7,x+y-1.e-7)
        aim=unit(goal-root)
        along=.5*(length+(x*x-y*y)/length)
        prior=np.array([.13*sign,-1.,0.])
        mid=root+aim*along+unit(prior-aim*(aim@prior))*np.sqrt(max(0.,x*x-along*along))
        thigh=aimed(knee-hip,mid-root)
        shin=aimed(foot-knee,goal-mid)
        m[u]=m[0].T@thigh
        m[v]=thigh.T@shin
        m[b]=shin.T
    return drive_supports(m,names)

def _legs(g,names,pts,parent,j,w,clips):
    q=g.q
    z=q[:,2]
    legal=np.array([name.startswith(('foot.','toe.','thigh.','knee','shin.','pelvis','spine')) for name in names])
    from bendfield import profile
    cloth='cloth' in g.notes or any(k.startswith('skirt') for k in g.notes)
    info=profile(q,g.t,cloth) if cloth else None
    long_hem=bool(info and info[3] and info[0]<.119)
    start=.054 if long_hem else .137
    free=(z>start)&(z<.603)&np.all(legal[j],axis=1)&(w[:,1]>0.)
    active=int(free.sum())
    if not 0<active<=160000:return 0
    local=[clips['Knees'][1][2],clips['Stride'][1][2]]
    for suffix in ('.L','.R'):
        m=np.broadcast_to(np.eye(3),(len(names),3,3)).copy()
        m[names.index('shin'+suffix)]=Rotation.from_euler('x',80,degrees=True).as_matrix()
        local.append(drive_supports(m,names))
    local.extend(_stance(names,pts,side) for side in (0,1,-1))
    # Test deep flexion with both straight and turned-out thighs. Reserve
    # ordinary motion samples to prevent a single crouch dominating the fit.
    for bend,turn,roll,knee in [(-77,62,-55,148),(-64,28,-22,120),(-52,0.,0.,84)]:
        m=np.broadcast_to(np.eye(3),(len(names),3,3)).copy()
        for side,sign in (('.L',-1),('.R',1)):
            m[names.index('thigh'+side)]=Rotation.from_rotvec(
                np.deg2rad([bend,turn*sign,roll*sign])).as_matrix()
            m[names.index('shin'+side)]=Rotation.from_rotvec(
                np.deg2rad([knee,0.,-sign*4.])).as_matrix()
        local.append(drive_supports(m,names))
    poses=[_world(pts,parent,m) for m in local]
    # Leave each shoe, any hanging cuff and unrelated rigid patches intact.
    # Only change shares of bones already participating in this panel.
    prior=np.where(z>.37,1.,.65)+15.*ramp(z,start+.044,start)
    trial=np.where(w>0.,j,j[:,0:1])
    dense=active>42000
    panel=info is not None and info[3] and not dense
    options=dict(scale=.115,pin=prior,keep=.012,steps=62 if dense else 84,guard=1 if dense else 3,
                 goal=.418 if long_hem else .395,strength=12. if long_hem else 7.)
    if panel:options.update(steps=133,guard=4,strength=13.,goal=.478)
    value=solve(q,g.t,trial,w,poses,free,**options)
    if panel and 'Walk' in clips and len(clips['Walk'][1])>22:
        # Protect a shared hem against ordinary steps. Do not impose a
        # deep squat on it at the expense of the foot and the underlayer.
        steps=poses[:7]+[_world(pts,parent,clips['Walk'][1][i]) for i in (4,22)]
        value=solve(q,g.t,trial,value,steps,free&(z<.335),**options)
    if panel:
        # A sole joined to the garment must remain attached during ordinary
        # steps. Blend the fit above the boot into the full hip solution.
        boot=solve(q,g.t,trial,w,poses[:7],free&(z<.38),scale=.115,pin=prior,keep=.012,
                   steps=84,guard=3,goal=.418 if long_hem else .395,strength=12. if long_hem else 7.)
        value=boot+ramp(z,.164,.304)[:,None]*(value-boot)
    j[free]=trial[free]
    w[free]=value[free]
    pack(j,w,free)
    if panel:
        from hem_span import refine as seam_weight
        if seam_weight(q,g.t,names,j,w):
            pack(j,w,(z>.052)&(z<.30))
    return active

def _digits(g,names,pts,parent,j,w,clips):
    if 'Grip' not in clips:return 0
    labels=('grasp','index','middle','ring','pinky','thumb','extra')
    digits=[u+'.'+s for u in labels for s in ('R','L') if u+'1.'+s in names]
    digits=[c for c in digits if c.replace('grasp','Finger curl') in clips]
    if not digits:return 0
    branches=np.array([[names.index(c[:-2]+str(k)+c[-2:]) for k in (1,2,3)] for c in digits])
    hand=np.array([names.index('hand'+c[-2:]) for c in digits])
    owner=np.full(len(names),-1,'i4')
    owner[branches.ravel()]=np.repeat(np.arange(len(branches)),3)
    related=np.any((owner[j]>=0)&(w>0.),axis=1)
    if not related.any():return 0
    cells=np.flatnonzero(np.any(related[g.t],axis=1))
    rows=np.unique(g.t[cells])
    if len(rows)>55000:return 0
    # A vertex may either retain the original web mixture, or interpolate
    # the palm and three phalanges of one branch. Keep other rows fixed.
    mass=np.zeros((len(rows),len(digits)))
    for ix,ww in zip(j[rows].T,w[rows].T):
        reach=owner[ix]
        at=np.flatnonzero(reach>=0)
        mass[at,reach[at]]+=ww[at]
    from scipy.sparse import coo_matrix
    adj=np.searchsorted(rows,g.t[cells])
    u,v=adj.ravel(),adj[:,[1,2,0]].ravel()
    near=coo_matrix((np.ones(len(u)),(u,v)),shape=(len(rows),len(rows)))@mass
    best=np.argmax(mass+near*.10,axis=1)
    movable=(mass.sum(1)>1.e-5)|(near.sum(1)>.13)
    before=j[rows];shares=w[rows]
    trial=before.copy();weight=shares.copy()
    for i in range(len(digits)):
        choice=np.array([hand[i],*branches[i]])
        where=movable&(best==i)&(np.sum((before==choice[0])*shares,axis=1)+mass[:,i]>.999999)
        trial[where]=choice
        weight[where]=((before[where,:,None]==choice)*shares[where,:,None]).sum(axis=1)
    movable&=np.all((trial==hand[best,None])|(owner[trial]>=0),axis=1)
    free=np.zeros(len(j),bool)
    free[rows]=movable
    pin=np.full(len(j),.029)
    tips=np.isin(before[:,0],branches[:,2])
    pin[rows]+=tips*(1.8*ramp(shares[:,0],.55,.91)+5.*ramp(shares[:,0],.91,.99))
    j[free]=trial[movable]
    w[free]=weight[movable]
    local=[clips['Grip'][1][2]]*2+[clips['Grip'][1][1]]
    local.extend(clips[c.replace('grasp','Finger curl')][1][2] for c in digits)
    poses=[_world(pts,parent,m) for m in local]
    weights=solve(g.q,g.t,j,w,poses,free,scale=.022,pin=pin,keep=1.,
                  steps=82,guard=3,goal=.449,strength=10.)
    w[free]=weights[free]
    pack(j,w,free)
    return int(free.sum())

def refine(g,names,j,w):
    import rig
    parent=np.array([names.index(g.guides[k]['parent']) if g.guides[k]['parent'] else -1 for k in names])
    pts=np.array([g.normalized(k) for k in names])
    clips=rig.motions(dict(roles=np.array(names),parent=parent,world_cm=np.array(list(g.rows.values()))))
    lower=_legs(g,names,pts,parent,j,w,clips)
    if lower:
        from hem_contact import refine as protect_seam
        protect_seam(g.q,g.t,names,pts,parent,clips,j,w)
    hands=_digits(g,names,pts,parent,j,w,clips)
    if not np.isfinite(w).all() or w.min()<0. or np.max(abs(w.sum(1)-1.))>1.e-5:
        raise ValueError('Non-normalized articulated skin')
    return dict(lower_rows=lower,hand_rows=hands)
