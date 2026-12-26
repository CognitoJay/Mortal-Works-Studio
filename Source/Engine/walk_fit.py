"""Two compatible 30 Hz walking studies solved against a fitted leg chain."""
import numpy as np
from scipy.spatial.transform import Rotation
from motion import aimed, drive_supports

FRAMES=36
STANCE=20/FRAMES

def _rotation(x=0.,y=0.,z=0.):
    return Rotation.from_euler('xyz',[x,y,z],degrees=True).as_matrix()

def _leg(hip,knee,ankle,goal,side):
    # Work in the original Z-up rest frame. The maintained pole keeps the knee
    # facing forward even when the source is almost straight or slightly bowed.
    a,b=knee-hip,ankle-knee
    upper,lower=np.linalg.norm(a),np.linalg.norm(b)
    axis=goal-hip
    length=np.linalg.norm(axis)
    if not abs(upper-lower)<length<upper+lower:return None
    axis/=length
    pole=np.array([.09*side,-1.,0.])
    pole-=axis*(axis@pole)
    pole/=np.linalg.norm(pole)
    along=(upper**2+length**2-lower**2)/(2.*length)
    bend=hip+axis*along+pole*np.sqrt(max(0.,upper**2-along**2))
    return aimed(a,bend-hip),aimed(b,goal-bend)

def add_walks(clips,fit):
    roles=fit['roles'].tolist()
    # Creator rigs keep their original rest matrices and custom root hierarchy.
    if roles[0]!='pelvis' or 'parent' not in fit:return
    points=fit['world_cm']
    sides=[(1,'.L'),(-1,'.R')]
    chains=[]
    for sign,s in sides:
        ids=[roles.index(k+s) for k in ('thigh','shin','foot')]
        if list(fit['parent'][ids])!=[0,*ids[:2]]:return
        leg=points[ids]
        lengths=np.linalg.norm(np.diff(leg,axis=0),axis=1)
        if min(lengths)<.55*max(lengths) or (leg[0,2]-leg[-1,2])<.85*lengths.sum():return
        chains.append((sign,s,ids,leg,lengths.sum()))
    scale=min(chain[-1] for chain in chains)
    stride=scale*1.13
    times=np.arange(FRAMES+1)/30.
    travel=np.zeros((len(times),3))
    local=np.broadcast_to(np.eye(3),(len(times),len(roles),3,3)).copy()
    for frame in range(FRAMES):
        t=frame/FRAMES
        phase=2*np.pi*t
        sway=.032*scale*np.sin(phase-.32)
        bob=-scale*(.052+.024*np.cos(2*phase-.45))
        travel[frame]=[sway,0.,bob]
        row=local[frame]
        turn=4.5*np.cos(phase)
        row[roles.index('spine')]=_rotation(3.,-2.*sway/(scale*.032),turn)
        row[roles.index('chest')]=_rotation(0.,0.,turn*.45)
        row[roles.index('neck')]=_rotation(-2.,0.,-turn)
        for sign,s,ids,leg,length in chains:
            u=(t+(0. if sign==1 else .5))%1.
            swing=np.clip((u-STANCE)/(1.-STANCE),0.,1.)
            advance=swing**3*(10.-15.*swing+6.*swing**2)
            lift=np.sin(np.pi*swing)**2
            # During stance the global ankle position is constant. Travel is
            # factored out so the same rotational channels also work in place.
            goal=leg[-1].copy()
            goal[0]=leg[0,0]+.45*(goal[0]-leg[0,0])
            goal[1]=leg[0,1]+stride*(u-STANCE*.5-advance)
            goal[2]+=scale*.125*lift
            goal-=travel[frame]
            solved=_leg(*leg,goal,sign)
            if solved is None:return
            thigh,shin=solved
            row[ids[0]]=thigh
            row[ids[1]]=thigh.T@shin
            pitch=lift*(11.+16.*np.cos(np.pi*swing))
            row[ids[2]]=shin.T@_rotation(pitch)
            arm=14.*np.cos(2.*np.pi*u-.22)
            shoulder=roles.index('upperarm'+s)
            elbow=roles.index('forearm'+s)
            delta=points[elbow]-points[shoulder]
            abduct=np.rad2deg(np.arctan2(abs(delta[0]),-delta[2]))
            if abduct>51.:
                # Drop a high T stance to a relaxed carrying angle before
                # applying the same forward swing in the walking frame.
                drop=_rotation(y=sign*(abduct-18.))
                row[shoulder]=_rotation(arm+1.)@drop
                row[elbow]=drop.T@_rotation(-14.+arm*.42)@drop
            else:
                row[shoulder]=_rotation(arm+1.,sign*5.,0.)
                row[elbow]=_rotation(-14.+arm*.42)
    local[-1]=local[0]
    travel[-1]=travel[0]
    drive_supports(local,roles)
    clips['Walk in place']=(times,local,travel)
    forward=travel.copy()
    forward[:,1]-=stride*np.arange(FRAMES+1)/FRAMES
    clips['Walk']=(times,local,forward)
