"""Local jobs, deterministic pose export, and non-destructive dialogue takes."""
import os,re,sys,json,subprocess,hashlib,shutil,time,traceback,uuid,math
from pathlib import Path
from datetime import datetime
from copy import deepcopy

ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/'Cache'
TEMP=CACHE/'Temp'
RUNS=ROOT/'Runs'
if os.environ.get('NX_TEST')=='yes' and os.environ.get('MW_NEXUS_RUNS'):
    lab=(ROOT.parent/'Blacksite/QA/Lab').resolve()
    trial=Path(os.environ['MW_NEXUS_RUNS']).resolve()
    if lab in trial.parents:RUNS=trial/'Face'

def setup():
    for path in (CACHE,TEMP,RUNS,TEMP/'profile'):path.mkdir(exist_ok=True,parents=True)
    os.environ.update(TEMP=str(TEMP),TMP=str(TEMP),NUMBA_CACHE_DIR=str(CACHE),
                      OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='2',PYTHONDONTWRITEBYTECODE='1',
                      BLENDER_USER_CONFIG=str(TEMP/'blender'),BLENDER_USER_EXTENSIONS=str(TEMP/'extensions'),
                      APPDATA=str(TEMP/'profile'),LOCALAPPDATA=str(TEMP/'profile'))
setup()
from face_sdk import Asset,write_json,sha
import performance
from export_face import add_clip,control_names
from portable_pose import portable_base,restore_authoring

def stamp():
    return datetime.now().strftime('%Y%m%d-%H%M%S-')+uuid.uuid4().hex[:6]

def clean(value):
    name=re.sub(r'[\x00-\x1f<>:"/\\|?*]', '_',value).strip(' .')[:52]
    return name or 'Character'

def fresh(name,base=None):
    folder=(Path(base) if base else RUNS)/(clean(name)+' '+stamp())
    folder.mkdir(parents=True)
    return folder

def read(path,limit=128*1024*1024):
    path=Path(path)
    if not path.is_file():raise ValueError("File not found: "+str(path))
    if path.stat().st_size>limit:raise ValueError('The project or timeline is too large.')
    return json.loads(path.read_text(encoding='utf-8-sig'))

def atomic_json(path,data):
    tmp=path.with_name(path.name+'.tmp-'+uuid.uuid4().hex)
    try:
        write_json(tmp,data)
        # A desktop poll can briefly hold a Windows read handle on the old file.
        for i in range(10):
            try:
                os.replace(tmp,path)
                return
            except PermissionError:
                if i==9:raise
                time.sleep(.012*(i+1))
    finally:
        if tmp.is_file():tmp.unlink(missing_ok=True)

def blender():
    override=os.environ.get('MW_BLENDER','').strip().strip('"')
    if override:
        if not Path(override).is_file():raise ValueError('MW_BLENDER should point to the installed blender.exe.')
        return Path(override).resolve()
    base=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Blender Foundation'
    def version(path):return tuple(int(v) for v in re.findall(r'\d+',path.parent.name))
    options=[shutil.which('blender'),*sorted(base.glob('Blender */blender.exe'),key=version,reverse=True)]
    for path in options:
        if path and Path(path).is_file():return Path(path).resolve()
    raise ValueError('Blender was not found. Set MW_BLENDER to blender.exe or use an embedded GLB.')

def blender_job(script,args,log,limit=900):
    # An isolated offline process. No embedded scripts, user add-ons or read/write back to the input.
    cmd=[str(blender()),'--background','--factory-startup','--disable-autoexec','--offline-mode',
         '--threads','6','--python-exit-code','21','--python',str(ROOT/'Engine'/script),'--',*map(str,args)]
    with log.open('wb') as sink:
        result=subprocess.run(cmd,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=sink,stderr=subprocess.STDOUT,
                              timeout=limit,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode:
        notes=log.read_text(encoding='utf8',errors='replace').splitlines()
        detail=next((s for s in reversed(notes) if 'Error:' in s or 'Exception:' in s),'See '+str(log))
        raise ValueError('Blender could not finish. '+detail[:400])

def intake(src,out,progress,scene=''):
    if scene and src.suffix.lower()!='.blend':raise ValueError('Scene selection requires a Blender file.')
    if src.suffix.lower() in ('.glb','.vrm'):return src
    if src.suffix.lower() not in ('.fbx','.blend','.obj','.ply','.stl','.gltf'):
        raise ValueError('Choose a GLB, glTF, VRM, FBX, BLEND, OBJ, PLY or STL file.')
    progress(3,'Preparing the rest mesh in Blender')
    dest=out/'Rest.glb'
    blender_job('convert.py',[src,dest]+([str(scene)] if scene else []),out/'Conversion.log')
    return dest

def fit(source,profile='auto',keep=False,forward='auto',up='auto',guides=None,out=None,
        progress=lambda at,text:None,detector=None,scene='',studio_body=False,eye_finish=None,iris=None):
    from builder import rig
    src=Path(source).resolve()
    if not src.is_file():raise ValueError('Choose a character file on disk.')
    from reopen import fitted,adjacent,recover
    resume=fitted(src)
    if resume and not out:
        link=adjacent(src)
        if link:return link
    folder=Path(out).resolve() if out else fresh(src.stem)
    folder.mkdir(exist_ok=True,parents=True)
    if any(folder.iterdir()):raise ValueError('Use an empty output folder to protect your other fits.')
    original=sha(src)
    try:
        if resume:return recover(src,folder,progress)
        rest=intake(src,folder,progress,scene)
        glb=rest
        studio=None
        facial_progress=progress
        if studio_body:
            from studio_link import body
            glb,studio=body(rest,folder,profile,keep,src.stem,progress)
            facial_progress=lambda at,text:progress(36+round(.64*at),text)
        report=rig(glb,folder,keep,profile,guides,forward,up,facial_progress,detector,eye_finish,iris)
        if original!=sha(src):raise RuntimeError('The original file changed while the job was running.')
        project=folder/'Face.mwface'
        metadata=read(project)
        metadata.update(original=str(src),original_sha256=original)
        if glb!=src:metadata['source']=relative(glb,folder)
        if studio:
            report['studio_body']=studio
            metadata['studio_body']={k:studio[k] for k in ('action','joints','body_sha256')}
            report['notes'].extend(studio.get('notes',[]))
            if studio.get('status'):report['notes'].append(studio['status'])
        atomic_json(project,metadata)
        if rest!=src:
            report['conversion']=read(rest.with_suffix('.intake.json'))
            report['notes'].append('Blender converted visible meshes and supported actions on bound rigs. Procedural modifiers were excluded.')
        report.update(original_sha256=original,original_format=src.suffix.lower())
        atomic_json(folder/'Report.json',report)
        prefix=f"{studio['joints']} body joints • " if studio else ''
        return dict(project=str(project),file=str(folder/'Face.glb'),folder=str(folder),
                    message=prefix+f"{len(report['controls'])} controls • {len(report['clips'])} motion checks")
    except Exception:
        (folder/'Failure.log').write_text(traceback.format_exc(),encoding='utf8')
        raise

def load_project(path):
    path=Path(path).resolve()
    p=read(path)
    if p.get('version')!=1:raise ValueError('Unknown facial project version.')
    for key in ('rig','source','report','original','timing','audio','reference','guides_image'):
        if not p.get(key):continue
        value=p[key]
        if not isinstance(value,str) or value.replace(chr(92),'/').startswith('//') or ':' in value[2:]:
            raise ValueError('A project reference is not a local file.')
    rig=path.parent/p['rig']
    if rig.suffix.lower()!='.glb' or not rig.is_file():
        raise ValueError('The GLB linked to this project is missing or has changed.')
    asset=Asset(rig,readonly=True)
    if asset.source_sha!=p.get('rig_sha256'):raise ValueError('The GLB linked to this project is missing or has changed.')
    from corrections import validate
    validate(p,asset)
    # Recompute from the validated GLB so older projects acquire gestures
    # and stale node lists cannot steer a different body.
    from head_motion import plan
    p['gesture']=plan(asset) or {}
    from pose_io import studio_info,panel
    p['studio']=studio_info(asset.doc['extras']['mortalWorksFace'])
    if p.get('studio_values'):
        p['studio_values']=panel(p['studio_values'],p['studio'],p['controls'],p.get('bindings'))
    p['values']=performance.checked(p.get('values',{}),p['controls'])
    return path,p,rig.resolve()

def refit(project,features,progress):
    path,p,rig=load_project(project)
    if p.get('detached'):raise ValueError('Refit using the original character or its original facial project.')
    guide=deepcopy(p['guides'])
    from corrections import adjust
    guide['features']=adjust(guide['features'],features)
    src=(path.parent/p['source']).resolve()
    if not src.is_file() or sha(src)!=guide['source_sha256']:raise ValueError('The source mesh for these guides has changed.')
    has_take=bool(p.get('timing'))
    result=fit(src,p['profile'],p['keep_topology'],guides=guide,
               progress=(lambda n,t:progress(round(.67*n),t)) if has_take else progress)
    path2=Path(result['project'])
    project2=read(path2)
    if p.get('original') and p.get('original_sha256'):
        project2.update(original=str((path.parent/p['original']).resolve()),original_sha256=p['original_sha256'])
        report=read(path2.parent/'Report.json')
        report.update(original_sha256=p['original_sha256'],original_format=Path(p['original']).suffix.lower())
        old=path.parent/p['report']
        if old.is_file() and old.name=='Report.json':
            prior=read(old)
            if 'studio_body' in prior:
                report['studio_body']=prior['studio_body']
                project2['studio_body']=p.get('studio_body',{})
            if prior.get('conversion'):
                report['conversion']=prior['conversion']
                report['notes'].append('This refit uses the saved rest conversion from the original character.')
        atomic_json(path2.parent/'Report.json',report)
    project2['values']={k:p['values'].get(k,0.) for k in project2['controls']}
    project2['mixed_pose']=p.get('mixed_pose',False)
    if p.get('studio_values'):
        from pose_io import decode
        project2.update(decode(p['studio_values'],project2))
    atomic_json(path2,project2)
    if has_take:
        try:
            return reuse_take(path2,path,{},lambda n,t:progress(67+round(.33*n),t),refit=True)
        except (ValueError,OSError) as e:
            result['warning']='The new fit is ready. The earlier take could not be replayed. '+str(e)
    return result

def serialize(a,path):
    if path.exists():raise ValueError('Choose a new export path.')
    part=path.with_suffix('.partial')
    a.save(part)
    check=Asset(part)
    if a.doc!=check.doc or a.blob!=check.blob:raise RuntimeError('The GLB did not round-trip exactly.')
    digest=check.source_sha
    del check
    os.replace(part,path)
    return digest

def relative(path,folder):
    try:return os.path.relpath(path,folder)
    except ValueError:return str(path)

def link_project(p,origin,out):
    data=deepcopy(p)
    for key in ('rig','report','source','audio','timing','reference','guides_image'):
        if data.get(key):data[key]=relative((origin/data[key]).resolve(),out)
    if 'reference' not in data:data['reference']=relative(origin/'Reference.png',out)
    if 'guides_image' not in data:data['guides_image']=relative(origin/'Guides.png',out)
    return data

def take_folder(path,name):
    # Keep alternate takes as siblings, including edits made after a reopen.
    folder=path.parent
    if folder.parent.name=='Takes' and (folder.parent.parent/'Face.mwface').is_file():
        return fresh(name,folder.parent)
    return fresh(name,folder/'Takes')

def import_pose(project,file,posted=None):
    from pose_io import decode
    path,p,rig=load_project(project)
    record=read(file,2*1024*1024)
    digest=p['rig_sha256']
    if isinstance(record,dict) and record.get('export_sha256',digest)!=digest:
        # A Studio JSON may address the exact posed GLB the user opened.
        # Verify the exported file AND its restored neutral base against
        # this project. A matching file name alone is insufficient.
        candidates=[posted] if posted is not None else []
        if p.get('detached'):candidates.append(path.parent/p['source'])
        if path.name.lower()=='pose.mwface':candidates.append(path.with_suffix('.glb'))
        for candidate in candidates:
            if not candidate.is_file() or candidate.suffix.lower()!='.glb':continue
            other=Asset(candidate)
            if other.source_sha!=record['export_sha256']:continue
            restore_authoring(other)
            meta=other.doc['extras']['mortalWorksFace']
            meta.pop('savedPose',None)
            if meta.get('compactControls'):meta['controls']=meta.pop('compactControls')
            neutral=Asset(rig,True)
            if other.doc==neutral.doc and other.blob==neutral.blob:
                digest=other.source_sha
                break
    pose=decode(record,p,digest)
    return dict(pose,message='Studio pose loaded' if pose['studio_values'] else 'Facial pose loaded')

def save(project,values,pose=True,composed=False,studio=None):
    path,p,rig=load_project(project)
    p['values']=performance.checked(values,p['controls'])
    p['mixed_pose']=bool(composed)
    p.pop('studio_values',None)
    if studio:
        from pose_io import decode
        p.update(decode(studio,p))
    out=take_folder(path,'Pose' if pose else 'Session')
    record=link_project(p,path.parent,out)
    project_out=out/'Pose.mwface'
    atomic_json(project_out,record)
    if not pose:return dict(project=str(project_out),folder=str(out),file=str(project_out),message='Session saved')
    result=export_pose(rig,p['values'],out/'Pose.glb',composed,p.get('studio_values'))
    write_json(out/'Pose.json',dict(version=1,export_sha256=p['rig_sha256'],controls=p.get('studio_values') or p['values'],
                                  mixed_pose=bool(composed),pose_sha256=result))
    # The editable JSON targets the neutral Face project. A Studio pose
    # targets the actual delivered GLB and its physical slider names.
    target=Asset(out/'Pose.glb',True).doc['extras']['mortalWorksFace']
    if target.get('channels'):
        write_json(out/'Studio.json',dict(version=1,export_sha256=result,controls=target['savedPose']['requested']))
    return dict(project=str(project_out),folder=str(out),file=str(out/'Pose.glb'),message='Editable pose exported')

def export_pose(rig,values,dest,composed=False,studio=None):
    a=Asset(rig)
    meta=a.doc['extras']['mortalWorksFace']
    if studio:
        from pose_io import physical,compose
        requested=physical(studio,meta)
        applied=compose(requested)
        if any(applied.values()):portable_base(a,applied)
        meta['savedPose']=dict(requested=requested,applied=applied)
        return serialize(a,dest)
    requested=performance.checked(values,meta.get('channels',meta['controls']))
    applied=requested if composed else performance.composed(requested)
    bindings=a.doc['extras']['mortalWorksFace'].get('bindings',{})
    physical={bindings.get(k,k):v for k,v in applied.items() if v}
    if meta.get('channels'):
        # Studio drives physical morph names. Retain its normal panel and
        # expose only the extra channels this particular frame needs.
        meta['compactControls']=list(meta['controls'])
        meta['controls']=list(dict.fromkeys([*meta['controls'],*physical]))
        if physical:portable_base(a,physical)
        live={name:physical.get(name,0.) for name in meta['controls']}
        meta['savedPose']=dict(requested=live,applied=live,faceChannels=requested,faceMixed=bool(composed))
    else:
        if physical:portable_base(a,physical)
        meta['savedPose']=dict(requested=requested,applied=applied)
    return serialize(a,dest)

def reuse_take(project,reference,options,progress=lambda at,text:None,refit=False):
    """Rebuild speech on the destination's controls, never copy its source skeleton."""
    from acting_motion import catalog
    path,p,rig=load_project(project)
    source,old,_=load_project(reference)
    if not old.get('timing'):raise ValueError('Choose a saved dialogue project with an editable timeline.')
    original=read(source.parent/old['timing'])
    if not original.get('visemes'):raise ValueError('The saved dialogue has no sound markers.')
    fields=dict(options,replacement=original['visemes'])
    fields.setdefault('editable_values',p['values'])
    fields.setdefault('editable_mixed',p.get('mixed_pose',False))
    fields.setdefault('studio_values',p.get('studio_values',{}))
    if (fields.get('style') or original.get('style'))=='pose' and 'base' not in fields:
        # Pose offsets are in the destination's coordinate system.
        base=original.get('base') if refit else fields['editable_values']
        fields['base']={k:v for k,v in (base or {}).items() if k in p['controls']}
    notice=''
    action=original.get('motion',{}).get('action')
    if original.get('motion',{}).get('mode')=='gesture' and 'motion' not in fields:
        from head_motion import GESTURE,plan
        if p.get('gesture') or plan(Asset(rig,True)):fields['motion']=GESTURE
        else:
            fields['motion']=''
            notice=' • This character needs a head joint for gestures. Face only.'
    if action and 'motion' not in fields:
        match=next((d for d in catalog(Asset(rig,True)) if d['name']==action),None)
        if match is None:
            fields['motion']=''
            notice=' • Body action unavailable on this rig. Face only.'
        elif not match.get('loop') and original['motion'].get('mode')=='cycle':
            fields['motion_mode']='fit'
            notice=' • Body action fitted once to avoid a jump.'
    take=speech_take(path,fields,progress,reference=(source,old,original))
    take.update(dialogue=True,message=('Refitted with ' if refit else 'Reused ')+take['message']+notice)
    return take

def speech_take(project,options,progress=lambda at,text:None,reference=None):
    import speech
    path,p,rig=load_project(project)
    out=take_folder(path,'Dialogue')
    wav=options.get('wav','')
    cues=options.get('cues')
    if isinstance(cues,str) and cues:
        from cue_sheet import load
        cues=load(cues)
    if not cues:cues=None
    text=options.get('text','')
    reading=None
    if options.get('voice'):
        if wav or cues or 'replacement' in options:
            raise ValueError('Use either an installed voice with plain text or an existing recording and timing.')
        import local_voice
        progress(8,'Reading the line with the selected Windows voice')
        wav=out/'Preview.wav'
        reading=local_voice.record(text,wav,options['voice'],options.get('voice_rate',0))
    progress(21,'Aligning speech on this computer')
    original={}
    if 'replacement' in options:
        if reference:
            prior_path,prior_project,original=reference
        else:
            if 'timing' not in p:raise ValueError('A dialogue take is needed to edit sounds.')
            prior_path,prior_project=path,p
            original=read(path.parent/p['timing'])
        cues=speech.replacement(original,options['replacement'])
        wav=None
        if prior_project.get('audio'):
            voice=prior_path.parent/prior_project['audio']
            if voice.name!='Preview.wav' or not voice.is_file():raise ValueError('The original preview audio is missing.')
            if prior_project.get('audio_sha256') and sha(voice)!=prior_project['audio_sha256']:raise ValueError('The preview recording changed.')
            shutil.copyfile(voice,out/'Preview.wav')
    strength=float(options.get('strength',original.get('strength',1.)))
    style=options.get('style',original.get('style','natural'))
    fps=int(options.get('fps',original.get('fps',30)))
    base=options.get('base',original.get('base') or p['values']) if style=='pose' else None
    result=speech.process(p['controls'],text,wav,cues,None if reading else out/'Preview.wav',reading=reading,speed=float(options.get('speed',1.)),
                          strength=strength,style=style,base=base,fps=fps,previous=original,flow=float(options.get('flow',original.get('flow',1.))))
    if 'replacement' in options:
        result['timing']['method']=original['method'] if reference else 'Edited dialogue'
    progress(64,'Blending consonants and vowels')
    a=Asset(rig)
    active={}
    for ni,node in enumerate(a.doc['nodes']):
        if 'mesh' not in node:continue
        labels=control_names(a.doc['meshes'][node['mesh']],p.get('bindings',{}))
        names=[k for k in labels if k in p['controls']]
        if names:active[ni]=(labels,names)
    title=add_clip(a,active,'MW • Dialogue',result['frames'])
    if not title:raise ValueError('No supported speech controls are present on this rig.')
    from acting_motion import combine
    prior=original.get('motion') or {}
    import head_motion
    action=options.get('motion',head_motion.GESTURE if prior.get('mode')=='gesture' else prior.get('action',''))
    if action==head_motion.GESTURE:
        motion=head_motion.add(a,title,result,p['profile'])
    else:
        motion=combine(a,title,action,result['timing']['duration'],
                   options.get('motion_mode','fit' if prior.get('mode')=='gesture' else prior.get('mode','fit')))
    if motion:
        build=a.doc.get('extras',{}).get('mortalWorksFaceBuild',{})
        if build.get('features',{}).get('evidence',{}).get('screens'):
            from wear import follow
            plan=head_motion.plan(a) or {}
            if plan.get('wear'):
                tracks=follow(a,title,plan['wear'],result['timing']['duration'])
                if tracks:
                    motion['wearable_tracks']=tracks
                    motion['transform_tracks']+=tracks
                p['gesture']=plan
        result['timing']['motion']=motion
    # The GLB contains animation only. Text, recording and transcript stay in the local take.
    a.doc['extras']['mortalWorksFace']['clipNames'].append(title)
    progress(83,'Checking the dialogue export')
    digest=serialize(a,out/'Dialogue.glb')
    record=link_project(p,path.parent,out)
    record['sequences'][title]=result['frames']
    record.update(rig='Dialogue.glb',rig_sha256=digest,timing='Timing.json',selected=title)
    if motion:record.setdefault('motions',{})[title]=motion
    if action==head_motion.GESTURE and not record.get('gesture'):
        record['gesture']=head_motion.plan(a)
    if (out/'Preview.wav').exists():
        record['audio']='Preview.wav'
        record['audio_sha256']=sha(out/'Preview.wav')
    else:
        record.pop('audio',None)
        record.pop('audio_sha256',None)
    record.pop('mixed_pose',None)
    record.pop('studio_values',None)
    record['values']={k:0. for k in p['controls']}
    if 'editable_values' in options:
        record['values']=performance.checked(options['editable_values'],p['controls'])
        record['mixed_pose']=bool(options.get('editable_mixed',False))
        if options.get('studio_values'):
            from pose_io import decode
            record.update(decode(options['studio_values'],p))
    if 'actions' not in record:
        from acting_motion import catalog
        record['actions']=catalog(a)
    write_json(out/'Timing.json',dict(result['timing'],visemes=result['visemes'],clip=title,strength=strength))
    write_json(out/'Dialogue.mwface',record)
    return dict(project=str(out/'Dialogue.mwface'),folder=str(out),file=str(out/'Dialogue.glb'),
                message=f"{len(result['visemes'])} cues • {result['timing']['method']}")

def board(project,values=None,progress=lambda at,text:None,studio=None):
    path,p,rig=load_project(project)
    out=take_folder(path,'Blender')
    progress(17,'Preparing poses and sound controls')
    weights=performance.checked(p['values'] if values is None else values,p['controls'])
    if not (p.get('mixed_pose') and p['values']==weights):weights=performance.composed(weights)
    document=dict(rig=str(rig),controls=p['controls'],values=weights,frame=p['guides']['frame'],bindings=p.get('bindings',{}),
                  library={k:performance.composed(v) for k,v in p['presets'].items()},sounds=performance.SPEECH)
    if studio is None and values is None:studio=p.get('studio_values')
    if studio:
        from pose_io import compose,panel
        compact=p['studio']['controls']
        document.update(controls=[*p['controls'],*compact],values=compose(panel(studio,p['studio'],p['controls'],p.get('bindings'))))
    if p.get('timing') and p.get('selected'):
        source=read(path.parent/p['timing'])
        document.update(selected=p['selected'],cues=source['visemes'])
        if p.get('audio') and (path.parent/p['audio']).is_file():
            voice=(path.parent/p['audio']).resolve()
            if voice.suffix.lower()!='.wav':raise ValueError('Expected local preview WAV.')
            if p.get('audio_sha256') and sha(voice)!=p['audio_sha256']:raise ValueError('The dialogue audio changed.')
            document['voice']=str(voice)
    write_json(out/'Board.input.json',document)
    progress(40,'Building the 3D control board in Blender')
    blender_job('blender_board.py',[out/'Board.input.json'],out/'Blender.log')
    progress(94,'Checking the saved control scene')
    result=out/'Character.blend'
    if not result.is_file() or result.stat().st_size<1024:raise ValueError('The Blender scene was not created.')
    report=read(out/'Board.json')
    report['sha256']=sha(result)
    atomic_json(out/'Board.json',report)
    return dict(project=str(path),folder=str(out),file=str(result),
        message=f"Blender scene saved • {report['handles']} handles • {report['speech']} speech shapes")

def test_line(project,options,progress):
    """Produce an editable, local sound check for a newly fitted character."""
    line='Do you see those three blue lights? Wave back. Perfect!'
    options=dict(options,text=line)
    voice=options.pop('voice','') or 'default'
    import local_voice
    try:available=local_voice.voices()
    except (OSError,ValueError):available=[]
    if available:
        take=speech_take(project,dict(options,voice=available[0]['name'] if voice=='default' else voice),progress)
    else:
        take=speech_take(project,options,progress)
        take['message']='Silent test • No English desktop voice available'
    return dict(take,dialogue=True,play_example=True)

def execute(r,progress):
    mode=r.get('mode','fit')
    if mode=='studio':
        from studio_player import launch
        return launch(r,progress)
    if mode=='receive':
        from studio_player import receive
        return receive(r['project'],r['studio'])
    if mode=='voices':
        import local_voice
        return dict(voices=local_voice.voices(),message='Local Windows voices')
    if mode in ('open','fit') and r.get('pose_file'):
        task=dict(r)
        companion=task.pop('pose_file')
        dialogue=task.pop('dialogue',None)
        source=execute(task,lambda amount,detail:progress(round(.6*amount),detail))
        try:
            pose=import_pose(source['project'],companion)
        except (ValueError,OSError) as exc:
            return dict(source,warning='Check the pose file. '+str(exc))
        if dialogue:
            # The paired pose supplies the editable expression. Use the
            # same optional pose layer as an explicit in-editor recording.
            options=dict(dialogue,base=pose['values'],editable_values=pose['values'],editable_mixed=pose['mixed_pose'],
                         studio_values=pose['studio_values'],style=dialogue.get('style','pose'))
            try:
                take=speech_take(source['project'],options,lambda amount,detail:progress(60+round(.4*amount),detail))
                return dict(take,dialogue=True)
            except (ValueError,OSError) as exc:
                return dict(source,pose_override=pose,warning='Check the dialogue files. '+str(exc))
        return dict(source,pose_override=pose,message=pose['message'])
    if mode in ('open','fit') and r.get('dialogue'):
        task=dict(r)
        speech_request=task.pop('dialogue')
        source=execute(task,lambda amount,detail:progress(round(.68*amount),detail))
        try:
            take=speech_take(source['project'],speech_request,lambda amount,detail:progress(68+round(.32*amount),detail))
        except (ValueError,OSError) as exc:
            # A bad timing sheet should never hide a successful facial fit.
            return dict(source,warning='The rig is ready. Check your dialogue files. '+str(exc))
        return dict(take,dialogue=True)
    if mode=='draft':
        import speech
        original=r['timing']
        edits=speech.replacement(original,r['replacement'])
        controls=r['controls']
        if not 0<len(controls)<=512:raise ValueError('Expected a set of facial controls.')
        result=speech.process(controls,cues=edits,previous=original,style=r.get('style',original.get('style','natural')),
                        strength=float(r.get('strength',original.get('strength',1.))),fps=int(r.get('fps',original.get('fps',30))),
                        base=r.get('base'),flow=float(r.get('flow',original.get('flow',1.))))
        preview=dict(frames=result['frames'],serial=r['serial'],message='Preview updated')
        if r.get('motion')=='@speech' and r.get('gesture'):
            import head_motion
            keys=head_motion.performance(r['gesture'],result,r.get('profile','human'))
            preview['gesture']=dict(action='@speech',mode='draft',trace=keys.tolist())
        return preview
    if mode=='verify':
        from integrity import verify
        return verify(progress)
    if mode=='example':
        name=r.get('character','Aster')
        if name not in ('Aster','Moss','Nia'):raise ValueError('Choose one of the bundled characters.')
        folder=fresh(name,None if r.get('save_example') else TEMP)
        if not r.get('test_line'):return fit(ROOT/'Example'/(name+'.glb'),out=folder,progress=progress)
        source=fit(ROOT/'Example'/(name+'.glb'),out=folder,progress=lambda n,s:progress(round(.68*n),s))
        try:
            return test_line(source['project'],dict(style='warm',motion='@speech'),lambda n,s:progress(68+round(.32*n),s))
        except (ValueError,OSError) as exc:
            return dict(source,warning='The rig is ready. '+str(exc))
    if mode=='fit':
        sample=bool(r.get('test_line') and not r.get('dialogue') and not r.get('pose_file'))
        source=fit(r['source'],r.get('profile','auto'),r.get('keep',False),r.get('forward','auto'),
                   r.get('up','auto'),progress=(lambda n,s:progress(round(.68*n),s)) if sample else progress,
                   out=fresh(Path(r['source']).stem,TEMP) if r.get('temporary') else None,
                   scene=r.get('scene',''),studio_body=r.get('studio_body',False),
                   eye_finish=r.get('eye_finish'),iris=r.get('iris'))
        if not sample:return source
        try:
            options=dict(style='natural')
            if read(Path(source['project'])).get('gesture'):options['motion']='@speech'
            return test_line(source['project'],options,lambda n,s:progress(68+round(.32*n),s))
        except (ValueError,OSError) as exc:
            return dict(source,warning='The rig is ready. '+str(exc))
    if mode=='open':
        path,p,rig=load_project(r['project'])
        from acting_motion import catalog
        actions=p['actions'] if 'actions' in p else catalog(Asset(rig,True))
        return dict(project=str(path),folder=str(path.parent),file=str(rig),message='Session reopened',actions=actions,studio=p['studio'],gesture=p['gesture'])
    if mode=='read_pose':return import_pose(r['project'],r['file'])
    if mode=='refit':return refit(r['project'],r['features'],progress)
    if mode=='speech':
        if r.get('test_line'):return test_line(r['project'],r,progress)
        if r.get('reuse'):return reuse_take(r['project'],r['reuse'],r,progress)
        return speech_take(r['project'],r,progress)
    if mode=='blend':return board(r['project'],r.get('values'),progress,r.get('studio_values'))
    if mode in ('pose','save'):
        progress(36,'Saving controls and checking the pose')
        return save(r['project'],r['values'],pose=mode=='pose',composed=r.get('composed',False),studio=r.get('studio_values'))
    raise ValueError('Unknown facial job.')

def desktop_job(job,progress):
    # Godot can round the final decimal digit when reading JSON. Preserve
    # the exact Studio source for unchanged controls, even after undo.
    values=job.get('studio_values')
    if values:
        for key,text in job.get('studio_original',{}).items():
            if key in values and type(values[key]) in (int,float) and isinstance(text,str):
                original=float(text)
                if 0.<=original<=1. and abs(original-values[key])<=2e-15:values[key]=original
    result=execute(job,progress)
    if job['mode'] in ('fit','refit','open','speech','read_pose','receive','example'):
        source=result.get('pose_override') or result
        if not source.get('studio_values') and 'project' in result and 'pose_override' not in result:
            source=read(result['project'])
        result['studio_original']={name:repr(value) for name,value in source.get('studio_values',{}).items()}
    return result

def worker(request):
    request=Path(request).resolve()
    if not request.is_relative_to(CACHE.resolve()) or request.suffix.lower()!='.json':
        raise ValueError('Expected a local job request in Cache.')
    response=request.with_suffix('.result.json')
    def progress(at,text):atomic_json(response,dict(state='running',percent=min(at,99),message=text))
    try:
        progress(1,'Opening character')
        task=read(request)
        if task.get('mode')=='movie':
            from movie import render
            result=render(task,request,progress)
        else:result=desktop_job(task,progress)
        atomic_json(response,dict(result,state='done',percent=100))
        return 0
    except Exception as e:
        request.with_suffix('.log').write_text(traceback.format_exc(),encoding='utf8')
        atomic_json(response,dict(state='failed',percent=0,message=str(e) or 'Face fitting did not finish.'))
        return 1

if __name__=='__main__':sys.exit(worker(sys.argv[1]))
