"""Constrain editable landmarks, preserving the fit's measured lip curve and eyelid contours."""
from copy import deepcopy
import math
import numpy as np
from surface import Frame

def vector(x,n,label):
    a=np.asarray(x,float)
    if a.shape!=(n,) or not np.isfinite(a).all() or np.abs(a).max()>1000:
        raise ValueError('Invalid '+label+' landmark.')
    return a

def geometry(f):
    if f.get('profile') not in ('human','robot','monster','animal'):raise ValueError('Unknown facial profile.')
    for key in ('nose','mouth','chin'):vector(f[key],3,key)
    if not .5<f['mouth'][2]<=85.:raise ValueError('Invalid mouth width.')
    if not {'L','R'}.issubset(f['eyes']) or len(f['eyes'])>30:raise ValueError('Invalid set of eye landmarks.')
    for side in f['eyes']:
        if not isinstance(side,str) or (side not in ('L','R') and not (side.startswith('Aux') and side[3:].isdigit())):
            raise ValueError('Invalid eye name.')
        x,y,w,h,r=vector(f['eyes'][side],5,side+' eye')
        if not .1<w<=45. or not .1<h<=45.:raise ValueError('Invalid eye dimensions.')
    curve=np.asarray(f['curve'],float)
    if curve.ndim!=2 or curve.shape[1]!=2 or not 2<=len(curve)<=2048 or not np.isfinite(curve).all():
        raise ValueError("Mouth guides require a finite 2D edge curve.")
    if np.any(np.diff(curve[:,0])<0.) or np.ptp(curve[:,0])<.1:raise ValueError('Check the order of the lip guides.')

def valid_rows(row,names):
    if not isinstance(row,dict) or any(name not in names or isinstance(v,bool) or not isinstance(v,(int,float)) or not 0<=v<=1 for name,v in row.items()):
        raise ValueError('Invalid controls in the project.')

def validate(p,asset):
    frame=Frame.load(p['guides']['frame'])
    features=p['guides']['features']
    geometry(features)
    if not isinstance(p['keep_topology'],bool) or p['profile']!=features['profile']:raise ValueError('Invalid fitting options.')
    meta=asset.doc.get('extras',{}).get('mortalWorksFace',{})
    if meta.get('channels',meta.get('controls'))!=p.get('controls') or p['guides']['source_sha256']!=meta.get('source'):
        raise ValueError('Control list or guides differ from the saved rig.')
    if not p['controls'] or len(p['controls'])>512 or not all(isinstance(k,str) and 0<len(k)<128 for k in p['controls']):
        raise ValueError('Invalid control list.')
    names=set(p['controls'])
    if len(names)!=len(p['controls']):raise ValueError('Duplicate control labels.')
    bindings=p.get('bindings',{})
    if not isinstance(bindings,dict) or bindings!=meta.get('bindings',{}) or not set(bindings).issubset(names):
        raise ValueError('Control bindings differ from the fitted rig.')
    if len(set(bindings.values()))!=len(bindings) or any(not isinstance(s,str) or not s or s in names for s in bindings.values()):
        raise ValueError('Invalid rig bindings.')
    for pose in p['presets'].values():valid_rows(pose,names)
    if not p['sequences'] or set(p['sequences'])!=set(meta.get('clipNames',[])):raise ValueError('Inconsistent motion library.')
    for title,keys in p['sequences'].items():
        if len(keys)<2 or not keys[-1][0]>0:raise ValueError('Animation clip has no samples.')
        prev=-1.
        for time,pose in keys:
            if not 0<=time<=3601 or time<=prev:raise ValueError('Invalid sample times.')
            prev=time;valid_rows(pose,names)

def adjust(original,draft):
    f=deepcopy(original)
    for field in ('mouth','nose','chin','eyes','eye_finish','iris'):
        if field in draft:f[field]=deepcopy(draft[field])
    geometry(f)
    if set(f['eyes'])!=set(original['eyes']):raise ValueError("Cannot change the eye count while adjusting landmarks.")
    if f.get('evidence',{}).get('sensor_count')==1 or f.get('evidence',{}).get('single_eye'):f['eyes']['R']=list(f['eyes']['L'])
    elif f['eyes']['L'][0]<=f['eyes']['R'][0]+1:raise ValueError("Separate the left and right eye guides.")
    if f['chin'][1]>=f['mouth'][1]:raise ValueError("Place the chin below the lips.")
    if f['mouth'][1]>=min(e[1] for e in f['eyes'].values()):raise ValueError('Place the mouth below the eyes.')
    before,after=np.array(original['mouth']),np.array(f['mouth'])
    scale=after[2]/before[2]
    curve=np.array(original['curve'])
    curve[:,0]=after[0]+scale*(curve[:,0]-before[0])
    curve[:,1]+=after[1]-before[1]
    f['curve']=curve.tolist()
    if 'profile_path' in f:
        path=np.array(original['profile_path'])
        path[:,1]+=after[1]-before[1]
        f['profile_path']=path.tolist()
    for side,outline in f.get('outlines',{}).items():
        start=vector(original['eyes'][side],5,'eye')
        finish=vector(f['eyes'][side],5,'eye')
        for name,arr in outline.items():
            q=np.asarray(arr)-start[:2]
            q[:,1]-=q[:,0]*start[4]
            q*=finish[2:4]/start[2:4]
            q[:,1]+=q[:,0]*finish[4]
            outline[name]=(q+finish[:2]).tolist()
    f['user_adjustment']=True
    geometry(f)
    return f

def reproject(s,f):
    if not f.get('user_adjustment'):return
    for key in ('nose','chin'):
        q=f[key]
        d=float(s.sample(q[0],q[1]))
        if np.isfinite(d) and abs(d)<190.:q[2]=d
    for key,q in [('mouth',f['mouth']),*list(f['eyes'].items())]:
        if abs(q[0])>86 or abs(q[1])>86 or float(s.sample(q[0],q[1]))< -1000:
            raise ValueError('The '+key+' guide is off the visible surface. Move it back onto the character.')
