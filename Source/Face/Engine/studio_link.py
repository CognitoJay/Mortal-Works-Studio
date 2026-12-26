"""Optional link to the installed Mortal Works Studio worker.

Studio runs as a separate local process. Its projects and app directory are
read-only inputs. The request, caches, response and body are owned by Face.
"""
import json,os,subprocess,time
from pathlib import Path
from face_sdk import Asset,sha,write_json

ROOT=Path(__file__).resolve().parents[1]

def locate():
    """Prefer an explicit installation, then the local or distributed R12 layout."""
    value=os.environ.get('MW_STUDIO_ROOT','').strip().strip('"')
    options=[Path(value).expanduser()] if value else [ROOT.parent/name for name in (
        'Mortal-Works-Studio','Mortal Works Studio','Mortal Works')]
    for candidate in options:
        if not candidate.is_absolute() or str(candidate).startswith(('//','\\\\')):
            raise ValueError('MW_STUDIO_ROOT must name a local Studio folder.')
        root=candidate.resolve()
        if str(root).startswith(('//','\\\\')):continue
        runtime=root/'Runtime/python.exe'
        worker=root/'Engine/studio_worker.py'
        paths=[runtime,worker,root/'Engine/face/pose.py']
        if not value:paths.append(root/'Checksums.sha256')
        if all(p.is_file() and p.resolve().is_relative_to(root) for p in paths):
            return root,runtime,worker
    raise ValueError('Studio was not found. Set MW_STUDIO_ROOT to the local Mortal Works Studio folder, or fit Face directly to an exported Body.glb.')

def snapshot(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def request(folder,payload,progress=lambda at,text:None,deadline=1200):
    root,runtime,worker=locate()
    folder=Path(folder).resolve()
    if folder.is_relative_to(root):raise ValueError('Choose a Face output folder outside Studio.')
    folder.mkdir(parents=True)
    version=sha(worker)
    write_json(folder/'request.json',payload)
    command=[str(runtime),'-B','-X','utf8',str(worker),str(folder)]
    began=time.monotonic()
    last=''
    with (folder/'Console.log').open('wb') as log:
        child=subprocess.Popen(command,cwd=folder,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            while True:
                try:
                    code=child.wait(timeout=.65)
                    break
                except subprocess.TimeoutExpired:
                    seconds=time.monotonic()-began
                    if seconds>deadline:
                        write_json(folder/'cancel.json',dict(reason='Time limit'))
                        try:child.wait(timeout=4.)
                        except subprocess.TimeoutExpired:child.terminate()
                        raise ValueError('The Studio job exceeded its time limit. Check the local worker log.')
                    try:line=str(snapshot(folder/'progress.json')['text'])
                    except (KeyError,ValueError,OSError):line=''
                    if line and line!=last:
                        progress(min(35,8+int(seconds*.8)),'Studio • '+line[:128])
                        last=line
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=15)
    response=folder/'response.json'
    if not response.is_file():
        raise ValueError('Studio did not return a result. Check '+str(folder/'Console.log'))
    result=snapshot(response)
    if code or not result.get('ok') or result.get('mode')!=payload['mode']:
        raise ValueError('Studio could not finish. '+result.get('reason','Check the worker log.')[:550])
    if sha(worker)!=version:raise ValueError('Studio changed during this job. Run the fit again after the update.')
    return result,version

def inspect_bound(glb):
    asset=Asset(glb,readonly=True)
    d=asset.doc
    assigned={obj['skin'] for obj in d.get('nodes',[]) if 'mesh' in obj and 'skin' in obj}
    bones=sum(len(skin['joints']) for i,skin in enumerate(d.get('skins',[])) if i in assigned)
    return bones,d.get('extras',{}).get('mortalWorksBody',{}),asset.source_sha

def body(glb,folder,profile,keep,label,progress):
    glb=Path(glb).resolve()
    joints,body_info,signature=inspect_bound(glb)
    if joints:
        progress(36,'Keeping the existing body and clothing weights')
        return glb,dict(action='preserved',joints=joints,body_sha256=signature,
                        status='Retained the existing Studio body' if body_info else 'Retained the existing skin')
    if glb.suffix.lower()!='.glb':
        raise ValueError('For a new Studio body use an embedded GLB, FBX or Blender character.')
    progress(6,'Fitting the body and clothing with Mortal Works Studio')
    job=folder/'Studio'
    payload=dict(mode='body',source=str(glb),label=label,expected=signature,profile=profile,keep=keep,clearance=not keep)
    result,version=request(job,payload,progress)
    actual=Path(result['result']).resolve()
    if actual!=(job/'Result/Body.glb').resolve() or not actual.is_relative_to(job.resolve()):
        raise ValueError('Studio returned an unexpected body file.')
    joints,body_info,body_sha=inspect_bound(actual)
    if not joints or not body_info or int(result.get('joints',0))!=joints:
        raise ValueError('Studio did not return a complete skinned body.')
    if sha(glb)!=signature or result['sha256']!=body_sha or result['fit_source']['sha256']!=signature:
        raise ValueError('The source or the Studio body changed during fitting.')
    return actual,dict(action='fitted',input_sha256=signature,body_sha256=body_sha,worker_sha256=version,
                  profile=result.get('profile'),joints=joints,clips=result.get('clips',[]),
                  status=result.get('status',''),notes=result.get('notes',[]),
                  garments=result.get('garments',{}),seconds=result['elapsed'])
