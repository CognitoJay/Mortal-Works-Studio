"""Open one saved take in the local, unmodified Mortal Works Studio pack.

The Face executable can host the verified Studio pack directly. Each review
runs with its own profile, workspace and job history beside the current take.
"""
import os,subprocess,time,shutil,wave
from pathlib import Path
from studio_link import locate
from face_sdk import sha,Asset
from jobs import load_project,read,atomic_json,take_folder,export_pose

HERE=Path(__file__).resolve().parent
PIN='29f04dda0c3238c8a61000126c4e0d15803c329637beb66571a067d36741b61e'

def executable():
    override=os.environ.get('MW_GODOT','').strip().strip('"')
    options=[override] if override else [
        shutil.which('godot4.exe'),shutil.which('godot.exe')]
    for entry in options:
        if not entry:continue
        candidate=Path(entry).expanduser()
        if not candidate.is_absolute() or str(candidate).startswith(('//','\\')):continue
        app=candidate.resolve()
        if not app.is_file() or app.suffix.lower()!='.exe' or str(app).startswith(('//','\\')):continue
        if not override and not app.name.lower().startswith('godot'):continue
        try:
            check=subprocess.run([str(app),'--version'],capture_output=True,timeout=12,
                       stdin=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if check.returncode==0 and check.stdout.strip().startswith(b'4.7.'):return app
        except (subprocess.TimeoutExpired,OSError):continue
    raise ValueError('This shortcut needs the Godot 4.7 editor executable. Set MW_GODOT to its local path, or open the exported GLB in Studio and play the take in Face for audio.')

def pack():
    root,runtime,worker=locate()
    studio=(root/'Build/Mortal-Works.exe').resolve()
    if not studio.is_file() or not studio.is_relative_to(root):
        raise ValueError('Studio is missing Build/Mortal-Works.exe. Use the complete Windows installation.')
    digest=sha(studio)
    if digest!=PIN:
        # Accept the separately packaged public R12 layout when its published
        # release index and installed executable agree.
        manifest=root/'Checksums.sha256'
        if not manifest.is_file() or sha(manifest)!='c73c2db860d5e1162fcbb3ea7d163b765a84205da776efa99ce66c4e0f1fbefc':
            raise ValueError('The Studio shortcut targets release R12. Use Files and open the GLB directly with your installed version.')
        items=[r.split(None,1) for r in manifest.read_text('utf-8-sig').splitlines() if r.strip()]
        if not any(h==digest and n.strip().replace(chr(92),'/')=='Build/Mortal-Works.exe' for h,n in items):
            raise ValueError('The installed Studio player differs from its release manifest.')
    return root,studio,digest

def prepare(request,progress,lab=None):
    progress(4,'Checking the installed Studio player')
    root,studio,pack_sha=pack()
    bundled=HERE.parent/'Mortal Works Face.exe'
    native=bundled.is_file() and os.environ.get('MW_FACE_USE_EDITOR')!='1'
    blacksite=bool(request.get('blacksite'))
    if blacksite and (not native or pack_sha!=PIN):
        raise ValueError('Blacksite needs the packaged Face player with the local Studio R12 installation.')
    app=bundled if native else executable()
    path,p,rig=load_project(request['project'])
    if not p.get('studio',{}).get('controls'):
        raise ValueError('This file needs the Studio control set. Fit a fresh copy of the original character first.')
    scene=request.get('as_pose',False)
    name='' if scene else request.get('clip') or p.get('selected','')
    if name and name not in p.get('sequences',{}):raise ValueError('Save your speech changes before opening this take in Studio.')
    audio=''
    if name and p.get('timing') and p.get('audio'):
        timing=read(path.parent/p['timing'])
        if name==timing['clip']:
            wav=(path.parent/p['audio']).resolve()
            if not wav.is_file() or wav.suffix.lower()!='.wav' or sha(wav)!=p.get('audio_sha256'):
                raise ValueError('The linked preview WAV is missing or has changed. Re-export the dialogue with its recording.')
            with wave.open(str(wav)) as sound:
                length=sound.getnframes()/sound.getframerate()
                if abs(length-float(timing['duration']))>.021:raise ValueError('Preview audio and dialogue have different durations.')
            audio=str(wav)
    progress(15,'Preparing an isolated Studio workspace')
    if path.is_relative_to(root):raise ValueError('First make a copy of the Face project outside the Studio installation.')
    if lab is None:
        folder=take_folder(path,'Studio')
        probe=None
    else:
        folder,probe=lab
        if not folder.resolve().is_relative_to(HERE.parent/'QA/Scratch') or probe.resolve().parent!=HERE.parent/'QA':
            raise ValueError('Use a private test folder.')
        folder.mkdir(parents=True)
    if scene:
        original=rig
        rig=folder/'Pose.glb'
        export_pose(original,request.get('values',p.get('values',{})),rig,request.get('composed',False),request.get('studio_values'))
    scratch=folder/'Profile'
    temp=scratch/'Temp'
    temp.mkdir(parents=True)
    work=folder/'Jobs';work.mkdir()
    asset=Asset(rig,True)
    meta=asset.doc['extras']['mortalWorksFace']
    src=meta.get('source_face',{})
    plain=False
    if 'mesh' in src:
        primary=asset.primitive(src['mesh'],src.get('primitive',0))
        plain='material' not in primary and 'COLOR_0' not in primary.get('attributes',{})
    features=p['guides']['features']
    frame=p['guides']['frame']
    portrait=dict(frame=frame,profile=p['profile'],mouth=features['mouth'],nose=features['nose'],
                  eye=features.get('eyes',{}),plain=plain,head=p.get('gesture',{}).get('name',''))
    data=dict(version=1,blacksite=blacksite,project=str(path),root=str(root),source=str(rig),rig_sha256=sha(rig),
           project_sha256=p['rig_sha256'],voice=audio,voice_sha256=p.get('audio_sha256','') if audio else '',
           name=name,face=not request.get('whole',False),pack_sha256=pack_sha,
           posed=bool(scene),engine=str(app),portrait=portrait)
    atomic_json(folder/'Link.json',data)
    py=root/'Runtime/pythonw.exe'
    env=dict(os.environ,MW_PY=str(py),MW_STUDIO_ROOT=str(root),MW_FACE_REVIEW=str(folder),
         APPDATA=str(scratch),LOCALAPPDATA=str(scratch),TEMP=str(temp),TMP=str(temp),
         PYTHONDONTWRITEBYTECODE='1',NUMBA_CACHE_DIR=str(scratch/'Cache'))
    adapter=HERE/'studio_preview.gd'
    args=[str(app)]
    if not native:args.extend(['--main-pack',str(studio)])
    args.extend(['--rendering-method','gl_compatibility','--log-file',str(folder/'Studio.log')])
    if native and not probe:
        args.extend(['--resolution','1360x765'])
    if probe:
        env.update(MW_FACE_ADAPTER=str(HERE.parent/'Desk/studio_playback.gd'))
        args.extend(['--position','-3400,-3400','--audio-driver','Dummy','--resolution','1440x900','--quit-after','8000'])
    if native:
        args.extend(['--','--linked-studio'])
        if probe:args.append('--check-link')
    else:args.extend(['--script',str(probe or adapter)])
    return args,env,folder,data

def launch(request,progress=lambda at,msg:None,lab=None):
    args,env,folder,data=prepare(request,progress,lab)
    ready=folder/'Ready.json'
    progress(22,'Opening Mortal Works Studio')
    start=time.monotonic()
    startup=None
    if os.name=='nt' and lab:
        startup=subprocess.STARTUPINFO()
        startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow=subprocess.SW_HIDE
    with (folder/'Console.log').open('wb') as stdout:
        child=subprocess.Popen(args,env=env,cwd=folder,stdout=stdout,stderr=subprocess.STDOUT,
              stdin=subprocess.DEVNULL,startupinfo=startup)
    previous=-1
    while True:
        elapsed=time.monotonic()-start
        if ready.exists():
            try:result=read(ready,128*1024)
            except (OSError,ValueError):result={}
            if result:
                if not result.get('ok'):raise ValueError(str(result.get('message','Studio could not load this take.')))
                if result.get('rig_sha256')!=data['rig_sha256'] or result.get('clip')!=data['name']:
                    raise ValueError('Studio reopened a different character or clip.')
                if lab is not None:
                    if child.wait(timeout=155)!=0:raise ValueError('Studio playback check failed. See '+str(folder/'Studio.log'))
                    return read(folder/'Lab.json')
                return dict(studio=str(folder),pid=child.pid,voice=bool(data['voice']),project=request['project'],
                       rig_sha256=data['rig_sha256'],project_sha256=data['project_sha256'],
                       message='Studio is ready. Use Save in Studio to bring a pose back here.')
        if child.poll() is not None or elapsed>140.:
            raise ValueError('Studio did not finish opening the take. Check '+str(folder/'Studio.log'))
        if int(elapsed)!=previous:
            previous=int(elapsed)
            progress(min(93,35+int(elapsed*3.)),'Opening the character in the Studio editor')
        time.sleep(.12)

def receive(project,folder):
    """Import only an explicit Studio save made for this exact neutral rig."""
    from jobs import import_pose
    folder=Path(folder).resolve()
    meta=read(folder/'Link.json',1024*1024)
    packet=read(folder/'Return.json',1024*1024)
    path,p,rig=load_project(project)
    if meta.get('project_sha256')!=p['rig_sha256'] or packet.get('project_sha256')!=p['rig_sha256']:
        raise ValueError('This Studio session belongs to a different character or take.')
    if packet.get('rig_sha256')!=meta.get('rig_sha256'):
        raise ValueError('The model changed in Studio. Open its matching project before importing this pose.')
    raw=packet['file']
    if not isinstance(raw,str) or raw.replace(chr(92),'/').startswith('//'):
        raise ValueError('The Studio pose must be local.')
    pose=Path(raw).resolve()
    if not pose.is_relative_to(folder/'Jobs') or pose.suffix.lower()!='.json' or sha(pose)!=packet['sha256']:
        raise ValueError('The saved pose changed. Save the expression again in Studio.')
    posed=folder/'Pose.glb' if meta.get('posed') else None
    return import_pose(path,pose,posted=posed)
