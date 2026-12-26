"""Turn a bounded stream of scene renders into a local review movie or clean plates.

Only an already opened, hash-verified Face project can supply the recording.
The renderer never sends arbitrary FFmpeg options, paths or output names.
"""
from pathlib import Path
import os,shutil,subprocess,tempfile,time,math,hashlib,wave,json
from contextlib import contextmanager
import numpy as np
from PIL import Image
from face_sdk import sha,write_json

SIZES={(1280,720),(1920,1080),(720,1280),(1080,1920),(1080,1080),(720,720)}
RATES=(24,25,30,48,50,60)
FLAGS=getattr(subprocess,'CREATE_NO_WINDOW',0)

class Stopped(Exception):pass

def validate(r):
    from jobs import load_project,read
    path,p,rig=load_project(r['project'])
    if r['signature']!=p['rig_sha256']:raise ValueError('The preview has changed. Reopen the project before rendering.')
    mode=r['format']
    if mode not in ('mp4','png'):raise ValueError('Choose a review movie or an image sequence.')
    width,height=int(r['width']),int(r['height'])
    rate=int(r['fps'])
    if (width,height) not in SIZES or rate not in RATES:raise ValueError('Unsupported review dimensions or frame rate.')
    title=r['clip']
    if title not in p['sequences'] or not p['sequences'][title]:raise ValueError('Select a saved animation or dialogue take first.')
    length=float(p['sequences'][title][-1][0])
    if not math.isfinite(length) or not 0.<length<=6*3600:raise ValueError('Check the animation duration before rendering.')
    count=max(1,math.ceil(length*rate-1.e-6))
    audio=None
    if r.get('sound'):
        if not p.get('timing') or not p.get('audio'):raise ValueError('This take has no linked recording.')
        detail=read(path.parent/p['timing'])
        if detail.get('clip')!=title:raise ValueError('The recording belongs to another clip.')
        audio=(path.parent/p['audio']).resolve()
        if not audio.is_file() or audio.suffix.lower()!='.wav' or sha(audio)!=p.get('audio_sha256'):
            raise ValueError('The preview WAV is missing or has changed. Export a new take with this recording.')
        with wave.open(str(audio)) as sound:
            if abs(sound.getnframes()/sound.getframerate()-length)>.022:
                raise ValueError('The recording and animation have different durations. Export a new speech take.')
    from jobs import stamp
    takes=path.parent if path.parent.name=='Takes' else path.parent/'Takes'
    if path.parent.parent.name=='Takes' and (path.parent.parent.parent/'Face.mwface').is_file():
        takes=path.parent.parent
    takes.mkdir(exist_ok=True)
    dest=takes/('Review '+stamp())
    spec=dict(version=1,format=mode,width=width,height=height,fps=rate,frames=count,
              seconds=length,clip=title,rig_sha256=p['rig_sha256'],audio_sha256=p['audio_sha256'] if audio else '',
              view=r.get('view',{}),transparent=bool(r.get('transparent')) and mode=='png',
              draft=bool(r.get('draft')),project=os.path.relpath(path,dest))
    return dest,spec,audio

def backdrop(width,height):
    y,x=np.ogrid[:height,:width]
    r=np.sqrt(((x+.5)/width-.5)**2+((y+.5)/height-.4)**2)/.8
    r=np.minimum(1.,r)
    u=(r*r*(3.-2.*r))[:,:,None]
    image=np.array([.205,.244,.276])+u*np.array([-.127,-.149,-.160])
    return np.uint16(np.rint(image*255.))

def composite(data,w,h,bg):
    px=np.frombuffer(data,dtype='u1').reshape(h,w,4)
    # Godot renders premultiplied color into a transparent viewport.
    # Work with 16-bit intermediates. Avoid constructing pixel-index arrays
    # for the large completely transparent margins in a wide movie.
    alpha=px[:,:,3]
    if bg is not None:
        return np.minimum(255,px[:,:,:3]+(bg*(255-alpha[:,:,None])+127)//255).astype('u1')
    fade=(alpha!=255)&(alpha!=0)
    if not fade.any():return px
    rgb=px[:,:,:3]
    out=px.copy()
    a=alpha[fade,None].astype('u2')
    out[fade,:3]=np.minimum(255,(rgb[fade].astype('u2')*255+a//2)//a)
    return out

def encoder(dest,exe,spec,audio,log):
    rate=spec['fps']
    cmd=[exe,'-nostdin','-hide_banner','-loglevel','error','-n','-f','rawvideo',
         '-pixel_format','rgb24','-video_size',str(spec['width'])+'x'+str(spec['height']),
         '-framerate',str(rate),'-protocol_whitelist','pipe','-i','pipe:0']
    if audio:cmd+=['-protocol_whitelist','file,pipe','-f','wav','-i',str(audio)]
    cmd+=['-map','0:v:0','-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
          '-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709',
          '-c:v','libx264','-threads','5','-crf','15','-preset','fast','-video_track_timescale','90000']
    if audio:
        cmd+=['-map','1:a:0','-af','apad,atrim=duration=%.9f'%(spec['frames']/rate),
              '-c:a','aac','-ar','48000','-b:a','192k']
    else:cmd+=['-an']
    cmd+=['-movflags','+faststart',str(dest)]
    return subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=log,creationflags=FLAGS)

def verify_movie(dest,exe,spec):
    probe=Path(exe).with_name('ffprobe.exe' if os.name=='nt' else 'ffprobe')
    if not probe.is_file():
        if not dest.is_file() or dest.stat().st_size<256:raise ValueError('Movie encoding failed.')
        return
    cmd=[str(probe),'-v','error','-protocol_whitelist','file','-show_entries',
        'stream=codec_type,width,height,duration,nb_frames','-of','json',str(dest)]
    result=subprocess.run(cmd,capture_output=True,creationflags=FLAGS,timeout=45)
    if result.returncode:raise ValueError('The saved movie could not be opened.')
    streams={s['codec_type']:s for s in json.loads(result.stdout)['streams']}
    v=streams.get('video',{})
    if (int(v.get('nb_frames',0))!=spec['frames'] or v.get('width')!=spec['width'] or v.get('height')!=spec['height']):
        raise ValueError('The encoded movie has missing frames or incorrect dimensions.')
    duration=spec['frames']/spec['fps']
    if abs(float(v['duration'])-duration)>.002:raise ValueError('The encoded movie length is incorrect.')
    if spec['audio_sha256'] and abs(float(streams.get('audio',{}).get('duration',-1.))-duration)>.026:
        raise ValueError('The encoded movie audio has an incorrect duration.')

@contextmanager
def encoding(path,product,exe,spec,audio):
    with path.open('wb') as errors:
        child=encoder(product,exe,spec,audio,errors) if exe else None
        try:
            yield child
        finally:
            if child and child.poll() is None:
                child.terminate()
                child.wait(timeout=10.)
            if child and child.stdin and not child.stdin.closed:
                try:child.stdin.close()
                except OSError:pass

def render(r,request,progress):
    from jobs import CACHE,atomic_json
    ticket=request.with_suffix('.frames')
    if ticket.parent!=CACHE.resolve() or not ticket.name.startswith('editor-'):
        raise ValueError('Start a review from the Face preview.')
    progress(1,'Checking the selected take')
    dest,spec,audio=validate(r)
    count,w,h=spec['frames'],spec['width'],spec['height']
    mp4=spec['format']=='mp4'
    exe=shutil.which('ffmpeg') if mp4 else None
    if mp4 and not exe:
        raise ValueError('MP4 requires FFmpeg with H.264 on the local path. Choose a PNG sequence to render with the bundled tools.')
    need=w*h*4*min(count,6)+1024*1024*8
    if shutil.disk_usage(CACHE).free<need:raise ValueError('Free some working space on the Face drive and try again.')
    bg=None if spec['transparent'] else backdrop(w,h)
    frame_bytes=w*h*4
    child=None
    ticket.mkdir()
    def check():
        if (ticket/'Cancel').exists():raise Stopped()
        if (ticket/'Error').exists():raise ValueError('The editor could not capture the character. Check the GPU preview.')
    try:
        with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.review-') as staging:
            location=Path(staging)
            output=location/'Review'
            output.mkdir()
            product=output/('Review.mp4' if mp4 else 'Frame000001.png')
            log=location/'Encoder.log'
            with encoding(log,product,exe,spec,audio) as child:
                if not mp4 and audio:shutil.copyfile(audio,output/'Dialogue.wav')
                atomic_json(ticket/'Ready.json',spec)
                last=-1
                source=hashlib.sha256()
                for i in range(count):
                    frame=ticket/('%08d.rgba'%i)
                    limit=time.monotonic()+90
                    while not frame.exists():
                        check()
                        if child and child.poll() is not None:raise ValueError('FFmpeg could not start. Check for H.264 and AAC support.')
                        if time.monotonic()>limit:raise ValueError('The renderer stopped responding. Check that the Face editor is still open.')
                        time.sleep(.008)
                    check()
                    payload=frame.read_bytes()
                    frame.unlink()
                    if len(payload)!=frame_bytes:raise ValueError('An incomplete review frame was received.')
                    source.update(payload)
                    pixels=composite(payload,w,h,bg)
                    if child:
                        try:child.stdin.write(pixels.tobytes())
                        except (BrokenPipeError,OSError):
                            raise ValueError('The video encoder stopped. Check disk space and the local FFmpeg installation.') from None
                    else:
                        Image.fromarray(pixels).save(output/('Frame%06d.png'%(i+1)),compress_level=3)
                    percent=4+round(89*(i+1)/count)
                    if last!=percent:
                        progress(percent,f'Rendering frame {i+1:,} of {count:,}')
                        last=percent
                progress(95,'Checking the rendered take')
                if child:
                    child.stdin.close()
                    if child.wait(timeout=120)!=0:raise ValueError('The MP4 encoder did not finish. Check disk space and try again.')
                    verify_movie(product,exe,spec)
                    spec['movie_sha256']=sha(product)
                if audio and sha(audio)!=spec['audio_sha256']:raise ValueError('The recording changed during export.')
                spec['render_sha256']=source.hexdigest()
                spec['output']=product.name
                write_json(output/'Review.json',spec)
                check()
                output.rename(dest)
                return dict(folder=str(dest),file=str(dest/product.name),movie=spec,
                            message=f'Saved {count:,} frames at {spec["fps"]} fps')
    except Stopped:
        return dict(cancelled=True,message='Review cancelled. Your project is unchanged.')
    finally:
        # Own exactly this worker's newly created cache directory.
        if ticket.resolve().parent==CACHE.resolve():
            for path in ticket.iterdir():
                if path.is_file() and (path.name in ('Ready.json','Error','Cancel') or path.suffix in ('.rgba','.part')):
                    try:path.unlink()
                    except OSError:pass
            try:ticket.rmdir()
            except OSError:pass
