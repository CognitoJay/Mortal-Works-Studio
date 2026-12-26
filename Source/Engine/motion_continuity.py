"""Stabilize recorded motions on rigs with auxiliary bend joints."""
import numpy as np
from scipy.spatial.transform import Rotation

def ease(x):
    z=np.clip(x,0.,1.)
    return z*z*(3.-2.*z)

def track(m):
    return Rotation.from_matrix(m)

def peak(m):
    d=m[1:]@m[:-1].swapaxes(-1,-2)
    return np.rad2deg(track(d).magnitude()).max()

def unwrap(m,names):
    # A half bend at 179 degrees and at 181 degrees must differ by only
    # one degree. Principal-axis conversion alone reverses the rotation.
    fixed=[]
    for s in ('.L','.R'):
        for source,followers in [('forearm',[('elbowSupport',.5)]),('upperarm',[('shoulderSupport',.5)]),
                     ('shin',[('kneeSupport',.5),('kneeQuarterSupport',.25),('kneeThreeQuarterSupport',.75)])]:
            r=m[:,names.index(source+s)]
            q=track(r).as_quat()
            q*=np.where(q[:,3:]<0.,-1.,1.)
            flip=np.sum(q[1:]*q[:-1],axis=1)<0.
            if not flip.any():continue
            q[1:]*=np.cumprod(np.where(flip,-1.,1.))[:,None]
            x=np.linalg.norm(q[:,:3],axis=1)
            angle=2.*np.arctan2(x,q[:,3])
            axis=q[:,:3]/np.maximum(x[:,None],1.e-8)
            for role,share in followers:
                if role+s not in names:continue
                idx=names.index(role+s)
                trial=Rotation.from_rotvec(axis*(angle*share)[:,None]).as_matrix()
                if angle[-1]>np.pi:
                    # A continuous full turn has no periodic half-turn.
                    # Smooth just this control at the branch crossing.
                    from scipy.ndimage import gaussian_filter1d
                    values=track(m[:,idx]).as_rotvec()
                    around=np.zeros(len(values))
                    around[:-1]=flip
                    around[1:]=np.maximum(around[1:],flip)
                    mask=np.clip(gaussian_filter1d(around,1.9)*3.,0.,1.)[:,None]
                    trial=Rotation.from_rotvec(values*(1.-mask)+gaussian_filter1d(
                        values,1.65,axis=0,mode='nearest')*mask).as_matrix()
                if peak(trial)<peak(m[:,idx]):
                    m[:,idx]=trial
                    fixed.append(role+s)
    return fixed

def moderate(m,names):
    """Smooth ambiguous auxiliary rotations and isolated wrist snaps.

    Limb directions and primary joint trajectories are left untouched.
    """
    from scipy.ndimage import gaussian_filter1d
    records=[]
    for s in ('.L','.R'):
        i=names.index('hand'+s)
        if peak(m[:,i])>90.:
            rv=track(m[:,i]).as_rotvec()
            # A singular wrist sample has no child direction in a body-only
            # source. Suppress the spike and ease back into recorded motion.
            scale=1.-ease((np.linalg.norm(rv,axis=1)-1.3)/1.84)
            smooth=gaussian_filter1d(rv*scale[:,None],1.4,axis=0,mode='nearest')
            weight=gaussian_filter1d(ease((np.linalg.norm(rv,axis=1)-.5)/.55),1.1,mode='nearest')
            m[:,i]=Rotation.from_rotvec(rv*(1.-weight[:,None])+smooth*weight[:,None]).as_matrix()
            records.append('hand'+s)
    return records+unwrap(m,names)
