"""Distribute torso and collar movement while preserving measured limb directions."""
import numpy as np
from scipy.spatial.transform import Rotation
from motion import drive_supports
def matrices(vec):
    return Rotation.from_rotvec(vec).as_matrix()
def vectors(m):
    return Rotation.from_matrix(m).as_rotvec()
def normalized(p):
    return p/np.maximum(np.linalg.norm(p,axis=-1,keepdims=True),1.e-7)
def split(a,b):
    return a.swapaxes(-1,-2)@b
def balance(m,names,p, *, rise=.28, lead=.08, capture=.74, roll=.29, base=20.,fall=.08,limit=39.,neck=.94,source=True):
    col=names.index('spine')
    chest=names.index('chest')
    trunk=m[:,col]@m[:,chest]
    n,j=[names.index(k) for k in ('neck','head')]
    head=trunk@m[:,n]@m[:,j]
    capture=capture if source else .14
    # Some raw intermediate spine joints turn backwards during a roll.
    # Transfer part of their rotation only when well conditioned and keep
    # the chest and head in their original world orientations.
    saved=vectors(m[:,col])
    trust=np.clip((np.radians(55.)-np.linalg.norm(saved,axis=1))/np.radians(27.),0.,1.)
    mix=(.25*trust*trust*(3.-2.*trust))[:,None]
    m[:,n]=matrices((1.-neck)*vectors(m[:,n])+.53*neck*vectors(split(trunk,head)))
    m[:,j]=split(trunk@m[:,n],head)
    m[:,col]=matrices(vectors(trunk)*.51+mix*saved)
    m[:,chest]=split(m[:,col],trunk)
    for side,s in [('.L',1.),('.R',-1.)]:
        c,u,e=[names.index(k+side) for k in ['clavicle','upperarm','forearm']]
        shoulder=m[:,c]@m[:,u]
        fore=shoulder@m[:,e]
        v=normalized(p[e]-p[u])
        arm=shoulder@v
        # Elevation relative to the trunk, measured from the relaxed down direction.
        ang=np.rad2deg(np.arccos(np.clip(-arm[:,2],-1.,1.)))
        home=np.rad2deg(np.arccos(np.clip(-v[2],-1.,1.)))
        top=np.clip((ang-base)*rise,0.,limit)
        top-=np.minimum(np.maximum(home-ang,0.)*fall,7.)
        front=np.rad2deg(np.arcsin(np.clip(arm[:,1],-1.,1.)))*lead
        desired=np.stack((np.zeros_like(top),-s*top,s*front),axis=1)
        measured=np.rad2deg(vectors(m[:,c]))
        prior=np.column_stack((np.zeros(len(m)),np.clip(measured[:,1],-limit,limit),np.clip(measured[:,2],-16.,16.)))
        new=matrices(np.deg2rad((1.-capture)*desired+capture*prior))
        m[:,c]=new
        change=split(new,shoulder)
        # Decompose humeral swing and internal rotation. A pure roll does
        # not alter the position of the elbow or the measured limb vector.
        q=Rotation.from_matrix(change).as_quat()
        spin=2.*np.arctan2(q[:,:3]@v,q[:,3])
        spin=(spin+np.pi)%(2.*np.pi)-np.pi
        from scipy.ndimage import gaussian_filter1d,maximum_filter1d
        # Use a periodic envelope, vanishing smoothly at the twist branch.
        # Ease only the redistributed roll. The source direction stays exact.
        share=np.sin(spin)*(1.+.48*(1.-np.cos(spin)))*(1.-roll)
        share=gaussian_filter1d(share,1.12,mode='nearest')
        # During rapid rolls retain the original shoulder spin. Dampen the
        # contribution ahead of and after a high angular velocity sample.
        speed=np.abs(np.diff(share,prepend=share[0]))
        factor=np.clip(1.-maximum_filter1d(speed,11)/.34,0.,1.)
        share*=gaussian_filter1d(factor,1.45,mode='nearest')
        correction=matrices(-v*share[:,None])
        m[:,u]=change@correction
        m[:,e]=split(shoulder@correction,fore)
    return drive_supports(m,names)
