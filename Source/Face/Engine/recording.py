"""Prepare local dialogue for the aligner. The listening copy keeps full-band audio."""
from dataclasses import dataclass
from pathlib import Path
import math,os,shutil,subprocess
import numpy as np

FORMATS=('.wav','.mp3','.flac','.m4a','.aac','.ogg','.opus','.aiff','.aif')
MAX_SECONDS=300
MIN_SECONDS=.15

@dataclass
class Voice:
    duration:float
    mono:np.ndarray
    rate:int
    channels:int
    def pcm(self):
        """Downsample and level the decoder input independently from the preview."""
        from scipy.signal import resample_poly
        data=self.mono
        if self.rate!=16000:
            g=math.gcd(self.rate,16000)
            data=resample_poly(data,16000//g,self.rate//g)
        data=data.astype('f8')
        data-=data.mean()
        return np.clip(np.rint(data*29800/max(.045,abs(data).max())),-32768,32767).astype('<i2')

def decode(path):
    """Optional local FFmpeg for compressed inputs, with no network protocols."""
    exe=shutil.which('ffmpeg')
    if not exe:raise ValueError('Use a PCM WAV, or install FFmpeg on the local path to import compressed dialogue.')
    # Restrict the input demuxers to audio files and ordinary local media containers.
    cmd=[exe,'-nostdin','-loglevel','error','-hide_banner','-protocol_whitelist','file,pipe',
         '-format_whitelist','wav,mp3,flac,mov,mp4,m4a,3gp,3g2,mj2,aac,ogg,aiff',
         '-threads','2','-i',str(path),'-vn','-sn','-dn','-map','0:a:0','-t',str(MAX_SECONDS+.25),
         '-ac','2','-ar','48000','-f','s16le','pipe:1']
    try:
        result=subprocess.run(cmd,stdin=subprocess.DEVNULL,capture_output=True,timeout=120,
                              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except subprocess.TimeoutExpired as e:
        raise ValueError('Decoding took too long. Try exporting the recording as a shorter WAV.') from e
    if result.returncode or not result.stdout:raise ValueError('Could not decode this recording. Try a PCM WAV.')
    return 48000,np.frombuffer(result.stdout,dtype='<i2').reshape((-1,2))

def read_voice(wav,preview=None):
    from scipy.io import wavfile
    from scipy.signal import resample_poly
    path=Path(wav)
    if str(path).replace(chr(92),'/').startswith('//') or not path.is_file() or path.suffix.lower() not in FORMATS:
        raise ValueError('Choose a local WAV, FLAC, MP3, M4A, AAC, OGG, Opus or AIFF recording.')
    path=path.resolve()
    if path.stat().st_size>320*1024**2:raise ValueError('Choose a recording under 320 MB.')
    if path.suffix.lower()=='.wav':
        try:rate,x=wavfile.read(path)
        except (ValueError,EOFError,OSError):rate,x=decode(path)
    else:rate,x=decode(path)
    if not (4000<=rate<=192000) or x.ndim not in (1,2):raise ValueError('Expected a PCM or float WAV file.')
    duration=len(x)/rate
    if not MIN_SECONDS<=duration<=MAX_SECONDS:raise ValueError('Use a dialogue take from 0.15 to 300 seconds.')
    if x.ndim==2 and not 1<=x.shape[1]<=8:raise ValueError('Use one to eight audio channels.')
    pcm=x if x.dtype==np.int16 else None
    if x.dtype.kind=='i':x=x.astype('f4')/float(2**(x.dtype.itemsize*8-1))
    elif x.dtype.kind=='u':x=(x.astype('f4')-128.)/128.
    else:x=x.astype('f4')
    if not np.isfinite(x).all():raise ValueError('The recording contains invalid audio samples.')
    channels=1 if x.ndim==1 else x.shape[1]
    if channels>1:
        # Some voice recorders export opposite-polarity stereo. Preserve the
        # listening channels, yet avoid cancellation on the recognition pass.
        strength=np.std(x,axis=0,dtype='f8')
        mono=x.mean(1)
        if np.std(mono)<strength.max()*.31:mono=x[:,np.argmax(strength)]
    else:mono=x.reshape(-1)
    if np.std(mono)<1.e-5:raise ValueError('No usable voice signal in this recording.')
    if preview:
        if Path(preview).resolve()==path:raise ValueError('The listening copy needs a new path.')
        out_rate=int(rate)
        if channels>2:x=mono;pcm=None
        if rate>48000 or rate<8000:
            out_rate=48000 if rate>48000 else 16000
            g=math.gcd(rate,out_rate)
            x=resample_poly(x,out_rate//g,rate//g,axis=0)
            pcm=None
        if pcm is None:pcm=np.clip(np.rint(x*32768.),-32768,32767).astype('<i2')
        wavfile.write(preview,out_rate,pcm)
    return Voice(duration,mono,int(rate),channels)
