"""Rig coordinates and skinned motion helpers."""
import numpy as np
from scipy.spatial.transform import Rotation
BASIS=np.array([[1.,0,0],[0,0,1],[0,-1,0]])
def fk(points,parents,local,travel=None):
    rotation=local.copy()
    moved=points.copy()
    for j,p in enumerate(parents):
        if p<0:
            if travel is not None: moved[j]+=travel
        else:
            rotation[j]=rotation[p]@local[j]
            moved[j]=points[j]+(moved[p]-points[p])+(rotation[p]-np.eye(3))@(points[j]-points[p])
    return rotation,moved

def skin(v,points,indices,weights,rotation,moved):
    # Displacement form makes identity and Reset exactly neutral.
    if np.array_equal(rotation,np.broadcast_to(np.eye(3),rotation.shape)) and np.array_equal(moved,points): return v.copy()
    delta=moved-points
    out=v.copy()
    for j,w in zip(indices.T,weights.T):
        dp=np.einsum('nij,nj->ni',(rotation-np.eye(3))[j],v-points[j])+delta[j]
        out+=w[:,None]*dp
    return out

def aimed(a,b):
    a=a/np.linalg.norm(a); b=b/np.linalg.norm(b)
    axis=np.cross(a,b); norm=np.linalg.norm(axis)
    if norm<1e-10: return np.eye(3)
    return Rotation.from_rotvec(axis/norm*np.arctan2(norm,a@b)).as_matrix()

def drive_supports(local,roles):
    """Bake rest-relative half rotations into derived glTF bend support joints."""
    names=list(roles)
    for side in ('L','R'):
        for helper,child,fraction in [('elbowSupport','forearm',.5),('kneeSupport','shin',.5),('shoulderSupport','upperarm',.5),
                                      ('kneeQuarterSupport','shin',.25),('kneeThreeQuarterSupport','shin',.75)]:
            name=helper+'.'+side
            if name not in names:continue
            bend=local[...,names.index(child+'.'+side),:,:]
            driven=Rotation.from_rotvec(Rotation.from_matrix(bend.reshape(-1,3,3)).as_rotvec()*fraction).as_matrix()
            local[...,names.index(name),:,:]=driven.reshape(bend.shape)
    return local

