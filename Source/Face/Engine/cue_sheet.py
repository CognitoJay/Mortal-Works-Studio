"""Read local, human-editable synchronization formats. All output times are in seconds."""
import csv,io,json,math,re,unicodedata
from pathlib import Path

# Visible articulator groups. IPA input is explicit to keep e.g. /j/ distinct
# from an English letter or an ARPAbet abbreviation.
IPA={
    'MBP':'m p b ɓ ʙ ɸ β ʘ',
    'FV':'f v ɱ ʋ',
    'TH':'θ ð',
    'L':'l ɭ ʎ ʟ ɬ ɮ ɫ',
    'R':'ɹ ɻ ɚ ɝ ɽ ɺ',
    'TDN':'t d n ɳ ɲ ʈ ɖ ɗ ɟ ɾ r ǀ ǃ ǂ ǁ',
    'KG':'k ɡ g q ɢ ŋ ɴ x ɣ χ ʁ ʀ ɠ ʛ ʕ ʜ ʢ ʡ ħ ɰ',
    'CH':'ʃ ʒ ɕ ʑ ʂ ʐ tʃ dʒ tɕ dʑ tʂ dʐ ʧ ʤ',
    'S':'s z ts dz ʦ ʣ ç ʝ',
    'AH':'a ɑ ɐ ʌ',
    'AE':'æ',
    'EH':'ɛ e ə ɜ ɘ',
    'EE':'i j ɨ',
    'IH':'ɪ ɯ ɤ c',
    'OO':'u ʉ y w ɥ ʍ',
    'OH':'o ɔ ɒ ø œ ɶ',
    'UH':'ʊ ʏ ɵ ɞ',
    'Breath':'h ɦ ʔ ʰ',
    'Neutral':'sil sp spn pau silence <eps> <sil> _ - |'
}
IPA_SYMBOLS={s:k for k,symbols in IPA.items() for s in symbols.split()}
IPA_SEQUENCE={'aɪ':'AH IH','ai':'AH EE','ɑɪ':'AH IH','aʊ':'AH OO','au':'AH OO',
              'oʊ':'OH OO','ou':'OH OO','eɪ':'EH EE','ei':'EH EE','ɔɪ':'OH IH','ɔi':'OH EE',
              'əʊ':'EH OO','ɪə':'IH EH','ʊə':'UH EH','ɛə':'EH UH','aɪə':'AH IH EH'}
ALIASES=dict(zip('sil pp ff th dd kk ch ss nn rr aa e ih oh ou'.split(),
                 'Neutral MBP FV TH TDN KG CH S TDN R AH EH IH OH OO'.split()))

def ipa_pose(token):
    value=unicodedata.normalize('NFD',str(token).strip().strip('[]/'))
    if value in IPA_SYMBOLS:return [IPA_SYMBOLS[value]]
    raw=''.join(c for c in value if not unicodedata.combining(c) and c not in 'ːˑˈˌʰʲˠˤⁿˡᵊ˩˨˧˦˥.˞’ʼ')
    if raw in IPA_SYMBOLS:return [IPA_SYMBOLS[raw]]
    if raw in IPA_SEQUENCE:return IPA_SEQUENCE[raw].split()
    if raw.endswith('ʷ') and raw[:-1] in IPA_SYMBOLS:return [IPA_SYMBOLS[raw[:-1]],'OO']
    if raw and len(raw)<=3 and all(s in IPA_SYMBOLS for s in raw):
        return [IPA_SYMBOLS[s] for s in raw]
    raise ValueError('Unrecognized IPA symbol “'+str(token)[:30]+'”. Supply one phone or a named viseme per cue.')

def alias(name):
    if not isinstance(name,str):return name
    key=name.strip().casefold()
    if key.startswith(('viseme_','viseme.','vrc.v_')):
        return ALIASES.get(key.split('_')[-1].split('.')[-1],name)
    if key in ('sil','rest','silence','neutral'):return 'Neutral'
    if key=='breath':return 'Breath'
    return name.strip().upper()

def seconds(value):
    try:
        raw=str(value).strip().replace(',','.')
        parts=raw.split(':')
        if len(parts)>3:raise ValueError()
        t=0.
        for i,num in enumerate(parts):
            amount=float(num)
            if not math.isfinite(amount) or amount<0. or (i and amount>=60.):raise ValueError()
            t=t*60+amount
        return t
    except (TypeError,ValueError,OverflowError):
        raise ValueError('Expected nonnegative seconds or a timestamp such as 00:01:03.250.') from None

def parse_table(text,ext):
    lines=[s for s in text.splitlines() if s.strip() and not s.strip().startswith('#')]
    if not lines:raise ValueError('The cue table is empty.')
    delim='\t' if ext=='.tsv' else ','
    rows=[list(map(str.strip,r)) for r in csv.reader(lines,delimiter=delim)]
    header=[s.casefold() for s in rows[0]]
    if 'start' in header:
        if 'end' not in header or not set(header)&{'ipa','phone','viseme','value'}:
            raise ValueError('Expected start, end and a phone, ipa, viseme or value column.')
        data=[]
        for i,row in enumerate(rows[1:],2):
            if len(row)!=len(header):raise ValueError('Check column count in cue row '+str(i)+'.')
            data.append({k:v for k,v in zip(header,row) if v})
        return dict(cues=data,format='Table')
    if any(len(r)!=2 for r in rows) or len(rows)<2:
        raise ValueError('Add a header row, or provide a two-column Rhubarb TSV.')
    stamps=[seconds(r[0]) for r in rows]
    if rows[-1][1] not in ('A','X'):raise ValueError('End the Rhubarb TSV with its final rest marker.')
    return dict(duration=stamps[-1],format='Rhubarb TSV',mouthCues=[
        dict(start=a,end=b,value=r[1]) for r,a,b in zip(rows,stamps,stamps[1:]) if b!=a])

def grid(text):
    """Read both long and short Praat text encodings. Ignore indices and comments."""
    tokens=[]
    for line in text.splitlines():
        line=line.strip()
        if not line or line.startswith('!'):continue
        if line.startswith('tiers?'):line=line[6:].strip()
        match=re.match(r'^(?:[^\x22=]*=\s*)?("(?:[^"]|"")*"|<exists>|[-+]?(?:\d+\.?\d*|\.\d+)(?:[Ee][-+]?\d+)?)(?:\s*!.*)?$',line)
        if match:
            v=match.group(1)
            tokens.append(v[1:-1].replace('""','"') if v.startswith('"') else v)
    def parse():
        data=iter(tokens)
        if not next(data).startswith('ooTextFile') or next(data)!='TextGrid':
            raise ValueError('Expected a Praat TextGrid in text format.')
        start=seconds(next(data));end=seconds(next(data))
        if next(data)!='<exists>':raise ValueError('The TextGrid has no tiers.')
        tracks=[]
        for _ in range(int(next(data))):
            kind=next(data);name=next(data)
            next(data);next(data)
            n=int(next(data))
            if n>120000:raise ValueError('Use fewer than 120,000 entries per tier.')
            if kind=='TextTier':
                for __ in range(n):next(data);next(data)
                continue
            if kind!='IntervalTier':raise ValueError('Unknown TextGrid tier type.')
            marks=[]
            for __ in range(n):
                a,b,value=seconds(next(data)),seconds(next(data)),next(data)
                if b>a:marks.append((a,b,value.strip()))
            if marks:tracks.append((name.casefold(),marks))
        useful=[r for r in tracks if any(k in r[0] for k in ('phon','ipa','segment','viseme'))]
        if not useful and len(tracks)==1:useful=tracks
        if len(useful)!=1:
            raise ValueError('Select a single phones or IPA interval tier in the TextGrid.')
        name,marks=useful[0]
        notes=[v for _,_,v in marks if v.casefold() not in ('sil','pau','sp','spn','','<eps>','<sil>')]
        sys='viseme' if 'viseme' in name else 'ipa' if 'ipa' in name or any(v!=v.upper() or not v.isascii() for v in notes) else 'phone'
        cues=[]
        for a,b,v in marks:
            if v.casefold() in ('sil','pau','sp','spn','','<eps>','<sil>'):row=dict(viseme='Neutral')
            else:row={sys:v}
            cues.append(dict(row,start=a,end=b))
        return dict(format='Praat TextGrid',duration=end,cues=cues)
    try:return parse()
    except (StopIteration,IndexError):raise ValueError('Incomplete TextGrid. Export it from Praat as a text file.') from None

def subtitles(text):
    chunks=re.split(r'\n[ \t]*\n+',text.strip().replace('\r\n','\n').replace('\r','\n'))
    lines=[]
    for chunk in chunks:
        items=chunk.splitlines()
        j=next((j for j,line in enumerate(items) if '-->' in line),None)
        if j is None:continue
        start,end=items[j].split('-->',1)
        body=' '.join(items[j+1:]).strip()
        body=re.sub('<[^>]+>','',body)
        if not body:continue
        a=seconds(start);b=seconds(end.strip().split(' ')[0])
        if a>=b or b>3600 or (lines and a<lines[-1]['end']-1.e-5):
            raise ValueError('Subtitles for a single character must be ordered without overlap.')
        lines.append(dict(start=a,end=b,text=body))
    if not lines:raise ValueError('No timed subtitle lines were found.')
    return dict(segments=lines,format='Subtitles',duration=lines[-1]['end'],text=' '.join(r['text'] for r in lines))

def load(file):
    file=Path(file)
    if file.stat().st_size>32*1024**2:raise ValueError('The cue sheet exceeds 32 MB.')
    raw=file.read_bytes()
    try:text=raw.decode('utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig')
    except UnicodeError:raise ValueError('Save the cue sheet as UTF-8 or UTF-16 text.') from None
    ext=file.suffix.casefold()
    if ext=='.json':
        data=json.loads(text)
        if isinstance(data,list):return dict(cues=data)
        if isinstance(data,dict) and data.get('visemes') and data.get('clip'):
            return dict(cues=data['visemes'],duration=data.get('duration'),text=data.get('text',''),format='Face timing')
        return data
    if ext in ('.csv','.tsv'):return parse_table(text,ext)
    if ext=='.textgrid':return grid(text)
    if ext in ('.srt','.vtt'):return subtitles(text)
    raise ValueError('Choose JSON, CSV, TSV, TextGrid, SRT or WebVTT cues.')


def recorded(doc):
    """Decode a sample-addressed Mortal Works Speech run.

    The renderer supplies both a broad viseme hint and an exact ARPAbet
    phone. Use the phone for the actual take, including both halves of
    glide vowels. Never move a consonant to match rounded display times.
    """
    if not isinstance(doc,dict) or not {'sample_rate','sample_count','phones'}<=doc.keys():return doc
    rows=doc['phones']
    if not isinstance(rows,list) or not rows or not isinstance(rows[0],dict) or 'start_sample' not in rows[0]:return doc
    hz=doc['sample_rate'];n=doc['sample_count']
    if type(hz) is not int or not 4000<=hz<=192000 or type(n) is not int or not 0<n<=3600*hz:
        raise ValueError('Invalid speech sample rate or length.')
    if len(rows)>120000:raise ValueError('Choose a shorter speech run.')
    if abs(seconds(doc.get('duration',n/hz))*hz-n)>.51:
        raise ValueError('The speech duration differs from its sample count.')
    out=[]
    cursor=0
    for i,row in enumerate(rows):
        if not isinstance(row,dict) or not {'phone','start_sample','duration_samples'}<=row.keys():
            raise ValueError('Missing sample positions in speech cue '+str(i+1)+'.')
        at=row['start_sample'];span=row['duration_samples']
        if type(at) is not int or type(span) is not int or at<cursor or span<=0 or at+span>n:
            raise ValueError('Check the order and length of speech cue '+str(i+1)+'.')
        cursor=at+span
        if any(key in row and abs(seconds(row[key])*hz-target)>.51 for key,target in [('start',at),('end',cursor)]):
            raise ValueError('Speech cue '+str(i+1)+' has conflicting clock and sample positions.')
        out.append(dict(start=at/hz,end=cursor/hz,phone=row['phone'],word=str(row.get('word','')),
                        start_sample=at,duration_samples=span))
    return dict(duration=n/hz,text=doc.get('text',''),phones=out,format='Mortal Works Speech',
                sample_rate=hz,sample_count=n)

def speech_run(folder):
    folder=Path(folder).resolve()
    wav=folder/'output.wav'
    if not folder.is_dir() or not wav.is_file():raise ValueError('Choose a Speech run folder containing output.wav.')
    for name in ('cues.json','face-cues.json'):
        sheet=folder/name
        if sheet.is_file():return wav,sheet
    raise ValueError('This Speech run needs cues.json or face-cues.json beside output.wav.')
