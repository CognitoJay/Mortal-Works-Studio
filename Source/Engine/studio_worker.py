"""Isolated local worker. Reads a studio request and exits after one operation."""
from pathlib import Path
import os,sys,json,time,traceback,contextlib,shutil,hashlib
ROOT=Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'face'))
def publish(path,data):
    tmp=path.with_suffix('.pending')
    if path.name in ('Pictures.json','UsedPoints.json','Pair.json'):
        with tmp.open('w',encoding='utf-8') as f:
            f.write(json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')))
    else:tmp.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
    # A short-lived Windows reader can temporarily deny replacement. The
    # progress display is advisory, while the completed response is required.
    for attempt in range(12):
        try:
            os.replace(tmp,path)
            return
        except PermissionError:
            if path.name=='progress.json' and attempt>=2:return
            if attempt==11:raise
            time.sleep(.008*(attempt+1))

class Cancelled(Exception):
    pass

def checkpoint(folder):
    if (folder/'cancel.json').is_file():
        raise Cancelled('Stopped before publishing a new motion.')

class Log:
    def __init__(self,folder,file):self.folder=folder;self.file=file;self.buffer=''
    def write(self,s):
        self.file.write(s)
        self.buffer+=s
        if '\n' in self.buffer:
            info=self.buffer.strip().splitlines()
            self.buffer=''
            if info:
                checkpoint(self.folder)
                try:publish(self.folder/'progress.json',{'text':info[-1][:240]})
                except OSError as error:self.file.write('Progress unavailable: '+str(error)+'\n')
    def flush(self):self.file.flush()

def describe(job,final,report,req):
    from launch_preview import make_config,metadata
    from face_sdk import sha
    config=json.loads(make_config(final,job).read_text(encoding='utf8'))
    d=metadata(final)
    if any('uri' in buf for buf in d.get('buffers',[])) or any('uri' in image for image in d.get('images',[])):
        raise ValueError('Review requires a GLB with embedded buffers and images.')
    ex=d.get('extras',{})
    b=ex.get('mortalWorksBody',{})
    config['profile']=report.get('profile',b.get('profile','human'))
    f=ex.get('mortalWorksFace',{})
    if 'frame' not in config:raise ValueError('No visible character geometry was found.')
    if not req.get('label'):req['label']=config['actor']
    config.update(sha256=sha(final),actor=req['label'],result=str(final.resolve()),source=req['source'],
                  mode=req['mode'],job=str(job),blender=report.get('editable',''),
                  status=report.get('status','Loaded for review'),issues=report.get('issues',b.get('issues',{})),
                  review=report.get('review',b.get('review',{})),joints=sum(len(s['joints']) for s in d.get('skins',[])),
                  clips=[x.get('name','') for x in d.get('animations',[])],mouth='JawAh' in config.get('controls',[]),
                  creator=b.get('genesis',{}),surface=report.get('face',{}).get('source_face',{}),
                  features=report.get('face',{}).get('landmarks',f.get('landmarks',{})),
                  face_status=f.get('status',''),notes=report.get('face',{}).get('notes',[]))
    picture_index={}
    for clip in d.get('animations',[]):
        entry=clip.get('extras',{})
        if not isinstance(entry,dict) or not isinstance(entry.get('mortalWorksPictures'),dict):continue
        meta=entry['mortalWorksPictures']
        fps=meta.get('fps')
        count=meta.get('samples')
        times=meta.get('times')
        if fps not in (24,30,60) or not isinstance(count,int) or not 2<=count<=108001:continue
        if not isinstance(times,list) or not 1<=len(times)<=4096:continue
        if not all(isinstance(t,(int,float)) and 0<=t<=(count-1)/fps+.00001 for t in times):continue
        keys=[round(t*fps) for t in times]
        if keys!=sorted(set(keys)) or (len(keys)>1 and keys[0]!=0):continue
        picture_index[clip['name']]=dict(keys=keys,frames=count,fps=fps,loop=meta.get('loop') is True)
    if picture_index:config['picture_index']=picture_index
    if req['mode'] in ('both','body','face'):
        config['fit_source']={'sha256':req['source_signature'],'creator':bool(req.get('creator')),
                              'keep':bool(req.get('keep')),'blender':bool(req.get('blender')),
                              'locks':req.get('locks',{}),'marks':req.get('marks',{})}
    if req['mode']=='both' and not config['controls']:config['status']='Body saved. Face needs manual markers.'
    if 'blenderProblem' in report:config['blenderProblem']=report['blenderProblem']
    if 'body' in report:config['body_path']=report['body']
    if b.get('garments'):
        config['garments']=b['garments']
        for row in b['garments'].get('surfaces',[]):
            adjust=row.get('clearance',{})
            warning=row.get('reason') or adjust.get('review')
            status=adjust.get('status') or row.get('status','')
            if not warning and status.startswith('Review'):warning=status
            if warning:
                config['notes'].append(row['name']+' — '+warning)
                if 'wardrobe' not in config['status'].lower():config['status']+=' · Review wardrobe'
    if not config.get('surface'):config['surface']=f.get('source_face',{})
    return config

def work(job,req):
    if req.get('mode') in ('pair_scan','pair_photos'):
        import duo_detect
        run=duo_detect.scan if req['mode']=='pair_scan' else duo_detect.photos
        return run(job,req,publish,lambda:checkpoint(job))
    if req.get('mode')=='pair_bake':
        from duo_solve import bake
        return bake(job,req,publish,lambda:checkpoint(job))
    if req.get('mode') in {'video_probe','video_scan','video_frame'}:
        from video_input import dispatch
        return dispatch(job,req,publish,lambda:checkpoint(job))
    if req.get('mode')=='intake':
        from photo_detect import intake
        return {'mode':'intake','items':intake(req['images']),'job':str(job)}
    if req.get('mode')=='track':
        from picture_job import read_pictures
        return read_pictures(job,req,publish)
    import rig,intake04,genesis_bridge
    from face_sdk import Asset,sha,write_json
    mode=req['mode']
    src=Path(req['source']).resolve()
    if not src.is_file():raise ValueError('The source file is unavailable.')
    if src.suffix.lower() not in ('.glb','.blend','.fbx'):raise ValueError('Use a binary GLB or a static FBX or Blender file.')
    signature=sha(src)
    req["source_signature"]=signature
    if req.get('expected') and req['expected']!=signature:raise ValueError('This model changed. Reopen the original rig first.')
    if mode=='pictures':
        if src.suffix.lower()!='.glb':raise ValueError('Open a fitted GLB for picture motion.')
        from picture_job import animate
        return animate(job,req,src,describe,publish)
    if mode=='inspect':
        if src.suffix.lower()!='.glb':raise ValueError('Review accepts a GLB. Use Build for an unrigged Blender file.')
        record=describe(job,src,{},req)
        if not record['joints'] and not record['controls']:
            raise ValueError('No rig to review. Use Build with an unrigged GLB or a static Blender source.')
        return record
    if mode=='pose':
        from pose import store_pose,bake
        print('Saving controls with the exact rig fingerprint')
        values=req['values']
        store_pose(job/'Pose.json',Asset(src,readonly=True),values)
        bake(src,values,job/'Posed.glb')
        return {'pose':str(job/'Pose.json'),'result':str(job/'Posed.glb'),'job':str(job),'mode':'pose'}
    if mode not in ('both','body','face'):raise ValueError('Choose a valid rig type')
    print('Reading source geometry')
    out=job/'Result'
    marks=req.get('marks',{}) or {}
    locks=req.get('locks',{}) or {}
    if req.get('keep'):marks['preserve_topology']=True
    clearance=bool(req.get('clearance',os.environ.get('MW_GARMENT_CLEARANCE','1')=='1'))
    clearance=clearance and not marks.get('preserve_topology')
    body=None
    if req.get('creator') and mode!='face':
        # Creator-only path. Ordinary file imports always use the strict R04 intake.
        if src.parent!=job:
            if not req.get('expected') or src.parent.parent!=job.parent:raise ValueError('The original creator snapshot must live inside this project.')
            saved=job/src.name
            shutil.copyfile(src,saved)
            if sha(saved)!=signature:raise ValueError('Creator snapshot copy failed')
            src=saved
            req['source']=str(src)
        target=out if mode=='body' else job/'Binding'
        target.mkdir()
        report=genesis_bridge.extend(src,target,req.get('label'),locks,clearance=clearance)
        body=target/'Body.glb'
        if mode=='both':
            report=rig.process(body,out,'face',marks=marks)
            shutil.copyfile(target/'landmarks.json',out/'landmarks.json')
    else:
        report=rig.process(src,out,mode,locks=locks or None,marks=marks or None,clearance=clearance,
                           profile=req.get('profile','auto'))
        if (out/'Body.glb').is_file():body=out/'Body.glb'
    if body:report['body']=str(body)
    if mode=='face' and req.get('creator') and not report.get('glb'):
        raise ValueError('No facial controls were found on this snapshot. Try the body plus face option.')
    if not report.get('glb'):
        raise ValueError('No face could be fitted. Review the guides or try a neutral, forward-facing model.')
    if sha(src)!=signature:raise ValueError('Source changed during fitting. Reopen it to check the result.')
    final=out/report['glb']
    if req.get('pictures'):
        from picture_job import animate
        return animate(job,req,final,describe,publish,report)
    if req.get('blender'):
        print('Making an editable Blender copy')
        try:
            target=out/'Editable.blend'
            intake04.run_blender('edit_blend.py',[final,target],out)
            report['editable']=str(target)
        except Exception as ex:
            report['blenderProblem']=str(ex)
            print('Keeping the GLB. Blender reported',str(ex))
    print('Indexing body motions' if req.get('mode')=='body' else 'Building the animation and face control index')
    return describe(job,final,report,req)

def execute(job):
    job=job.resolve()
    for k,v in {'NUMBA_CACHE_DIR':'Numba','TEMP':'Temp','TMP':'Temp'}.items():
        folder=job.parent/'Cache'/v
        folder.mkdir(parents=True,exist_ok=True)
        os.environ[k]=str(folder)
    for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='2'
    started=time.monotonic()
    with (job/'worker.log').open('x',encoding='utf8',buffering=1) as log:
        try:
            req=json.loads((job/'request.json').read_text(encoding='utf-8-sig'))
            checkpoint(job)
            publish(job/'progress.json',dict(text='Starting the rigging tools'))
            with contextlib.redirect_stdout(Log(job,log)),contextlib.redirect_stderr(log):
                data=work(job,req)
            checkpoint(job)
            data['ok']=True
        except Cancelled:
            log.write('Cancelled at the request of the editor.\n')
            data=dict(ok=True,mode='cancelled',job=str(job))
        except Exception as ex:
            traceback.print_exc(file=log)
            data=dict(ok=False,reason=str(ex),job=str(job))
            for sub in ['Binding','Result']:
                if (job/sub/'Body.glb').exists():data['body_path']=str(job/sub/'Body.glb')
        data['elapsed']=round(time.monotonic()-started,3)
        publish(job/'response.json',data)
        return 0 if data['ok'] else 1
if __name__=='__main__':
    sys.exit(execute(Path(sys.argv[1])))
