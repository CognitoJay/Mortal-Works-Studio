"""Retarget the Studio motion bank or verified Hahne CMU captures to a fitted biped.
The first calibration frame is excluded from the motion. The extra CMU recordings are optional.
"""
from pathlib import Path
import argparse, hashlib, json, sys, os
from datetime import datetime
import numpy as np
from scipy.spatial.transform import Rotation
sys.path.insert(0, str(Path(__file__).resolve().parent / 'face'))
import soma_motion
import setup_cmu
from motion import BASIS, aimed, drive_supports
from face_sdk import Asset
ROOT=Path(__file__).resolve().parents[1]
CATALOG=json.loads((ROOT/'Engine/cmu_clips.json').read_text(encoding='utf8'))
KIMODO=soma_motion.catalog()
LIB=ROOT/'Motion/CMU'
MAP={'pelvis':'Hips','spine':'Spine','chest':'Spine1','neck':'Neck1','head':'Head'}
AIM={}
for letter,side in (('L','Left'),('R','Right')):
    s='.'+letter
    for role,joint in [('thigh','UpLeg'),('shin','Leg'),('foot','Foot'),('toe','ToeBase'),
                       ('clavicle','Shoulder'),('upperarm','Arm'),('forearm','ForeArm'),('hand','Hand')]:
        MAP[role+s]=side+joint
    for parent,child in [('upperarm','forearm'),('forearm','hand'),('thigh','shin'),('shin','foot')]:
        AIM[parent+s]=child+s

def source(path,stride=4):
    """Read only the expected hierarchy, degree order and frame timing."""
    raw=path.read_text(encoding='ascii')
    tree,data=raw.split('MOTION',1)
    stack=[]; names=[]; parents=[]; offsets=[]
    for line in tree.splitlines():
        cols=line.split()
        if not cols:continue
        kind=cols[0]
        if kind in ('ROOT','JOINT'):
            names.append(cols[1])
            parents.append(stack[-1] if stack else -1)
            stack.append(len(names)-1)
        elif kind=='End':stack.append(None)
        elif kind=='}':stack.pop()
        elif kind=='OFFSET' and stack[-1]!=None:offsets.append([float(v) for v in cols[1:]])
        elif kind=='CHANNELS':
            assert cols[-3:]==['Zrotation','Yrotation','Xrotation']
            assert int(cols[1])==(6 if len(names)==1 else 3)
    assert len(names)==len(offsets) and not stack and set(names)>=set(MAP.values())
    n,step,numbers=data.strip().split('\n',2)
    samples=int(n.split(':')[1])
    dt=float(step.split(':')[1])
    assert 0.0082<dt<0.0085 and samples>=3
    frames=np.fromstring(numbers,sep=' ').reshape(samples,3+3*len(names))
    assert np.all(np.isfinite(frames))
    pick=np.r_[0,np.arange(1,samples,stride)]
    raw=frames[pick]
    world=Rotation.from_euler('ZYX',raw[:,3:].reshape(-1,3),degrees=True).as_matrix()
    world=BASIS.T@world.reshape(len(raw),len(names),3,3)@BASIS
    offsets=np.asarray(offsets)@BASIS
    point=np.zeros((len(raw),len(names),3))
    for i,p in enumerate(parents):
        if p>=0:
            world[:,i]=world[:,p]@world[:,i]
            point[:,i]=point[:,p]+world[:,p]@offsets[i]
    # No root translation for frame zero. Keep captured root travel separate.
    return names,point,world,(raw[1:,:3]-raw[1,:3])@BASIS,(pick[1:]-1)*dt

def transfer(fit,data):
    names,point,world,travel,times=data
    roles=list(fit['roles'])
    pts=fit['world_cm']
    parents=fit['parent']
    assert roles[0]=='pelvis' and set(MAP)<=set(roles)
    calibrated={}
    for role,child in AIM.items():
        actual=pts[roles.index(child)]-pts[roles.index(role)]
        reference=point[0,names.index(MAP[child])]-point[0,names.index(MAP[role])]
        calibrated[role]=aimed(actual,reference)
    for s in ('.L','.R'):calibrated['hand'+s]=calibrated['forearm'+s]
    out=np.broadcast_to(np.eye(3),(len(times),len(roles),3,3)).copy()
    global_rot={}
    for i,k in enumerate(roles):
        if k not in MAP:continue
        j=names.index(MAP[k])
        # Original actor may have a T pose, splayed stance or relaxed A pose.
        # Match each bone direction at calibration before applying the world-space delta.
        absolute=(world[1:,j]@world[0,j].T)@calibrated.get(k,np.eye(3))
        global_rot[i]=absolute
        out[:,i]=absolute if parents[i]<0 else np.swapaxes(global_rot[parents[i]],1,2)@absolute
    lengths=[]
    for k,target in AIM.items():
        if k.startswith(('thigh','shin')):
            lengths.append(np.linalg.norm(pts[roles.index(target)]-pts[roles.index(k)])/
                np.linalg.norm(point[0,names.index(MAP[target])]-point[0,names.index(MAP[k])]))
    drive_supports(out,roles)
    return times,out,travel*np.mean(lengths)

def check(fit,data,anim,*,adjusted=False):
    names,point,world,travel,_=data
    pts=fit['world_cm'];roles=list(fit['roles'])
    times,local,delta=anim
    gr=local.copy()
    for i,k in enumerate(fit['parent']):
        if k>=0:gr[:,i]=gr[:,k]@gr[:,i]
    worst=0.
    for k,child in AIM.items():
        u=gr[:,roles.index(k)]@(pts[roles.index(child)]-pts[roles.index(k)])
        v=point[1:,names.index(MAP[child])]-point[1:,names.index(MAP[k])]
        u/=np.linalg.norm(u,axis=1)[:,None];v/=np.linalg.norm(v,axis=1)[:,None]
        worst=max(worst,float(np.linalg.norm(u-v,axis=1).max()))
    if not np.isfinite(local).all() or not np.all(np.diff(times)>0) or worst>=(.55 if adjusted else 1.e-6):
        raise ValueError('Invalid retargeting or excessive limb correction.')
    step=local[1:]@local[:-1].swapaxes(2,3)
    step=np.rad2deg(np.arccos(np.clip((np.trace(step,axis1=2,axis2=3)-1)*.5,-1.,1.)))
    t,i=np.unravel_index(np.argmax(step),step.shape)
    return dict(samples=len(times),seconds=round(float(times[-1]),3),direction_error=worst,
        max_step_deg=round(float(step[t,i]),3),at_frame=int(t),role=str(roles[i]))

def selection(labels):
    if not labels:raise ValueError('Select at least one motion.')
    if len(labels)!=len(set(labels)):raise ValueError('A motion was selected twice.')
    for label in labels:
        if label in KIMODO:
            # The adapter checks the full bank before returning its catalogue.
            continue
        elif label in CATALOG:
            entry=CATALOG[label]
            path=LIB/(label+'.bvh')
        else:raise ValueError(f'Unknown recording {label}. See --list.')
        if not path.is_file():raise FileNotFoundError(f'Missing motion file {path}. Run Setup CMU.cmd to add the optional recordings.')
        if hashlib.sha256(path.read_bytes()).hexdigest()!=entry['sha256']:
            raise ValueError(f'Unexpected contents in {path.name}. Replace the damaged recording before playback.')

def build(folder,labels,output=None,stride=4,limit=0,descriptive=False,ground=False,direct=False,wardrobe=None):
    selection(labels)
    if stride<1:raise ValueError('Invalid sample interval.')
    with np.load(folder/'skin.npz',allow_pickle=False) as records:
        f={k:records[k] for k in ('roles','world_cm','parent')}
    if not set(MAP)<=set(f['roles']) or f['roles'][0]!='pelvis':
        raise ValueError('This library needs a human biped with a pelvis and two limbs on each side. Other profiles include their own actions in Body.glb.')
    record={}
    floor=None
    guard=None
    if output:
        actor=Asset(folder/'Body.glb')
        if len(actor.doc.get('skins',[]))!=1:raise ValueError('Expected a single fitted armature.')
        joints=actor.doc['skins'][0]['joints']
        actual=[actor.doc['nodes'][i]['name'] for i in joints]
        if actual!=list(f['roles']):raise ValueError('Use the original Body.glb and skin.npz pair from the same fit.')
        # Two characters may share every role. Compare the fitted joint
        # coordinates too before writing playback from two separate files.
        pts=f['world_cm']
        parent=f['parent']
        for i,node in enumerate(joints):
            joint=actor.doc['nodes'][node]
            origin=pts[parent[i]] if parent[i]>=0 else 0.
            expected=.01*((pts[i]-origin)@BASIS.T)
            if not np.allclose(joint.get('translation',[0.,0.,0.]),expected,atol=1.e-6):
                raise ValueError('Bone positions differ. Select the original Body.glb paired with its own skin.npz.')
        if ground:
            from playback_floor import Floor
            floor=Floor(actor,f)
        if descriptive and not direct:
            from playback_contact import Clearance
            guard=Clearance(actor,f)
        actor.doc['animations']=[]
    for label in labels:
        kim=label in KIMODO
        entry=(KIMODO if kim else CATALOG)[label]
        data=soma_motion.source(entry,MAP) if kim else source(LIB/(label+'.bvh'),stride)
        times,local,delta=transfer(f,data)
        repaired=[]
        if descriptive:
            if not direct:
                from motion_continuity import moderate
                from playback_balance import balance
                balance(local,list(f['roles']),f['world_cm'],source=kim)
            # CMU stores a rounded 120 Hz interval. Prevent a short final
            # frame from leaving an unanimated gap between two NLA strips.
            if kim or stride==4:times=np.arange(len(times),dtype=float)/30.
        record[label]=check(f,data,(times,local,delta))
        if descriptive and not direct:
            # Validate the transfer separately from arm collision handling.
            # Record what changed, including the true final angular step.
            if guard is not None:record[label]['clearance']=guard.adjust(local)
            repaired=moderate(local,list(f['roles']))
            pose=check(f,data,(times,local,delta),adjusted=True)
            mismatch=min(1.,pose.pop('direction_error')*.5)
            record[label]['max_limb_offset_deg']=round(float(2.*np.rad2deg(np.arcsin(mismatch))),3)
            record[label].update(pose)
            if repaired:record[label]['smoothed']=repaired
        if floor is not None:
            delta,quality=floor.adjust(local,delta)
            record[label].update(quality)
        title=entry['title']
        print(f"  {label}  {title}  /  {len(times):,} frames",flush=True)
        if not output:continue
        if limit:times,local,delta=times[:limit],local[:limit],delta[:limit]
        index=actor.add_array(times.astype('f4'),'SCALAR',True)
        name=(entry['category']+' - '+title if descriptive else 'MW '+label) if kim else 'CMU '+label+('  '+title if descriptive else '')
        record[label]['action_name']=name
        clip=dict(name=name,channels=[],samplers=[])
        def push(j,prop,values,kind):
            clip['channels'].append(dict(sampler=len(clip['samplers']),target=dict(node=int(joints[j]),path=prop)))
            ix=actor.add_array(values.astype('f4'),kind)
            clip['samplers'].append(dict(input=index,output=ix,interpolation='LINEAR'))
        for i,rot in enumerate(local.swapaxes(0,1)):
            if np.max(np.abs(rot-np.eye(3)))<1.e-7:continue
            q=Rotation.from_matrix(BASIS@rot@BASIS.T).as_quat()
            flip=(q[1:]*q[:-1]).sum(1)<0
            q[1:]*=np.cumprod(np.where(flip,-1.,1.))[:,None]
            push(i,'rotation',q,'VEC4')
        push(0,'translation',((f['world_cm'][0]+delta)*.01)@BASIS.T,'VEC3')
        actor.doc['animations'].append(clip)
    if output:
        if output.exists():raise FileExistsError(f'Choose a new playback filename. {output} exists.')
        output.parent.mkdir(parents=True,exist_ok=True)
        if wardrobe is not None and descriptive and not direct:
            try:
                from playback_garment import refine
                report=refine(actor,f,folder)
                if not report:
                    from playback_skirt import refine as adapt_skirt
                    report=adapt_skirt(actor,f,folder)
                wardrobe.update(report)
            except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError,RuntimeError,ArithmeticError) as exc:
                wardrobe.update(applied=False,reason=str(exc))
                print('  Kept the saved clothing weights. '+str(exc),flush=True)
        actor.save(output)
    return record


def playback(src,args):
    from auto_fit import fit
    src=src.resolve(strict=True)
    if src.is_dir():
        if (src/'Result/Body.glb').is_file():src=src/'Result'
        src=(src/'Body.glb').resolve(strict=True)
    if src.name.lower()=='body.glb' and (src.parent/'skin.npz').is_file():
        folder=src.parent
    elif src.name.lower()=='body.glb':
        raise ValueError('For an existing rig, choose Body.glb inside its original Result folder alongside skin.npz.')
    else:
        folder=fit(src,args).parent
    stamp=datetime.now().strftime('%Y-%m-%d_%H-%M-%S_%f_')+str(os.getpid())
    out=(args.runs/('Playback_'+stamp)).resolve()
    out.mkdir(exist_ok=False,parents=True)
    print(f'\nBuilding {len(args.clips)} actions at 30 fps',flush=True)
    wardrobe=None if args.direct or args.fixed_weights else {}
    details=build(folder,args.clips,out/'Motion Library.glb',descriptive=True,ground=not (args.raw_root or args.direct),direct=args.direct,wardrobe=wardrobe)
    record=dict(source=str(folder/'Body.glb'),fps=30,garment_adjustment=wardrobe,pose_adjustment=not args.direct,floor_adjustment=not (args.raw_root or args.direct),samples=sum(x['samples'] for x in details.values()),
        actions={k:dict(title=(KIMODO if k in KIMODO else CATALOG)[k]['title'],**v) for k,v in details.items()},
        credit='Mortal Works body motion data generated with Kimodo and optional CMU Graphics Lab Motion Capture Database, 2010 Bruce Hahne BVH conversion. http://mocap.cs.cmu.edu/')
    (out/'Motions.json').write_text(json.dumps(record,indent=2),encoding='utf8')
    if args.timeline is None:
        from intake04 import blender_path
        try:blender_path()
        except ValueError:args.timeline=False
        else:args.timeline=True
    if args.timeline:
        from intake04 import run_blender
        print('\nAssembling the Blender timeline. The GLB is already saved.',flush=True)
        paths=[out/'Motion Library.glb',out/'Motion Library.blend']
        from tempfile import TemporaryDirectory
        with TemporaryDirectory(prefix='Garment_',dir=out) as temp:
            if (wardrobe and wardrobe.get('applied') and 'floor_change_mm' in wardrobe
                    and len(details)==1 and wardrobe.get('after',{}).get('skin',{}).get('frames')):
                try:
                    from playback_drape import prepare
                    file=Path(temp)/'walk.npz'
                    trial=prepare(folder,paths[0],file)
                    if trial:
                        paths.append(file)
                        record['blender_skirt']=trial
                except (ArithmeticError,ValueError,RuntimeError,KeyError,IndexError,OSError) as exc:
                    print('  Keeping the skinned skirt. '+str(exc),flush=True)
            run_blender('motion_timeline.py',paths,out)
            if 'blender_skirt' in record:
                record['blender_skirt']['applied']=file.with_suffix('.ok').is_file()
        if 'blender_skirt' in record:
            (out/'Motions.json').write_text(json.dumps(record,indent=2),encoding='utf8')
        print('  '+str(out/'Motion Library.blend'))
        print('  Press Space to play. Alt P over the timeline clears the opening preview range.')
    print('\nThe GLB also contains individual actions for use at 30 fps.' if args.timeline else
          '\nImport into Blender at 30 fps and choose an action in the Action Editor.')
    print('  '+str(out/'Motion Library.glb'))

def main():
    from auto_fit import choose_source
    p=argparse.ArgumentParser(description='Retarget the local motion banks to a Mortal Works human rig.')
    p.add_argument('sources',nargs='*',type=Path)
    output=p.add_mutually_exclusive_group()
    output.add_argument('--glb-only',dest='timeline',action='store_false',help='skip the Blender playback file')
    output.add_argument('--timeline',dest='timeline',action='store_true',help='also create a labeled Blender playback scene with a short opening preview')
    p.add_argument('--direct',action='store_true',help='compare the unadjusted body transfer without floor, torso, twist or arm corrections')
    p.add_argument('--fixed-weights',action='store_true',help='reuse original garment weights without testing alternate weights against this motion set')
    p.add_argument('--raw-root',action='store_true',help='leave floor contact uncorrected for unadjusted motion comparisons')
    p.add_argument('--list',action='store_true',help='list local motion IDs')
    p.add_argument('--bank',choices=('all','studio','cmu'),default='all')
    p.add_argument('--clips',nargs='+',metavar='ID',help='motion IDs, for example 02_01 13_12')
    p.add_argument('--runs',type=Path,default=ROOT/'Runs')
    p.set_defaults(timeline=None,profile='auto',body_only=True,editable=False,keep=False,no_clearance=False)
    args=p.parse_args()
    if not args.clips:
        available = args.bank != 'studio' and setup_cmu.ready()
        if args.bank == 'cmu' and not available:
            print('Install the 20 optional recordings first with Setup CMU.cmd.', file=sys.stderr)
            return 1
        if args.bank != 'cmu' and not KIMODO:
            print('Restore Motion/studio-r12.bin from the Windows package.', file=sys.stderr)
            return 1
        args.clips = [] if args.bank == 'cmu' else list(KIMODO)
        if available:
            args.clips.extend(CATALOG)
        elif args.bank == 'all' and LIB.is_dir():
            print('Incomplete CMU bank. Using the 137 Studio actions. Run Setup CMU.cmd to repair it.', file=sys.stderr)
    if args.list:
        for label in args.clips:
            row=(KIMODO if label in KIMODO else CATALOG).get(label)
            if row:print('  '+label+'  '+row['title'])
        return 0
    try:selection(args.clips)
    except (OSError,ValueError) as e:
        print(e,file=sys.stderr)
        return 1
    if not args.sources:
        chosen=choose_source('Mortal Works  /  Select Body.glb or a human character for motion tests')
        if not chosen:return 0
        args.sources=[chosen]
    failures=0
    for source_path in args.sources:
        try:playback(source_path,args)
        except (AssertionError,OSError,ValueError,RuntimeError,KeyError,IndexError) as e:
            print('Could not prepare '+source_path.name+': '+(str(e) or 'Invalid calibration.'),file=sys.stderr)
            failures+=1
    return int(failures>0)

if __name__=='__main__':sys.exit(main())
