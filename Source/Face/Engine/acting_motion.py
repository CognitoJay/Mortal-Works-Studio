"""Combine the current facial performance with an existing action on this rig."""
from copy import deepcopy
import math
import numpy as np
from surface import column

def transforms(clip):
    return [c for c in clip.get('channels',[]) if c['target'].get('path') in ('translation','rotation','scale') and 'node' in c['target']]

def catalog(a):
    actions=[]
    for clip in a.doc.get('animations',[]):
        channels=transforms(clip)
        name=clip.get('name','')
        extra=clip.get('extras')
        if not name or not channels or (isinstance(extra,dict) and extra.get('mortalWorksDialogue')):continue
        times={};loop=True
        for channel in channels:
            sampler=clip['samplers'][channel['sampler']]
            key=sampler['input']
            if key not in times:
                t=a.array(key).ravel()
                times[key]=(float(t[0]),float(t[-1]))
            track=column(a,sampler['output'])
            first,last=(track[1],track[-2]) if sampler.get('interpolation')=='CUBICSPLINE' else (track[0],track[-1])
            loop&=np.max(abs(last-first))<.000012
        duration=max(x[1] for x in times.values())
        if duration<=0.:continue
        loop=bool(loop and all(abs(start)<.000001 and abs(end-duration)<.00001 for start,end in times.values()))
        actions.append(dict(name=name,duration=duration,tracks=len(channels),loop=loop))
    return [act for act in actions if sum(row['name']==act['name'] for row in actions)==1]

def combine(a,title,action,duration,mode='fit'):
    if not action:return None
    if mode not in ('fit','cycle'):raise ValueError('Use Fit or Cycle for the body action.')
    info=next((c for c in catalog(a) if c['name']==action),None)
    if info is None:raise ValueError('Choose a named skeleton or object motion from this character.')
    cycles=1
    if mode=='cycle':
        if not info['loop']:raise ValueError('This action has different start and end poses. Choose Fit to play it once.')
        cycles=max(1,round(duration/info['duration']))
    clips=a.doc['animations']
    origin=next(c for c in clips if c.get('name')==action)
    destination=next(c for c in clips if c.get('name')==title)
    seconds=float(duration)/cycles
    scale=seconds/info['duration']
    if not math.isfinite(scale) or scale<.00001:raise ValueError('The selected motion is too long to fit this dialogue.')
    keys={};samplers={};count=0
    # A transform animation has its own timebase. Reuse each source sampler
    # exactly once and only scale its time axis, never resample the rotations.
    for channel in transforms(origin):
        idx=channel['sampler']
        if idx not in samplers:
            sample=deepcopy(origin['samplers'][idx])
            time_key=sample['input']
            k=sample['output']
            method=sample.get('interpolation','LINEAR')
            if method not in ('STEP','LINEAR','CUBICSPLINE'):raise ValueError('Unsupported motion interpolation.')
            if time_key not in keys:
                t=a.array(time_key).astype(float).ravel()
                if len(t)*cycles>2000000:raise ValueError('Use a shorter take or fit the action once.')
                times=t*scale
                if cycles>1:
                    section=(times[:-1][None,:]+seconds*np.arange(cycles)[:,None]).ravel()
                    times=np.r_[section,duration]
                times=times.astype('f4')
                if not (np.diff(times)>0).all():raise ValueError('The body action contains overlapping keys.')
                keys[time_key]=a.add_array(times,'SCALAR',True)
            sample['input']=keys[time_key]
            cubic=method=='CUBICSPLINE'
            if cycles>1 or cubic:
                width=3 if cubic else 1
                rows=column(a,k).astype('f4')
                count+=rows.size*cycles
                if count>20000000:raise ValueError('Use Fit or a shorter take for this dense action.')
                if cubic:
                    # Derivatives per second change inversely with elapsed time.
                    rows[::3]/=scale;rows[2::3]/=scale
                if cycles>1:
                    repeated=np.vstack((np.tile(rows[:-width],(cycles,1)),rows[-width:]))
                    if cubic:
                        # Retain the incoming slope from the end of each loop.
                        repeated[len(rows)-3:-3:len(rows)-3]=rows[-3]
                    rows=repeated
                sample['output']=a.add_array(rows,a.doc['accessors'][k]['type'])
            samplers[idx]=len(destination['samplers'])
            destination['samplers'].append(sample)
        copy=deepcopy(channel)
        copy['sampler']=samplers[idx]
        destination['channels'].append(copy)
    record=dict(action=action,mode=mode,cycles=cycles,source_duration=info['duration'],
                duration=duration,transform_tracks=info['tracks'])
    non_motion=len(origin['channels'])-info['tracks']
    if non_motion:record['non_transform_tracks_excluded']=non_motion
    destination.setdefault('extras',{})['mortalWorksDialogue']=record
    return record
