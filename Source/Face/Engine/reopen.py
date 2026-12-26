"""Resume a sibling .mwface or recover the animation from one standalone GLB."""
from pathlib import Path
import json,struct,copy
import numpy as np
from face_sdk import Asset,sha,write_json
from surface import Frame,extract,bounds
from portable_pose import restore_authoring
from export_face import control_names
from acting_motion import catalog
from corrections import validate
from pose_io import studio_info,from_glb
import performance

def fitted(path):
    if path.suffix.lower()!='.glb':return False
    with path.open('rb') as f:
        h=f.read(20)
        if len(h)!=20:return False
        magic,version,_,size,kind=struct.unpack('<4sIIII',h)
        if magic!=b'glTF' or version!=2 or kind!=0x4e4f534a or size>128*1024*1024:return False
        payload=f.read(size)
        if b'"mortalWorksFaceBuild"' not in payload:return False
        return bool(json.loads(payload).get('extras',{}).get('mortalWorksFaceBuild'))

def adjacent(src):
    from jobs import load_project,read
    link=src.with_suffix('.mwface')
    if not link.is_file():return
    try:
        path,p,rig=load_project(link)
        if rig!=src:
            # A saved pose project references its original, neutral rig.
            if src.name.lower()!='pose.glb' or not src.with_suffix('.json').is_file():return
            record=read(src.with_suffix('.json'))
            if record.get('pose_sha256')!=sha(src) or record.get('export_sha256')!=p['rig_sha256']:return
            if record.get('controls')!=(p.get('studio_values') or p['values']):return
        return dict(project=str(path),file=str(rig),folder=str(path.parent),message='Matched the original editable project',
                    actions=p.get('actions') if 'actions' in p else catalog(Asset(rig,True)),studio=p.get('studio',{}))
    except (ValueError,KeyError,TypeError,OSError,IndexError):
        return

def earlier_features(meta,profile,frame,parts):
    # Pre-snapshot development builds kept the frame and R11 pin locations.
    # Recover view controls only. Never use these estimates to fit geometry.
    mark=meta.get('landmarks',{})
    points=mark.get('face_marks',{})
    if points:
        native=mark['frame']
        lo,hi=np.asarray(native['face_bounds'],float)
        axes=np.asarray(native['axes'],float)
        base=np.array([[1.,0,0],[0,0,1],[0,-1,0]])
        def decode(name):
            return frame.local(((lo+np.asarray(points[name])*(hi-lo))@axes)@base.T)
        mouth=decode('mouth')
        centers={k:decode('eye'+k) for k in ('L','R')}
        nose=mouth+np.array([0.,9.,4.])
    elif all(k in mark for k in ('nose','eyes','mouth')):
        lo,hi=bounds(parts)
        anchor=np.array([.5*(lo[0]+hi[0]),lo[1],0.])
        unit=(hi[1]-lo[1])*.001
        def decode(v):return frame.local(anchor+np.asarray(v)*unit)
        mouth=decode([*mark['mouth'][:2],mark['nose'][2]])
        nose=decode(mark['nose'])
        centers={k:decode([*mark['eyes'][k][:2],mark['nose'][2]]) for k in ('L','R')}
    else:raise ValueError('This early build needs its original .mwface project to recover the view.')
    eyes={k:[float(v[0]),float(v[1]),8.,4.,0.] for k,v in centers.items()}
    x,y=map(float,mouth[:2]);w=14.
    return dict(profile=profile,eyes=eyes,nose=nose.tolist(),mouth=[x,y,w],chin=[x,y-15.,0.],
                curve=[[x-w,y],[x+w,y]],method='Earlier Studio landmarks',confidence=0.,quality={})

def unpack_clips(a,meta,controls,bindings):
    selected=meta.get('clipNames',[])
    if not isinstance(selected,list) or not selected or len(selected)>512:raise ValueError('No facial clips in this GLB.')
    keys={};motions={};count=0
    allowed=set(controls)
    for title in selected:
        clips=[clip for clip in a.doc.get('animations',[]) if clip.get('name')==title]
        if len(clips)!=1:raise ValueError('Missing or ambiguous facial clip on this file.')
        clip=clips[0];times=None;values={}
        for ch in clip['channels']:
            if ch['target'].get('path')!='weights':continue
            sam=clip['samplers'][ch['sampler']]
            if sam.get('interpolation','LINEAR')!='LINEAR':raise ValueError('A fitted facial track was changed outside the project.')
            time=a.array(sam['input']).ravel()
            if times is None:times=time
            if not np.array_equal(time,times):raise ValueError('The facial channels have different time bases.')
            ni=ch['target']['node']
            mesh=a.doc['meshes'][a.doc['nodes'][ni]['mesh']]
            names=control_names(mesh,bindings)
            weights=a.array(sam['output']).reshape(len(time),len(names))
            for i,name in enumerate(names):
                if name not in allowed:continue
                if name in values and not np.array_equal(values[name],weights[:,i]):
                    raise ValueError('Inconsistent shared facial key on this rig.')
                values[name]=weights[:,i].copy()
        if times is None or not values:raise ValueError('The GLB is missing its fitted facial tracks.')
        count+=len(times)
        if count>400000:raise ValueError('Open this long performance with its original project.')
        ordered=list(values)
        seq=np.column_stack([values[k] for k in ordered])
        if not np.isfinite(seq).all() or np.min(seq)<-.00001 or np.max(seq)>1.00001:
            raise ValueError('An expression key is outside the fitted range.')
        np.clip(seq,0.,1.,out=seq)
        keys[title]=[[float(t),{ordered[i]:float(row[i]) for i in np.flatnonzero(row)}] for t,row in zip(times,seq)]
        extra=clip.get('extras',{})
        motion=extra.get('mortalWorksDialogue') if isinstance(extra,dict) else None
        if motion:
            if not isinstance(motion,dict) or not isinstance(motion.get('action'),str):raise ValueError('Invalid action metadata.')
            for k in ('cycles','duration','source_duration'):
                if not 0<float(motion[k])<=2000000:raise ValueError('Invalid motion length.')
            motions[title]=motion
    return keys,motions

def recover(src,folder,progress):
    from jobs import serialize
    progress(14,'Recovering editable facial keys')
    a=Asset(src)
    saved=a.doc['extras']['mortalWorksFace'].get('savedPose')
    restore_authoring(a)
    meta=a.doc['extras']['mortalWorksFace']
    meta.pop('savedPose',None)
    if meta.get('compactControls'):
        meta['controls']=meta.pop('compactControls')
    build=a.doc['extras']['mortalWorksFaceBuild']
    if build.get('schema')!=1:raise ValueError('Open this GLB with the version of Face that created it.')
    frame=Frame.load(build['frame'])
    profile=build['profile']
    parts=extract(a,True)
    f=build.get('features') or earlier_features(meta,profile,frame,parts)
    controls=meta.get('channels',meta['controls'])
    bindings=meta.get('bindings',{})
    seq,motions=unpack_clips(a,meta,controls,bindings)
    record={'frame':build['frame'],'features':f,'source_sha256':meta['source']}
    p=dict(version=1,rig='Face.glb',profile=profile,source=str(src),original=str(src),original_sha256=a.source_sha,
           keep_topology=bool(build.get('keep_topology',False)),controls=controls,bindings=bindings,studio=studio_info(meta),
           actions=catalog(a),sequences=seq,guides=record,report='Report.json',detached=True,
           values={k:0. for k in controls},presets=performance.library(controls),motions=motions)
    from head_motion import identify
    gesture=identify(a,frame,f,meta.get('source_face'),parts)
    if gesture:p['gesture']=gesture
    if any('Dialogue' in k for k in seq):p['selected']=list(seq)[-1]
    p.update(from_glb(saved,p))
    p['actor']=meta.get('actor',src.stem)
    validate(p,a)
    progress(61,'Restoring the neutral mesh')
    path=folder/'Face.glb'
    p['rig_sha256']=serialize(a,path)
    notes=['Recovered from a GLB. Use the original .mwface project for refitting landmarks and editing the original recording.']
    report=dict(status='Recovered facial rig',profile=profile,detection='Embedded rig and animation',
                eyes=meta.get('eyes',{}),mouth={'route':'Saved face'},controls=controls,notes=notes,studio=p['studio'],
                original_sha256=a.source_sha,output_sha256=p['rig_sha256'],clips=list(seq))
    from PIL import Image
    from raster import render
    view=render(parts,frame)
    Image.fromarray(view.rgb).save(folder/'Reference.png')
    write_json(folder/'Report.json',report)
    write_json(folder/'Face.mwface',p)
    if sha(src)!=a.source_sha:raise RuntimeError('The imported GLB changed during recovery.')
    progress(100,'Ready to animate')
    return dict(project=str(folder/'Face.mwface'),file=str(path),folder=str(folder),
                message='Recovered %d facial clips from this GLB'%len(seq))
