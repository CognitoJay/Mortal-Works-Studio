import numpy as np
from scipy.spatial.transform import Rotation
from motion import drive_supports
def automatic_clips(fit):
    names=fit['roles'].tolist()
    clips={}
    for name,joints,axis,angle in [
        ('Elbows',[n for n in names if n.startswith('forearm.')],[-1,0,0],90),
        ('Knees',[n for n in names if n.startswith('shin.')],[1,0,0],90),
        ('Reach left',['upperarm.L'],[0,-1,0],150),
        ('Reach right',['upperarm.R'],[0,1,0],150)]:
        local=np.broadcast_to(np.eye(3),(5,len(names),3,3)).copy()
        for k,f in enumerate([0,.5,1,.5,0]):
            local[k,[names.index(n) for n in joints]]=Rotation.from_rotvec(np.deg2rad(angle*f)*np.array(axis)).as_matrix()
        clips[name]=([0,.4,.8,1.2,1.6],drive_supports(local,names),np.zeros((5,3)))
    for side in ('L','R'):
        for digit in ('thumb','index','middle','ring','pinky'):
            roles=[n for n in names if n.startswith(digit) and n.endswith(side)]
            if len(roles)!=3: continue
            local=np.broadcast_to(np.eye(3),(3,len(names),3,3)).copy()
            local[1,[names.index(n) for n in roles]]=Rotation.from_rotvec([0,(1 if side=='L' else -1)*.56,0]).as_matrix()
            clips[f'{digit}.{side}']=([0,.5,1.],local,np.zeros((3,3)))
    return clips

