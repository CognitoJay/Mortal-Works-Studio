"""Trace the ledge under a projecting muzzle from the front.

Side-view creases can follow the base of the nose or the whisker pads. A
second, orthogonal measurement finds a shelf in the underlying jaw. Retain
the vertical bend across the upper lip and ease it back toward the hinge.
"""
import numpy as np
from scipy.ndimage import gaussian_filter1d
from surface import ramp

def frontal(s,f):
    if f['evidence'].get('muzzle_profile')!='muzzle' or f.get('user_adjustment') or 'lower_arc' in f:return
    mx,my,half=f['mouth']
    nz=f['nose'][2]
    rail=np.array(f['profile_path'])
    if nz<14. or half<5.:return
    down=np.arange(-2.,min(22.,5.7+half*.82),.125)
    nodes=np.linspace(0,.68,26)
    # Combine symmetric strips instead of following a single spurious edge.
    x=mx+(nodes[:,None]*half+np.linspace(-.53,.53,7)[None,:])[:,:,None]*np.array([-1.,1.])
    depth=s.sample(x.reshape(len(x),-1,1),my-down)
    depth=gaussian_filter1d(np.median(depth,axis=1),1.46,axis=1)
    ids=np.arange(9,len(down)-13)
    front=depth[:,ids-4]
    back=depth[:,ids+4]
    slope=front-back
    surface=depth[:,ids+12]
    shoulder=back-surface
    supported=(surface>nz*.355)&(back>nz*.39)&(slope<.32*nz)&(slope>1.7)&(shoulder<3.45)
    # Reject the chin silhouette, a background ear or the jump to the chest.
    score=np.where(supported,np.minimum(slope,5.4)-.61*np.maximum(.0,shoulder)-.035*abs(down[ids]),-4.)
    central=np.arange(6)
    trial=np.median(score[central],axis=0)
    peak=int(np.argmax(trial))
    drop=float(down[ids[peak]])
    if trial[peak]<1.45 or drop<1.9:return
    # Trace the return into the left and right whisker pads. Prevent a
    # neighbouring column from jumping to a whisker or another skin fold.
    profile=[];ridge=[];last=drop
    for i,d in enumerate(nodes):
        gain=score[i]-.77*(down[ids]-last)**2-.055*(down[ids]-drop)**2
        k=int(gain.argmax())
        if gain[k]<.70:break
        last=float(down[ids[k]])
        profile.append(last)
        ridge.append(float(back[i,k]))
    if len(profile)<7:return
    rows=np.asarray(profile)
    center=float(np.median(rows[:3]))
    # The contact point lies just behind the steepest part of the upper
    # roll. On a short muzzle the commissures can be behind the eye plane.
    central_drop=center+.46
    station=float(np.median(ridge[:5]))
    start=min(rail[0,0],station-max(10.,half*.81))
    end=max(station-1.,start+6.)
    z=np.linspace(start,nz,len(rail))
    t=ramp(z,start,end)
    blend=.39 if half>12.8 else .05
    background=np.interp(z,rail[:,0],rail[:,1])-blend*central_drop
    y=(1.-t)*background+t*(my-central_drop)
    table=np.array([0.,.08,.16,.24,.32,.40,.48,.58,.71,.88,1.06])
    if half>12.8:
        weight=np.clip(np.interp(table,nodes[:len(rows)],rows)-center,0.,3.25)
        weight*=ramp(table,.89,.43)
    else:weight=np.zeros_like(table)
    weight=gaussian_filter1d(weight,.81)
    weight=np.maximum(.0,weight-weight[0])
    f['profile_path']=np.column_stack((z,y)).tolist()
    f['lower_arc']=dict(points=np.column_stack((table,weight)).tolist(),start=float(start),end=float(end),
                        offset=float(central_drop),support=int(len(rows)),depth=station,peak=float(trial[peak]))
    f['mouth'][1]-=central_drop
    f['chin'][1]-=central_drop
    curve=np.asarray(f['curve'])
    curve[:,1]-=central_drop+np.interp(abs(curve[:,0]-mx)/half,table,weight)
    f['curve']=curve.tolist()

def level(f,rail,x,z):
    y=np.interp(z,rail[:,0],rail[:,1])
    arc=f.get('lower_arc')
    if arc is not None:
        mx,_,half=f['mouth']
        table=np.asarray(arc['points'])
        u=abs(x-mx)/half
        y-=ramp(z,arc['start'],arc['end'])*np.interp(u,table[:,0],table[:,1])
    return y
