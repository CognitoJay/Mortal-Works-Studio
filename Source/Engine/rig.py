"""Detached geometry-only body binding plus facial shape keys on the same skin."""
from pathlib import Path
import os,sys,json,tempfile,argparse,copy,traceback
ROOT=Path(__file__).resolve().parent
MW=ROOT.parent
sys.path.insert(0,str(ROOT/'face'))
import numpy as np
from face_sdk import Asset,sha,write_json
from surfaces import read_neutral
from motion import BASIS,drive_supports
from one_click import automatic_clips
from scipy.spatial.transform import Rotation
def motions(fit):
    from anatomy04 import unit
    clips=automatic_clips(fit)
    names=fit['roles'].tolist()
    pts=fit['world_cm']
    def p(k):return pts[names.index(k)]
    def bend_clip(name,rows,frames=(0.,.5,1.,.5,0.),duration=2.):
        local=np.broadcast_to(np.eye(3),(len(frames),len(names),3,3)).copy()
        for k,f in enumerate(frames):
            for n,axis,angle in rows:
                local[k,names.index(n)]=Rotation.from_rotvec(unit(np.array(axis))*np.deg2rad(angle*f)).as_matrix()
        clips[name]=(np.linspace(0,duration,len(frames)).tolist(),drive_supports(local,names),np.zeros((len(frames),3)))
    close=[]
    elbows=[]
    stride=[]
    for side,sign in [('L',1),('R',-1)]:
        s='.'+side
        if 'index1'+s in names:
            # Recover the palm frame from the actual knuckle row, including palms-in
            # and palms-forward. Rotate each long digit in its own flexion plane.
            across=unit(p('index1'+s)-p('pinky1'+s))
            distal=unit(p('middle3'+s)-p('hand'+s))
            palmar=unit(np.cross(-sign*across,distal))
            for digit in ('index','middle','ring','pinky','thumb'):
                controls=[]
                for j,angle in enumerate([47,60,35] if digit!='thumb' else [31,28,23],1):
                    key=digit+str(j)+s
                    ray=unit(p(digit+str(j+1)+s)-p(key)) if j<3 else unit(p(key)-p(digit+'2'+s))
                    palm=palmar
                    if digit=='thumb':palm=unit(palmar*.8-across+distal*.28)
                    axis=unit(np.cross(ray,palm))
                    controls.append((key,axis,angle))
                bend_clip(digit+s,controls,duration=1.35)
                close.extend(controls)
        sh,el,hand=[p(r+s) for r in ['upperarm','forearm','hand']]
        abduction=np.rad2deg(np.arctan2(abs(el[0]-sh[0]),sh[2]-el[2]))
        total=np.clip(164-abduction,114,150)
        axis=[0,-sign,0]
        bend_clip('Reach '+('left' if sign==1 else 'right'),[('clavicle'+s,axis,42),('upperarm'+s,axis,total-42)])
        elbows.append(('forearm'+s,unit(np.cross(hand-el,[0,-1,0])),92))
        stride.extend([('thigh'+s,[1,0,0],-sign*28),('shin'+s,[1,0,0],29 if sign==1 else 10),
                       ('upperarm'+s,[1,0,0],sign*23),('forearm'+s,[1,0,0],-16)])
    bend_clip('Elbows',elbows)
    bend_clip('Head turn',[('neck',[0,0,1],16),('head',[0,0,1],31)],(0,.7,1,0,-.7,-1,0),2.8)
    bend_clip('Stride',stride)
    if close:bend_clip('Grip',close)
    bend_clip('Body check',stride+[('chest',[0,0,1],-9),('head',[0,0,1],24),('neck',[1,0,0],6)]+[(n,axis,a*.58) for n,axis,a in close])
    return clips

def attach(a,parts,out,fit):
    # Bake static node transforms once. The standard glTF skin now operates in world rest.
    doc=a.doc
    nodes=[]
    with np.load(out/'bindings.npz') as bindings_data:
        for i,p in enumerate(parts):
            ni=p['node'];n=doc['nodes'][ni]
            if ni not in nodes:nodes.append(ni)
            prim=a.primitive(p['mesh'],p['primitive'])
            at=prim['attributes']
            transform=a.world_matrix(ni)
            if not np.array_equal(transform,np.eye(4)):
                at['POSITION']=a.add_array((p['position']@BASIS.T).astype('f4'),'VEC3',True)
                if 'normal' in p:at['NORMAL']=a.add_array((p['normal']@BASIS.T).astype('f4'),'VEC3')
                if 'TANGENT' in p:
                    tangent=p['TANGENT'].copy();tangent[:,:3]=tangent[:,:3]@BASIS.T
                    at['TANGENT']=a.add_array(tangent,'VEC4')
                # Morph offsets are vectors, so translation is never applied. Preserve
                # authored shape keys when flattening a hierarchy into the rest frame.
                linear=transform[:3,:3]
                for target in prim.get('targets',[]):
                    for attr,ref in list(target.items()):
                        if attr not in ['POSITION','NORMAL','TANGENT']:raise ValueError('Unhandled morph attribute '+attr)
                        m=np.linalg.inv(linear) if attr=='NORMAL' else linear.T
                        v=a.array(ref)@m
                        target[attr]=a.add_array(v.astype('f4'),'VEC3',attr=='POSITION')
                if np.linalg.det(transform[:3,:3])<0:prim['indices']=a.add_array(p['triangles'].astype('u4').ravel(),'SCALAR')
            tag=f'p{i:02d}_'
            j=bindings_data[tag+'joints'];w=bindings_data[tag+'weights']
            if not (len(w)==len(p['position']) and j.max()<len(fit['roles']) and w.min()>=0 and np.allclose(w.sum(1),1,atol=1e-6)):raise ValueError('Invalid binding')
            at['JOINTS_0']=a.add_array(j,'VEC4')
            at['WEIGHTS_0']=a.add_array(w,'VEC4')
    mesh_nodes=[dict(name=doc['nodes'][i].get('name') or 'Surface'+str(i),mesh=doc['nodes'][i]['mesh'],skin=0,extras=doc['nodes'][i].get('extras',{})) for i in nodes]
    for item,idx in zip(mesh_nodes,nodes):
        if 'weights' in doc['nodes'][idx]:item['weights']=doc['nodes'][idx]['weights']
    doc['nodes']=mesh_nodes;doc['scene']=0
    offset=len(nodes)
    doc['scenes']=[dict(nodes=list(range(offset+1)))]
    put=a.add_array
    doc["animations"]=[]
    pts=fit['world_cm']@BASIS.T*.01
    parents=fit['parent']
    names=fit['roles'].tolist()
    local=pts.copy()
    local[1:]-=pts[parents[1:]]
    doc['nodes']+=[dict(name=n,translation=p.tolist()) for n,p in zip(names,local)]
    for i,p in enumerate(parents):
        if p>=0: doc['nodes'][p+offset].setdefault('children',[]).append(i+offset)
    matrices=np.tile(np.eye(4),(len(pts),1,1)); matrices[:,:3,3]=-pts
    doc['skins']=[dict(name='Mortal Works body',skeleton=offset,joints=list(range(offset,len(pts)+offset)),
                       inverseBindMatrices=put(matrices.transpose(0,2,1).astype('f4'),'MAT4'))]
    append_motion(doc,put,fit,doc['skins'][0]['joints'])

def append_motion(doc,put,fit,nodes):
    """Write R04 motion tracks against an explicit node map, including an extended Genesis skin."""
    pts=fit['world_cm']@BASIS.T*.01
    for name,(times,local_rot,root_delta) in motions(fit).items():
        times=np.array(times,'f4')
        assert np.all(np.diff(times)>0),name
        inp=put(times,'SCALAR',True)
        a=dict(name=name,channels=[],samplers=[])
        def channel(index,prop,data,kind):
            a['channels'].append(dict(sampler=len(a['samplers']),target=dict(node=int(nodes[index]),path=prop)))
            a['samplers'].append(dict(input=inp,output=put(data.astype('f4'),kind),interpolation='LINEAR'))
        for i,rot in enumerate(np.swapaxes(local_rot,0,1)):
            if np.max(np.abs(rot-np.eye(3)))<1e-8:continue
            q=Rotation.from_matrix(BASIS@rot@BASIS.T).as_quat()
            for k in range(1,len(q)):
                if q[k-1]@q[k]<0: q[k]*=-1
            channel(i,'rotation',q,'VEC4')
        if np.max(np.abs(root_delta))>1e-6:
            channel(0,'translation',pts[0]+root_delta@BASIS.T*.01,'VEC3')
        if a['channels']: doc['animations'].append(a)

def process(path,out,mode='both',locks=None,marks=None):
    import bind04,portrait04,intake04,time
    from datetime import datetime,timezone
    started=time.perf_counter()
    if mode not in ('face','body','both'):raise ValueError('Unknown fit mode')
    path=Path(path).resolve();out=Path(out).resolve()
    if path.parent==out:raise ValueError('Use a new folder for the result')
    if out.exists() and any(out.iterdir()):raise ValueError('Choose a fresh output directory')
    out.mkdir(exist_ok=True,parents=True)
    src,a,sig=intake04.read_source(path,out)
    doc=a.doc
    intake04.preflight(a,mode)
    actor=path.stem
    metadata=doc.get('extras',{}).get('mortalWorksBody')
    if mode=='face' and metadata:actor=metadata.get('actor',actor)
    result=dict(version=4,actor=actor,source=str(path),source_sha256=sig,mode=mode,
                neutral=str(src),neutral_sha256=a.source_sha,created_utc=datetime.now(timezone.utc).isoformat())
    if mode!='face':
        print('Measuring body, arm surfaces and individual finger paths',flush=True)
        parts=read_neutral(src)
        if locks and 'source_sha256' in locks:
            if locks['source_sha256']!=sig:raise ValueError('Body markers belong to a different input')
            locks=locks['locks']
        frame=bind04.solve(parts,out,locks)
        result['frame']=frame
        print(len(parts),'surfaces,',frame['rows'],'fitting points. Baking the motion tests.',flush=True)
        with np.load(out/'skin.npz') as fit:
            attach(a,parts,out,fit)
            result['joints']=len(fit['roles'])
        del parts
        result['issues']=frame['issues']
        result['review']=frame['review']
        result['body_clips']=[c['name'] for c in doc['animations']]
        result['normal_repairs']=intake04.heal_normals(a)
        result['tangent_rows_added']=intake04.complete_tangent_frames(a)
        meta=dict(version=4,source=sig,actor=actor,issues=result['issues'],review=result['review'])
        doc.setdefault('extras',{})['mortalWorksBody']=meta
        intake04.trim(a)
        a.save(out/'Body.glb')
        result.update(glb='Body.glb',body_sha256=sha(out/'Body.glb'))
        result['body_seconds']=round(time.perf_counter()-started,3)
        write_json(out/'body.json',result)
        print('Saved Body.glb with',result['joints'],'joints',flush=True)
    else:
        result['normal_repairs']=intake04.heal_normals(a)
        result['tangent_rows_added']=intake04.complete_tangent_frames(a)
        if metadata:
            result['joints']=len(doc['skins'][0]['joints'])
            result['issues']=metadata.get('issues',{})
            result['review']=metadata.get('review',{})
            result['body_clips']=[c.get('name','') for c in doc.get('animations',[])]
    if mode!='body':
        print('Measuring eye contrast, nose projection and lip relief',flush=True)
        if marks and marks.get('source_sha256',sig) not in (sig,a.source_sha,metadata.get('source') if metadata else sig):
            raise ValueError('Facial markers belong to a different input')
        fields,report=portrait04.build(a,out,marks)
        result['face']=report
        result['controls']=list(fields)
        write_json(out/'face.json',report)
        # The internal neutral GLB in a Blender run is reproducible by source hash.
        original=json.loads((out/'face-markers.json').read_text())
        original['source_sha256']=sig
        if (marks or {}).get('preserve_topology'):original['preserve_topology']=True
        write_json(out/'face-markers.json',original)
        if fields:
            active=portrait04.install(a,fields)
            clips=portrait04.clips(a,active,fields)
            doc.setdefault('extras',{})['mortalWorksFace']=dict(schema=4,actor=actor,source=sig,controls=list(fields),clipNames=clips,
                        landmarks=report.get('landmarks',{}),source_face=report.get('source_face',{}),
                        composition='Normalize vowels, then apply closure. Opposing gaze cancels.',eyes=report['eyes'],status=report['status'])
            intake04.trim(a)
            final=out/'Rigged.glb'
            a.save(final)
            result.update(face_clips=clips,glb=final.name,export_sha256=sha(final))
            print('Saved',len(fields),'face controls and',len(clips),'expression clips',flush=True)
    if sha(path)!=sig:raise RuntimeError('Source changed during fit. Outputs require review.')
    notes=[]
    if result.get('issues'):notes.append('Check hand or joint coverage')
    if result.get('review'):notes.append('Review covered or layered joints')
    if mode!='body' and (not result.get('controls') or report['status']!='Full motion review'):
        notes.append(report['status'])
    result['status']=' · '.join(notes) if notes else 'Ready for motion review'
    result['elapsed_seconds']=round(time.perf_counter()-started,3)
    write_json(out/'fit.json',result)
    print(result['status'],out,result.get('glb',''),flush=True)
    return result

