"""Optional offline text reading with the installed Windows SAPI desktop voices."""
import bisect
import json
import math
import os
import subprocess
import tempfile
from pathlib import Path

HELPER=Path(__file__).with_name('LocalVoice.exe')
# US phone IDs, normalized into the same labels used for recordings.
# https://learn.microsoft.com/en-us/previous-versions/windows/desktop/ee431828(v=vs.85)
PHONES={i+10:code for i,code in enumerate(
    'AA AE AH AO AW AX AY B CH D DH EH ER EY F G HH IH IY JH K L M N NG OW OY P R S SH T TH UH UW V W Y Z ZH'.split())}
PHONES[7]='SIL'

def request(arguments,folder,timeout):
    if not HELPER.is_file():raise ValueError('The Windows speech helper is missing. Use a recording or estimated timing.')
    try:
        job=subprocess.run([str(HELPER),*map(str,arguments)],cwd=folder,stdin=subprocess.DEVNULL,
                           capture_output=True,timeout=timeout,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except subprocess.TimeoutExpired as e:
        raise ValueError('The installed speech voice took too long. Try a shorter line or another voice.') from e
    if job.returncode:raise ValueError('Windows speech. '+(job.stderr.decode('utf8','replace')[:360].strip() or 'The selected voice could not speak this line.'))
    return json.loads(job.stdout.decode('utf-8-sig'))

def voices():
    """Only offer English desktop engines for the built-in English timing path."""
    return [row for row in request(['list'],HELPER.parent,12)
            if row.get('name') and row.get('culture','').lower().split('-')[0]=='en']

def record(text,destination,name='default',rate=0):
    dest=Path(destination).resolve()
    text=text.strip()
    if not text or len(text)>8192 or '\x00' in text:raise ValueError('Type a line of English dialogue up to 8,192 characters.')
    if type(rate) not in (int,float) or not -10<=rate<=10 or rate!=int(rate):
        raise ValueError('The installed speech rate must be an integer between -10 and 10.')
    if name=='default':
        menu=voices()
        if not menu:raise ValueError('Install an English Windows desktop voice, attach a recording or choose silent timing.')
        name=menu[0]['name']
    if not isinstance(name,str) or not name.strip() or len(name)>256:
        raise ValueError('Choose an installed Windows voice.')
    # The text and paths never become a PowerShell command or an SSML document.
    with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.Voice-') as tmp:
        transcript=Path(tmp)/'Line.txt'
        transcript.write_text(text,encoding='utf8')
        data=request(['speak',name,int(rate),transcript,dest],tmp,150)
    if data.get('voice')!=name or data.get('text','').strip()!=text or not dest.is_file():
        raise ValueError('The local voice did not finish the whole recording.')
    return data

def align(data,duration):
    """Use spoken phone onsets, preserving coarticulated syllables and rests.

    Other desktop engines can report IPA or different phoneme IDs. Return
    None for these so the caller can align the recorded English instead.
    """
    if data.get('culture','').lower()!='en-us':return
    events=data.get('phonemes',[])
    if not events:return
    words=sorted((float(p['start']),str(p['text'])) for p in data.get('words',[]) if p.get('text'))
    starts=[t for t,_ in words]
    sequence=[]
    for event in events:
        p=event.get('phone','')
        if len(p)!=1 or ord(p) not in PHONES:return
        start=float(event['start']);length=float(event['duration'])
        if not math.isfinite(start+length) or start<0. or length<0. or start>=duration+.02:return
        if length>0.:sequence.append((start,length,PHONES[ord(p)]))
    if not sequence or abs(sum(d for _,d,_ in sequence)-duration)>.025+.004*duration:return
    result=[]
    for i,(start,length,phone) in enumerate(sequence):
        stop=sequence[i+1][0] if i+1<len(sequence) else duration
        if stop<=start or abs((stop-start)-length)>.036:return
        j=bisect.bisect_right(starts,start+.001)-1
        word=words[j][1] if phone!='SIL' and j>=0 else ''
        result.append(dict(start=round(start,6),end=round(stop,6),phone=phone,word=word))
    if not any(p['phone']!='SIL' for p in result):return
    return dict(method='Windows voice and sound markers',duration=duration,phones=result,
                text=data['text'],guesses=[],recognized=False)
