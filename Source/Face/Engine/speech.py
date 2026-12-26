"""Offline speech timing and phoneme-to-viseme curves. No microphone or network."""
import math,re,json,unicodedata
from pathlib import Path
import numpy as np
import performance
import cue_sheet
import delivery
from recording import read_voice

# CMU phones, with two successive targets on diphthongs.
PHONES={
    'SIL':'Neutral','SP':'Neutral','SILENCE':'Neutral','+NOISE+':'Neutral','<SIL>':'Neutral',
    'P':'MBP','B':'MBP','M':'MBP','F':'FV','V':'FV','TH':'TH','DH':'TH','L':'L',
    'T':'TDN','D':'TDN','N':'TDN','K':'KG','G':'KG','NG':'KG','R':'R','ER':'R',
    'S':'S','Z':'S','CH':'CH','SH':'CH','JH':'CH','ZH':'CH','W':'OO','Y':'EE',
    'AA':'AH','AE':'AE','AH':'AH','EH':'EH','HH':'Breath','IH':'IH','IY':'EE','AO':'OH',
    'AX':'AH','AXR':'AH R',
    'OW':'OH OO','UW':'OO','UH':'UH','OY':'OH IH','AW':'AH OO','AY':'AH IH','EY':'EH EE'}
# Widely used single-letter mouth cues from third-party dialogue editors.
CUES={'X':'Neutral','A':'MBP','B':'S','C':'EH','D':'AH','E':'OH','F':'OO','G':'FV','H':'L'}
ENGLISH={'z':'Z IY','b':'B IY','l':'EH L','m':'EH M','f':'EH F','v':'V IY','p':'P IY'}
VOWELS={'AA','AE','AH','AO','AW','AY','EH','ER','EY','IH','IY','OW','OY','UH','UW'}

ALPHABET=dict(zip('abcdefghijklmnopqrstuvwxyz',(
    'EY','B IY','S IY','D IY','IY','EH F','JH IY','EY CH','AY','JH EY','K EY',
    'EH L','EH M','EH N','OW','P IY','K Y UW','AA R','EH S','T IY','Y UW',
    'V IY','D AH B AH L Y UW','EH K S','W AY','Z IY')))

def alternatives(d,text,tokens):
    """Offer a spoken name or individual letters to the acoustic search.

    Short interjections and abbreviations can be spoken either way. Preserve
    the literal transcription and let the first pass choose per occurrence.
    """
    capitals={m.lower() for m in re.findall(r"\b[A-Z]{2,7}\b",text)}
    extra=set()
    for word in dict.fromkeys(tokens):
        if not 2<=len(word)<=7 or not word.isalpha():continue
        if word not in capitals and any(c in 'aeiou' for c in word):continue
        if any(c not in ALPHABET for c in word):continue
        sounds=' '.join(ALPHABET[c] for c in word)
        if d.lookup_word(word)==sounds:continue
        for i in range(2,16):
            name=f'{word}({i})'
            known=d.lookup_word(name)
            if known and known!=sounds:continue
            if not known:d.add_word(name,sounds,False)
            extra.add(name)
            break
    return extra

def words(text):
    raw=unicodedata.normalize('NFKD',text.replace('’',"'").lower())
    raw=''.join(c for c in raw if not unicodedata.combining(c))
    tokens=re.findall(r"[a-z]+(?:'[a-z]+)?|[0-9]+|[.?!,;:\-]",raw)
    ans=[]
    for w in tokens:
        if w.isdigit():ans.extend('zero one two three four five six seven eight nine'.split()[int(c)] for c in w)
        else:ans.append(w)
    return ans

def phonetic_guess(word):
    # Transparent fallback for unlisted names, always identified in the report.
    table={'tch':'CH','sh':'SH','ch':'CH','th':'TH','ng':'NG','ph':'F','wh':'W','qu':'K W',
           'oo':'UW','ee':'IY','ea':'IY','ow':'AW','ai':'EY','ie':'IY','ay':'EY','ou':'AW',
           'a':'AE','b':'B','c':'K','d':'D','e':'EH','f':'F','g':'G','h':'HH','i':'IH','j':'JH',
           'k':'K','l':'L','m':'M','n':'N','o':'OW','p':'P','q':'K','r':'R','s':'S','t':'T',
           'u':'AH','v':'V','w':'W','x':'K S','y':'Y','z':'Z',"'":''}
    out=[]
    while word:
        key=next((q for q in table if word.startswith(q)),None)
        if not key:word=word[1:];continue
        out.append(table[key])
        word=word[len(key):]
    return ' '.join(' '.join(out).split()) or 'AH'

def prepare(decoder,text):
    tokens=words(text);guesses=[]
    spoken=[w for w in tokens if w[0].isalpha()]
    if not spoken:raise ValueError('Supply English dialogue or an explicit timing file.')
    if len(spoken)>2200:raise ValueError('Please fit a shorter section of dialogue at a time.')
    for word in dict.fromkeys(spoken):
        if not decoder.lookup_word(word):
            guess=ENGLISH.get(word,phonetic_guess(word))
            decoder.add_word(word,guess,False)
            guesses.append([word,guess])
    return tokens,guesses

def phone_item(start,end,phone,word=''):
    phone=str(phone).upper()
    phone={'AH0':'AX','ER0':'AXR'}.get(phone,re.sub('[012]$','',phone))
    if phone not in PHONES:raise ValueError('Unrecognized phone '+phone)
    return dict(start=round(float(start),6),end=round(float(end),6),phone=phone,word=word)

def reduced_syllables(phones):
    """Recover weak syllables where the dictionary has no stress digits.

    Restrict this to estimated English readings. Leave explicit timing,
    transmitted IPA and speech engine events in their own pronunciation.
    """
    from itertools import groupby
    function_words={'a','an','the','of','to','and','but','at','for','from','was','than','that','as','them'}
    for word,group in groupby(phones,lambda x:x['word'].lower()):
        sounds=list(group)
        vowels=[q for q in sounds if q['phone'] in VOWELS]
        for i,p in enumerate(vowels):
            duration=p['end']-p['start']
            if p['phone']=='ER' and (word=='for' or i>0 and i==len(vowels)-1 and word.endswith(('er','ers','or','ors','our','ours','ered','ured','ures'))):
                p['phone']='AXR'
            elif p['phone']=='AH' and (duration<.054 or word in function_words or
                    (i and duration<.108) or (word.startswith('a') and i==0 and len(vowels)>1 and duration<.083)):
                p['phone']='AX'
    return phones

def text_timing(text,speed=1.,decoder=None):
    from pocketsphinx import Decoder
    if not .4<=speed<=2.5:raise ValueError('Choose a speech rate between 0.4 and 2.5.')
    d=decoder or Decoder(lm=None,loglevel='ERROR')
    tokens,guesses=prepare(d,text)
    time=0.;phones=[]
    def emit(p,duration,word=''):
        nonlocal time
        end=time+duration/speed
        phones.append(phone_item(time,end,p,word));time=end
    emit('SIL',.13)
    for word in tokens:
        if not word[0].isalpha():
            emit('SIL',.21 if word in '.?!' else .12)
            continue
        units=d.lookup_word(word).split()
        for i,p in enumerate(units):
            dt=.136 if p in VOWELS else .085
            if p in ('M','B','P','TH','F','V','SH'):dt=.099
            if p in ('AW','AY','OW','OY','EY'):dt=.167
            if word in ('a','the','on','to','an','of','and'):dt*=.82
            emit(p,dt*(1.14 if i==len(units)-1 else 1.),word)
    emit('SIL',.17)
    return dict(method='Estimated English reading',text=text,duration=time,guesses=guesses,phones=reduced_syllables(phones))

def align(wav,transcript='',preview=None):
    """Two-pass phone alignment, or a less reliable recognition pass when no text is supplied."""
    voice=read_voice(wav,preview)
    return align_samples(voice.pcm(),voice.duration,transcript)

def phase(phones,duration):
    """Center decoder frames on the acoustic window.

    The two passes work in 10 ms steps. Interior boundaries led the
    independent reference by a median 7.5 ms. Preserve explicit recording
    endpoints, and apply the correction just once after phrase recovery.
    """
    for p in phones:
        for field in ('start','end'):
            x=p[field]
            if 0<x<duration:p[field]=round(x+min(.0075,.5*(duration-x)),6)
    # The leading unvoiced interval on a stop often belongs to the decoder's
    # first symbol. Only the final portion actually needs a closed mouth.
    if phones:
        first=phones[0]
        if first['phone'] in ('P','B','TH','DH') and first['start']==0. and first['end']>.077:
            first['start']=round(first['end']-.065,6)
    return phones

def short_clusters(phones):
    visible={'TH','FV','MBP','L'}
    for a,b in zip(phones,phones[1:]):
        x,y=PHONES[a['phone']],PHONES[b['phone']]
        if x==y or x not in visible or y not in visible:continue
        if abs(a['end']-b['start'])>.0001:continue
        if min(a['end']-a['start'],b['end']-b['start'])<=.0301:
            yield a,b

def adjust_clusters(phones,detail):
    """Use a finer local boundary only for distinct consecutive contacts.

    A three-state phone cannot be shorter than three analysis frames.
    Preserve the normal alignment and every word when the fine result
    disagrees on the sounds, or cannot see the same immediate neighbours.
    """
    pairs={}
    for a,b in zip(detail,detail[1:]):
        if abs(a['end']-b['start'])<.0001:
            pairs.setdefault((a['phone'],b['phone']),[]).append((a,b))
    changes=0
    for a,b in short_clusters(phones):
        options=pairs.get((a['phone'],b['phone']))
        if not options:continue
        c,d=min(options,key=lambda row:abs(row[0]['end']-a['end']))
        if max(abs(c['start']-a['start']),abs(c['end']-a['end']),abs(d['end']-b['end']))>.024:continue
        boundary=a['end']
        if c['end']-c['start']<=.0151 and a['end']-a['start']<=.0301:
            handoff=c['end']-.004
        elif d['end']-d['start']<=.0151 and b['end']-b['start']<=.0301:
            handoff=d['start']+.004
        elif abs(c['end']-boundary)>.009 and c['end']-c['start']>=.025 and d['end']-d['start']>=.025:
            handoff=(c['end']+boundary)*.5
        else:continue
        handoff=round(max(a['start']+.011,min(b['end']-.011,handoff)),6)
        if abs(handoff-boundary)>.0005:
            a['end']=b['start']=handoff
            changes+=1
    return changes

def align_samples(pcm,duration,transcript='',decoder=None,recover=True):
    from pocketsphinx import Decoder
    d=(decoder or Decoder(lm=None,loglevel='ERROR')) if transcript.strip() else Decoder(loglevel='ERROR')
    step=1./d.config['frate']
    def decode():
        d.start_utt();d.process_raw(pcm.tobytes(),full_utt=True);d.end_utt()
    guessed=not transcript.strip()
    if guessed:
        decode()
        h=d.hyp()
        if h is None or not h.hypstr.strip():raise ValueError('No speech recognized. Include an English transcript or provide cues.')
        transcript=h.hypstr
    tokens,oov=prepare(d,transcript)
    extra=alternatives(d,transcript,tokens) if not guessed else set()
    normal=' '.join(w for w in tokens if w[0].isalpha())
    ranges=[]
    fallback=[]
    method='Recognized English, review timing' if guessed else 'WAV and English transcript'
    try:
        d.set_align_text(normal)
        decode()
        if not d.hyp() or not d.hyp().hypstr.strip():raise RuntimeError()
        if extra:
            preferred=[s.word for s in d.seg() if not s.word.startswith(('<','[')) and s.end_frame>=s.start_frame]
            if any(q in extra for q in preferred):
                # Use the chosen pronunciation through both passes. Some
                # voices spell an entire abbreviation in a single word span.
                d.set_align_text(' '.join(preferred))
                decode()
        ranges=[(re.sub(r'\(\d+\)$','',s.word),s.start_frame*step,(s.end_frame+1)*step)
                for s in d.seg() if not s.word.startswith(('<','[')) and s.end_frame>=s.start_frame]
        if ' '.join(w for w,a,b in ranges)!=normal:
            raise ValueError('The transcript does not match the full utterance. Check the words and the recording.')
        d.set_alignment()
        decode()
        phones=[phone_item(p.start*step,(p.start+p.duration)*step,p.name,re.sub(r'\(\d+\)$','',w.name))
                for w in d.get_alignment() for p in w if p.duration>0]
    except RuntimeError as error:
        if not recover or not ranges:
            raise ValueError("Couldn't align this recording. Check the transcript and use a single, clear voice.") from error
        phones,fallback=recover_phrases(pcm,ranges)
        method=method+' • phrase alignment' if not fallback else 'Word alignment with estimated sounds'
    phones=[dict(p,end=min(p['end'],duration)) for p in phones if p['start']<duration-.0001]
    refinements=0
    if recover:
        phones=phase(phones,duration)
        if step==.01 and not guessed and not fallback and duration<=60. and next(short_clusters(phones),None):
            try:
                fine=Decoder(lm=None,frate=200,loglevel='FATAL')
                sub=align_samples(pcm,duration,transcript,decoder=fine,recover=False)
            except (RuntimeError,ValueError):
                pass
            else:
                refinements=adjust_clusters(phones,phase(sub['phones'],duration))
    if not any(p['phone']!='SIL' for p in phones):raise ValueError('No voice segments could be aligned.')
    return dict(method=method,duration=duration,text=transcript,guesses=oov,phones=reduced_syllables(phones) if recover else phones,
                estimated_words=fallback,recognized=guessed,refined_contacts=refinements)

def recover_phrases(pcm,ranges):
    """Retry only within the first pass's literal word times. A long pause
    must not be spread over the preceding vowel or following consonant.
    """
    from pocketsphinx import Decoder
    from scipy.signal import resample_poly
    cut=[0]
    for i in range(1,len(ranges)):
        if ranges[i][1]-ranges[i-1][2]>=.115 or ranges[i][2]-ranges[cut[-1]][1]>7.:
            cut.append(i)
    cut.append(len(ranges))
    out=[];estimated=[]
    d=None
    for i,j in zip(cut,cut[1:]):
        block=ranges[i:j]
        left=round(block[0][1]*16000)
        right=round(block[-1][2]*16000)
        # Short context only. Extra pauses are explicit neutral intervals.
        low=0 if i==0 else round(8000*(ranges[i-1][2]+block[0][1]))
        high=len(pcm) if j==len(ranges) else round(8000*(ranges[j][1]+block[-1][2]))
        start=max(left-960,low)
        end=min(right+1280,high)
        raw=pcm[start:end]
        text=' '.join(w for w,_,_ in block)
        recovered=False
        for up,down in [(1,1),(11,10),(9,10)]:
            if len(raw)<1200:break
            x=raw if up==down else np.clip(np.rint(resample_poly(raw.astype(float),up,down)),-32768,32767).astype('<i2')
            try:aligned=align_samples(x,len(x)/16000,text,recover=False)
            except (ValueError,RuntimeError):continue
            mapped=[]
            for p in aligned['phones']:
                a=(start+len(raw)*p['start']/aligned['duration'])/16000
                b=(start+len(raw)*p['end']/aligned['duration'])/16000
                if b-a>1.e-5:mapped.append(dict(p,start=a,end=b))
            if mapped:
                out.extend(mapped)
                recovered=True;break
        if recovered:continue
        if d is None:d=Decoder(lm=None,loglevel='ERROR')
        for word,a,b in block:
            estimated.append(word)
            sounds=[p for p in text_timing(word,decoder=d)['phones'] if p['phone']!='SIL']
            if not sounds:continue
            initial=sounds[0]['start'];scale=(b-a)/(sounds[-1]['end']-initial)
            out.extend(dict(p,start=a+scale*(p['start']-initial),end=a+scale*(p['end']-initial)) for p in sounds)
    return out,estimated

def segment_timing(data,voice=None):
    """Use actual recorded speech inside caption intervals when it can be aligned."""
    from pocketsphinx import Decoder
    pcm=voice.pcm() if voice else None
    decoder=Decoder(lm=None,loglevel='ERROR')
    phones=[];guesses=[];estimated=[];previous=0.;text=[]
    for i,line in enumerate(data['segments']):
        a,b=cue_sheet.seconds(line['start']),cue_sheet.seconds(line['end'])
        if a<previous-.00001 or b<=a or b>3600.:raise ValueError('Subtitle times must be ordered and non-overlapping.')
        if voice and b>voice.duration+.125:raise ValueError('A subtitle ends after this recording. Check that they match.')
        if voice:b=min(b,voice.duration)
        if b<=a:raise ValueError('A subtitle starts after this recording.')
        previous=b
        words=str(line['text']).strip()
        text.append(words)
        take=None
        if voice and b-a>=.15:
            cut=pcm[round(a*16000):round(b*16000)]
            if len(cut)>0 and np.std(cut)>10:
                try:take=align_samples(cut,b-a,words,decoder)
                except (ValueError,RuntimeError):
                    decoder=Decoder(lm=None,loglevel='ERROR')
        if not take:
            estimated.append(i+1)
            take=text_timing(words,decoder=decoder)
        ratio=(b-a)/take['duration']
        for p in take['phones']:
            u,v=a+p['start']*ratio,min(b,a+p['end']*ratio)
            if v-u>.0001:phones.append(dict(p,start=u,end=v))
        guesses.extend(take['guesses'])
    if not phones:raise ValueError('The subtitles contain no spoken lines.')
    return dict(method='Recording and English subtitles' if voice else 'Estimated English subtitle sounds',
                duration=voice.duration if voice else previous,phones=phones,text=' '.join(text),
                guesses=guesses,estimated_lines=estimated,format='Subtitles')

def timed(data):
    """Read phoneme timing, named visemes, or editor JSON mouth cues in seconds."""
    if not isinstance(data,dict):raise ValueError('A cue document must be a JSON object.')
    data=cue_sheet.recorded(data)
    native=data.get('format')=='Mortal Works Speech' and 'sample_count' in data
    cues=[]
    source=data.get('phones',data.get('mouthCues',data.get('cues',[])))
    if not isinstance(source,list) or len(source)>120000:raise ValueError('Supply a list of up to 120,000 timed sounds.')
    for i,item in enumerate(source):
        if not isinstance(item,dict) or not {'start','end'}<=set(item):
            raise ValueError('Missing start or end time on cue '+str(i+1)+'.')
        start,end=cue_sheet.seconds(item['start']),cue_sheet.seconds(item['end'])
        if not 0<=start<end<=3600 or (cues and start<cues[-1]['end']-1e-5):
            raise ValueError('Cue '+str(i+1)+' must follow the previous cue without overlap and have a positive duration.')
        word=str(item.get('word',''))[:256]
        if 'viseme' in item:
            # Edit one half of a glide without re-expanding the phoneme.
            name=cue_sheet.alias(item['viseme'])
            if name not in performance.SPEECH+['Neutral']:raise ValueError('Unsupported mouth cue '+str(name))
            shown={k:str(item[k])[:40] for k in ('ipa','phone') if item.get(k)}
            cues.append(dict(start=start,end=end,viseme=name,word=word,**shown))
        elif 'ipa' in item or ('phone' in item and str(data.get('alphabet','')).lower()=='ipa'):
            value=item.get('ipa',item.get('phone'))
            tokens=cue_sheet.ipa_pose(value)
            for j,key in enumerate(tokens):
                cues.append(dict(start=start+(end-start)*j/len(tokens),end=start+(end-start)*(j+1)/len(tokens),
                                 ipa=value,viseme=key,word=word))
        elif 'phone' in item:
            phone=phone_item(start,end,item['phone'],word)
            if native:phone.update(start=start,end=end,start_sample=item['start_sample'],duration_samples=item['duration_samples'])
            cues.append(phone)
        else:
            name=cue_sheet.alias(item.get('viseme',CUES.get(item.get('value'))))
            if name not in performance.SPEECH+['Neutral']:raise ValueError('Unsupported mouth cue '+str(name))
            cues.append(dict(start=start,end=end,viseme=name,word=word))
    if not cues:raise ValueError('No timed phones or mouth cues found.')
    duration=float(data.get('duration',data.get('metadata',{}).get('duration',cues[-1]['end'])))
    if not cues[-1]['end']-.012<=duration<=3600:raise ValueError('Cue duration is out of range.')
    if duration<=0.:raise ValueError('The timeline has no duration.')
    timing=dict(method='Timed mouth cues',duration=duration,phones=cues,guesses=[],text=data.get('text',''),
                format=data.get('format','JSON'),exact=True)
    if native:timing.update(sample_rate=data['sample_rate'],sample_count=data['sample_count'])
    return timing

def replacement(original,revised):
    """Retain the take duration while allowing cue identities and boundaries to change."""
    previous=original['visemes']
    if not previous or not revised:raise ValueError('Select a cue from this recording.')
    rows=[]
    for new in revised:
        if not all(k in new for k in ['start','end','viseme']):raise ValueError('Every edit needs a sound, start and end.')
        if not 0.<=float(new['start'])<float(new['end'])<=original['duration']+.0001:
            raise ValueError('Keep all sounds inside the take.')
        labels={k:new[k] for k in ('ipa','phone') if new.get(k)}
        rows.append(dict(start=new['start'],end=min(new['end'],original['duration']),viseme=new['viseme'],word=new.get('word',''),**labels))
    return dict(cues=rows,duration=original['duration'],text=original.get('text',''),format='Edited')

def targets(timing):
    out=[];prev=0.
    for phone in timing['phones']:
        start,end=phone['start'],phone['end']
        if start>prev+.016:out.append((prev,start,'Neutral'))
        code=phone.get('phone')
        units=[phone['viseme']] if 'viseme' in phone else PHONES[code].split()
        # Preserve a brief transition when there is room for both targets.
        # The time-domain smoother limits jaw travel across rapid glides.
        if end-start<.040-1.e-6:units=units[-1:] if code=='AXR' else units[:1]
        for i,k in enumerate(units):
            a=start+(end-start)*i/len(units)
            b=start+(end-start)*(i+1)/len(units)
            if out and out[-1][2]==k and not timing.get('exact'):out[-1]=(out[-1][0],b,k)
            else:out.append((a,b,k))
        prev=end
    if timing['duration']>prev+.02:out.append((prev,timing['duration'],'Neutral'))
    return out

def curves(timing,controls,fps=30,strength=1.,base=None,style='mouth',flow=1.):
    """Ease from sound to sound with earlier closures and a brief bilabial hold."""
    if not 12<=fps<=120 or not .1<=strength<=1.25 or not 0.<=flow<=2.:raise ValueError('Invalid speech sampling options.')
    library=performance.library(controls)
    duration=float(timing['duration'])
    if not np.isfinite(duration) or duration<=0:raise ValueError('Invalid take length.')
    # Work in floating frame coordinates until the last resampling pass so
    # rapid phones are not cumulatively rounded into or out of existence.
    poses=targets(timing)
    acting=delivery.Acting(timing,poses,controls,style,base)
    anchors=[(0.,'Neutral')]
    mouth_poses={'Neutral':{}}
    realized=[]
    phone_idx=0
    for i,(a,b,k) in enumerate(poses):
        if b<=a:continue
        raw=library.get(k,{})
        if not raw and k!='Neutral':
            raw={'jawOpen':performance.PRESETS.get(k,{}).get('jawOpen',.24)} if 'jawOpen' in controls else {}
        pose={key:min(1.,val*strength) for key,val in raw.items()}
        if style=='dramatic' and k in delivery.VOWEL:
            # Increase the whole vowel pose, not just the hinge. Preserve the
            # target values of bilabials, incisors, tongue and consonants.
            pose={key:min(1.,value*1.38) for key,value in pose.items()}
        if k=='MBP' and 'mouthClose' in pose:pose['mouthClose']=1.
        prev=anchors[-1][0];span=b-a
        if k=='Neutral':
            t=a+min(.074,span*.4)
            release=b-min(.08,span*.35)
        elif k=='MBP':
            t=a+min(.012,span*.2)
            release=b-min(.016,span*.21)
        elif k in ('FV','TH','TDN','L'):
            t=a+min(.026,span*.3)
            release=b-min(.021,span*.31)
        else:
            t=a+min(.055,span*.4)
            release=b-min(.049,span*.42)
        if i and k!='Neutral':
            # Anticipatory rounding, while leaving the preceding consonant's
            # contact interval intact.
            if k in ('OO','OH','R','UH'):t-=min(.027,span*.25)
            elif k in ('MBP','FV'):t-=min(.016,span*.13)
        t=max(t,prev+.001)
        release=max(release,t)
        mouth_poses[k]=pose
        if t<duration:anchors.append((t,k))
        if release>t+.003 and release<duration:anchors.append((release,k))
        record=dict(start=round(a,6),end=round(b,6),viseme=k,contact=round(t,6),release=round(release,6))
        while phone_idx+1<len(timing['phones']) and timing['phones'][phone_idx]['end']<=a+.00001:phone_idx+=1
        phone=timing['phones'][phone_idx]
        if phone['start']<b and phone['end']>a:
            word=str(phone.get('word','')).strip()
            if word and not word.startswith(('<','[')):record['word']=word
            if k!='Neutral':
                for attr in ('phone','ipa'):
                    if attr in phone:record[attr]=phone[attr]
        realized.append(record)
    if anchors[-1][0]<duration:anchors.append((duration,'Neutral'))
    if len(anchors)<2:raise ValueError('No usable speech samples.')
    # Include short consonant holds and vowel centres between frame times.
    uniform=np.arange(0.,duration,1./fps)
    extra=[.5*(r['contact']+r['release']) for r in realized if r['viseme']!='Neutral'
           and (r['release']-r['contact']<1./fps or r['viseme'] in ('MBP','FV','TH','L'))]
    extra.extend(acting.samples)
    if flow:
        from coarticulation import contact_bounds,tips
        for ordinal,mark in enumerate(realized):
            if mark['viseme']=='MBP':extra.extend(contact_bounds(realized,ordinal))
            if mark['viseme']=='TH' and ordinal and realized[ordinal-1]['viseme']=='FV':extra.append(mark['start'])
            if mark['viseme'] in ('TH','FV','L'):
                reach=min(.019,(mark['end']-mark['start'])*.34)
                center=.5*(mark['start']+mark['end'])
                extra.extend([center-reach,center+reach])
                if mark['end']-mark['start']>.09:extra.append(mark['end']-.012)
    times=sorted(set(round(float(t),6) for t in [*uniform,*extra,duration] if 0<=t<=duration))
    clean=[0.]
    for t in times:
        if t-clean[-1]>.0005 and t<duration-.0005:clean.append(t)
    times=clean+[duration]
    if flow:
        from coarticulation import trajectory,focus_targets
        labels,weights=trajectory(duration,anchors,realized,times,flow,display='voice_L' in controls)
        delivery.inflect(timing,realized,labels,times,weights)
        names=sorted(set().union(*(mouth_poses[label] for label in labels)))
        table=np.array([[mouth_poses[label].get(n,0.) for n in names] for label in labels])
        motion=weights@table
        focus_targets(names,motion,mouth_poses,realized,times)
        lift=tips(realized,times)*mouth_poses.get('L',{}).get('tongueTipUp',0.)
    idx=0;frames=[]
    for frame,t in enumerate(times):
        if flow:
            values={k:float(v) for k,v in zip(names,motion[frame]) if v>1.e-6}
        else:
            while idx<len(anchors)-2 and t>anchors[idx+1][0]:idx+=1
            left,key_a=anchors[idx];right,key_b=anchors[idx+1]
            p,q=mouth_poses[key_a],mouth_poses[key_b]
            u=delivery.ease((t-left)/(right-left))
            values={key:float((1.-u)*p.get(key,0.)+u*q.get(key,0.)) for key in sorted(set(p)|set(q))}
        acting.apply(t,values)
        # Closure has already displaced an equal share of the previous pose.
        # Avoid multiplying the jaw by the same amount a second time.
        press=values.pop('mouthClose',0.) if flow else 0.
        # Rounding already retracts the helper tongue and reduces the
        # preceding TH's share. Avoid a second attenuation at this boundary.
        reach=values.get('tongueOut',0.) if flow else 0.
        bite=values.get('lipBite',0.) if flow else 0.
        values.pop('mouthRest',None)
        values=performance.composed(values)
        if press:values['mouthClose']=press
        if bite:values['lipBite']=bite
        if reach:values['tongueOut']=min(reach,1.-values.get('tongueBack',0.))
        if flow and lift[frame]:
            # An interdental target needs a lower tip than a lateral.
            target=lift[frame]*max(0.,1.-reach*1.6-values.get('tongueBack',0.))
            values['tongueTipUp']=max(values.get('tongueTipUp',0.),target)
        if 'mouthRest' in controls:
            close=min(1.,values.get('mouthClose',0.))
            values['jawOpen']=min(1.-close,values.get('jawOpen',0.))
            values['mouthRest']=max(0.,1.-close-values['jawOpen'])
        frames.append((t,{k:v for k,v in values.items() if k in controls and v>1e-6}))
    return frames,realized

def process(controls,text='',wav=None,cues=None,preview=None,speed=1.,strength=1.,base=None,
            style='natural',fps=30,previous=None,flow=1.,reading=None):
    voice=read_voice(wav,preview) if wav else None
    if isinstance(cues,(Path,str)):cues=cue_sheet.load(cues)
    if isinstance(cues,dict) and 'segments' in cues:timing=segment_timing(cues,voice)
    elif cues is not None:
        timing=timed(cues)
        if voice:
            if 'sample_count' in timing and (voice.rate!=timing['sample_rate'] or round(voice.rate*voice.duration)!=timing['sample_count']):
                raise ValueError('The recording and sample positions come from different Speech runs. Choose the matching output.wav and cues.json.')
            if timing['phones'][-1]['end']>voice.duration+.085:raise ValueError('The last sound is beyond the recording. Check that the times match the selected file.')
            timing['phones']=[dict(p,end=min(p['end'],voice.duration)) for p in timing['phones'] if p['start']<voice.duration-.0001]
            timing.update(duration=voice.duration,method='Recording and timed cues')
    elif voice and reading:
        import local_voice
        timing=local_voice.align(reading,voice.duration) or align_samples(voice.pcm(),voice.duration,text)
        timing['reader']={k:reading[k] for k in ('voice','rate','culture')}
    elif voice:timing=align_samples(voice.pcm(),voice.duration,text)
    else:timing=text_timing(text,speed)
    if voice:
        timing['audio']=dict(sample_rate=voice.rate,channels=voice.channels,duration=voice.duration)
        timing['energy']=delivery.energy(voice)
        from prosody import contours
        contour=contours(voice.pcm(),timing['energy'])
        if contour:timing['intonation']=contour
    elif previous:
        for k in ('audio','energy','intonation','guesses','estimated_lines','estimated_words','recognized','reader'):
            if k in previous:timing[k]=previous[k]
    timing.update(style=style,fps=fps,base=base or {},flow=flow)
    frames,visemes=curves(timing,controls,fps=fps,strength=strength,base=base,style=style,flow=flow)
    return dict(timing=timing,visemes=visemes,frames=frames,fps=fps)
