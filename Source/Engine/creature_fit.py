"""Dispatch non-human profiles and emit diagnostic motion in fitted local axes."""
import re
import numpy as np
from scipy.spatial.transform import Rotation
from face_sdk import write_json
from animal_fit import frame

PROFILES=('auto','human','animal','monster','robot')

def choose(parts,actor,requested):
    if requested not in PROFILES:raise ValueError('Choose auto, human, robot, animal or monster.')
    if requested!='auto':return requested,'explicit'
    # Four contact patches take precedence over keywords such as monster or robot.
    v=np.vstack([p['position'] for p in parts])
    height=np.ptp(v[:,2])
    if height<1.e-8:raise ValueError('A standing character is required.')
    if frame(v) is not None:return 'animal','four separate paws and elevated head'
    names=[actor]+[str(p.get(field) or '') for p in parts for field in ('name','material')]
    tokens=set(re.findall('[a-z]+',re.sub(r'([a-z])([A-Z])',r'\1 \2',' '.join(names)).lower()))
    if tokens.intersection({'mech','robot','robotic','android','automaton','mecha','droid'}):
        return 'robot','mechanical part or asset name'
    if tokens.intersection({'ogre','goblin','monster','troll','orc','minotaur','werewolf','gargoyle'}):
        return 'monster','bipedal creature name'
    # Generic generator exports often have just Mesh_0. Require multiple cues.
    z=(v[:,2]-v[:,2].min())/height
    torso=v[(z>.22)&(z<.8),:2]
    if len(torso)<8:return 'human','insufficient biped silhouette'
    # Refer widths to the widest horizontal body axis, even for an exporter
    # that presents the character side-on or rotated in its parent node.
    _,basis=np.linalg.eigh(np.cov(torso.T))
    y,x=(v[:,:2]@basis/height).T
    def width(t):
        section=x[abs(z-t)<.018]
        return np.ptp(section) if len(section)>5 else 0.
    crown=width(.94)
    if np.ptp(y)>.245 and width(.03)>.32 and width(.89)>.168 and width(.5)>.62:
        if crown>.224 and width(.98)>.19:return 'monster','oversize cranial crest and broad upper limbs'
        if .16<crown<.224 and width(.98)>.14 and width(.33)<width(.50)*.65:
            return 'robot','box head, broad feet and separated limb shells'
    return 'human','human default'

def solve(parts,out,profile,reason):
    if profile=='animal':
        from animal_fit import solve as fit_body
    else:
        from creature_biped import solve as fit_body
    fit,bindings=fit_body(parts,profile)
    fit['profile']=np.array(profile)
    np.savez(out/'skin.npz',**fit)
    np.savez(out/'bindings.npz',**bindings)
    rigdata={k:np.asarray(fit[k]).tolist() for k in ('roles','parent','axes','face_bounds','world_cm')}
    write_json(out/'landmarks.json',dict(profile=profile,units='centimeters',joints=dict(zip(rigdata['roles'],rigdata['world_cm']))))
    return dict(rows=sum(len(p['position']) for p in parts),profile=profile,method=reason,
                rigid_parts=int(fit.get('rigid_parts',0)),issues={},review={},skeleton=rigdata)

def motions(fit):
    roles=list(fit['roles']);axes=fit['axes']
    animal=str(fit['profile'])=='animal'
    clips={}
    def clip(name,tracks,duration=2.):
        t=np.linspace(0.,duration,25)
        local=np.broadcast_to(np.eye(3),(len(t),len(roles),3,3)).copy()
        for bone,axis,angle,phase in tracks:
            if bone not in roles:continue
            u=t/duration
            if phase=='raise':a=np.sin(np.pi*u)**2
            elif phase=='lift':a=np.maximum(0.,np.sin(2.*np.pi*u))**2
            elif phase=='return':a=np.minimum(0.,np.sin(2.*np.pi*u))**2
            else:a=np.sin(2.*np.pi*u)
            rot=Rotation.from_rotvec((a*np.deg2rad(angle))[:,None]*axes[axis]).as_matrix()
            i=roles.index(bone)
            local[:,i]=local[:,i]@rot
        clips[name]=(t,local,np.zeros((len(t),3)))
    look=[('Neck',2,7.,'sweep'),('Head',2,13.,'sweep'),('Head',0,6.,'raise')]
    if animal:
        limbs=[];stride=[]
        for side,s in [('L',1),('R',-1)]:
            for typ,d in [('Front',1),('Hind',-1)]:
                suffix='.'+side
                sign=s*d
                joint=typ+'Upper'+suffix
                lower=typ+'Lower'+suffix
                ankle=typ+'Ankle'+suffix
                limbs.extend([(joint,0,-9.*sign,'raise'),(lower,0,11.*sign,'raise'),(ankle,0,-3.*sign,'raise')])
                phase='lift' if sign>0 else 'return'
                stride.extend([(joint,0,-13.*sign,'sweep'),(lower,0,10.*d,phase),
                               (ankle,0,-14.*d,phase),(typ+'Paw'+suffix,0,4.*d,phase)])
        tail=[('Tail1',2,9.,'sweep'),('Tail2',2,8.,'sweep'),('Tail3',2,6.,'sweep')]
        # Both 24 and 30 fps timelines land on the exact neutral key.
        clip('Stride',stride+tail,1.5)
        if 'Tail1' in roles:clip('Tail sweep',tail)
        limbs+=tail
    else:
        limbs=[]
        for side,s in [('L',1.),('R',-1.)]:
            limbs.extend([('Clavicle.'+side,1,-7.*s,'raise'),('UpperArm.'+side,1,-26.*s,'raise'),
                          ('Forearm.'+side,0,-30.,'raise'),('Hand.'+side,2,-6.*s,'raise')])
        clip('Reach',limbs)
        clip('Knee bend',[('Thigh.L',0,-20.,'raise'),('Shin.L',0,31.,'raise'),('Foot.L',0,-11.,'raise')])
    clip('Look around',look)
    clip('Body check',limbs+look,2.4)
    return clips
