"""Doses, independent performance controls and editable example clips."""
import numpy as np

def paired(base,dose):
    return {base+k:dose for k in ('Left','Right')}

def look(dx=0.,dy=0.):
    values={}
    if dx:values.update({'eyeLookOutLeft' if dx>0 else 'eyeLookInLeft':abs(dx),
                         'eyeLookInRight' if dx>0 else 'eyeLookOutRight':abs(dx)})
    if dy:values.update(paired('eyeLookUp' if dy>0 else 'eyeLookDown',abs(dy)))
    return values

PRESETS={
    'Neutral':{},
    'Blink':paired('eyeBlink',1.),
    'Wink':dict(eyeBlinkLeft=1.,mouthSmileLeft=.64,browOuterUpRight=.43,cheekSquintLeft=.21),
    'Smile':dict(**paired('mouthSmile',.98),**paired('cheekSquint',.38),eyeSquintLeft=.22,eyeSquintRight=.26),
    'Laugh':dict(**paired('mouthSmile',.89),**paired('cheekSquint',.46),**paired('eyeSquint',.52),jawOpen=.66,browInnerUp=.21),
    'Surprise':dict(jawOpen=.92,browInnerUp=.85,mouthFunnel=.48,**paired('browOuterUp',.72),**paired('eyeWide',.84)),
    'Concern':dict(browInnerUp=.88,**paired('browDown',.34),**paired('mouthFrown',.79),mouthShrugLower=.21),
    'Anger':dict(**paired('browDown',.96),**paired('eyeSquint',.76),**paired('noseSneer',.42),**paired('mouthPress',.72)),
    'Disgust':dict(noseSneerLeft=.98,noseSneerRight=.46,browDownRight=.79,mouthUpperUpLeft=.65,eyeSquintLeft=.45,jawOpen=.22),
    'Puff':dict(cheekPuff=.94,mouthPucker=.25),
    'Left':look(1.),'Right':look(-1.),'Up':look(dy=.97),'Down':look(dy=-.91),
    'Open':dict(jawOpen=1.),
    'MBP':dict(mouthClose=1.,**paired('mouthPress',.34),mouthRollLower=.085,mouthRollUpper=.085),
    'EH':dict(jawOpen=.44,**paired('mouthStretch',.41),**paired('mouthUpperUp',.23)),
    'AE':dict(jawOpen=.69,**paired('mouthStretch',.47),**paired('mouthLowerDown',.26)),
    'UH':dict(jawOpen=.44,mouthFunnel=.5,mouthPucker=.22),
    'Breath':dict(jawOpen=.21),
    'AH':dict(jawOpen=.94,**paired('mouthLowerDown',.29),**paired('mouthUpperUp',.21)),
    'EE':dict(jawOpen=.31,**paired('mouthStretch',.68),**paired('mouthSmile',.39),**paired('mouthUpperUp',.59)),
    'IH':dict(jawOpen=.31,**paired('mouthStretch',.35),**paired('mouthUpperUp',.14)),
    'OH':dict(jawOpen=.81,lipsRound=1.),
    'OO':dict(jawOpen=.51,lipsWhistle=1.),
    'FV':dict(jawOpen=.19,lipBite=1.,mouthRollLower=.15,**paired('mouthUpperUp',.22)),
    'TH':dict(jawOpen=.52,tongueOut=.68,tongueTipUp=.28,**paired('mouthLowerDown',.24)),
    'L':dict(jawOpen=.52,tongueTipUp=.93,**paired('mouthSmile',.24)),
    'CH':dict(jawOpen=.24,mouthFunnel=.52,**paired('mouthUpperUp',.19)),
    'S':dict(jawOpen=.19,**paired('mouthStretch',.46),**paired('mouthPress',.26)),
    'KG':dict(jawOpen=.52,mouthShrugUpper=.21,tongueBack=.91,**paired('mouthStretch',.17)),
    'R':dict(jawOpen=.33,mouthPucker=.51,mouthFunnel=.32),
    'TDN':dict(jawOpen=.27,mouthRollUpper=.19,tongueTipUp=.78,**paired('mouthUpperUp',.28)),
}
SPEECH=['MBP','AH','AE','EH','EE','IH','OH','OO','UH','FV','TH','L','CH','S','KG','R','TDN','Breath']

def checked(values,available):
    unknown=set(values)-set(available)
    if unknown:raise ValueError('Controls unavailable on this rig: '+', '.join(sorted(unknown)))
    result={}
    for name in available:
        v=values.get(name,0.)
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not 0.<=v<=1.:
            raise ValueError('Expression weights must be finite numbers from zero to one.')
        result[name]=float(v)
    return result

def composed(values):
    v=values.copy()
    def pair(a,b):
        amount=v.get(a,0.)-v.get(b,0.)
        if a in v:v[a]=max(0.,amount)
        if b in v:v[b]=max(0.,-amount)
    def limit(names,total):
        mass=sum(v.get(k,0.) for k in names)
        if mass>total:
            for k in names:
                if k in v:v[k]*=total/mass
    def reduce(k,d):
        if k in v:v[k]*=max(0.,1.-d)
    for side in ('Left','Right'):
        pair('eyeLookIn'+side,'eyeLookOut'+side)
        pair('eyeLookUp'+side,'eyeLookDown'+side)
        pair('mouthSmile'+side,'mouthFrown'+side)
        blink=v.get('eyeBlink'+side,0.)
        for name in ('eyeWide','eyeSquint','eyeLookIn','eyeLookOut','eyeLookUp','eyeLookDown'):
            reduce(name+side,blink)
        limit(['eyeSquint'+side,'cheekSquint'+side],1.28)
        limit(['mouthSmile'+side,'mouthDimple'+side,'mouthStretch'+side,'mouthFrown'+side],1.37)
        limit(['noseSneer'+side,'mouthUpperUp'+side],1.34)
    auxiliaries={k[k.index('Aux'):] for k in v if k.startswith('eye') and 'Aux' in k}
    for aux in auxiliaries:
        # Extra eyes already follow the main controls. Limit the additive
        # handles to the remaining travel when the base gaze is nonzero.
        blink=max(v.get('eyeBlinkLeft',0.),v.get('eyeBlinkRight',0.))
        reduce('eyeBlink'+aux,blink)
        blink+=v.get('eyeBlink'+aux,0.)
        for a,b in [('eyeLookIn','eyeLookOut'),('eyeLookUp','eyeLookDown')]:
            pair(a+aux,b+aux)
            dose=max(v.get(a+k,0.)+v.get(b+k,0.) for k in ['Left','Right'])
            for root in [a,b]:reduce(root+aux,max(dose,blink))
    for name in ['jaw','mouth']:pair(name+'Left',name+'Right')
    for k in ['jawOpen','mouthUpperUpLeft','mouthUpperUpRight','mouthLowerDownLeft','mouthLowerDownRight',
              'tongueOut','tongueTipUp','lipsRound','lipsWhistle','lipBite']:
        reduce(k,v.get('mouthClose',0.))
    limit(['mouthPucker','mouthFunnel'],1.24)
    limit(['lipsRound','lipsWhistle'],1.)
    limit(['tongueOut','tongueBack'],1.)
    signals=[k for k in v if k.startswith('voice_')]
    limit(signals,1.)
    roundness=v.get('lipsRound',0.)+v.get('lipsWhistle',0.)
    if roundness:
        for key in ['mouthFunnel','mouthPucker','lipBite','mouthStretchLeft','mouthStretchRight','tongueOut']:
            reduce(key,roundness)
    if 'jawOpen' in v or roundness or v.get('tongueOut',0.) or v.get('lipBite',0.):
        v['jawOpen']=max(v.get('jawOpen',0.),.81*v.get('lipsRound',0.)+.51*v.get('lipsWhistle',0.),
                         .64*v.get('tongueOut',0.),.19*v.get('lipBite',0.))
    if 'mouthRest' in v:limit(['jawOpen','mouthClose','mouthRest'],1.)
    return v

def library(controls):
    valid=set(controls)
    poses=dict(PRESETS)
    if 'lipsRound' not in valid:
        poses['OH']=dict(jawOpen=.78,mouthFunnel=.94)
        poses['OO']=dict(jawOpen=.39,mouthPucker=.76,mouthFunnel=.45)
    for k in SPEECH:
        if 'voice_'+k in valid:
            poses[k]={name:value for name,value in poses[k].items() if name in ('jawOpen','mouthClose')}
            poses[k]['voice_'+k]=1.
    if 'mouthRest' in valid:
        for k in SPEECH+['Laugh','Disgust','Surprise','Smile','Puff','Concern','Anger','Wink']:
            item=poses[k]
            amount=max(0.,1.-item.get('jawOpen',0.)-item.get('mouthClose',0.))
            if amount:poses[k]=dict(item,mouthRest=amount)
    return {k:{name:float(v) for name,v in p.items() if name in valid}
            for k,p in poses.items() if not p or set(p)&valid}

def samples(sequence):
    # Smooth easing at 30 Hz, using the same linear interpolation as the GLB.
    frames=[]
    for (start,a),(end,b) in zip(sequence,sequence[1:]):
        for frame in range(start,end):
            t=(frame-start)/(end-start)
            t=t*t*(3.-2.*t)
            v={k:a.get(k,0.)*(1.-t)+b.get(k,0.)*t for k in sorted(set(a)|set(b))}
            frames.append((frame/30.,composed(v)))
    frames.append((sequence[-1][0]/30.,composed(sequence[-1][1])))
    return frames

def clips(controls):
    valid=set(controls)
    p=library(controls)
    def seq(*pairs):
        return samples([(i,p.get(k,{}) if isinstance(k,str) else k) for i,k in pairs])
    test={
        'MW • Performance':seq((0,{}),(11,look(-.46)),(15,'Blink'),(20,look(.56)),(32,'Smile'),(45,'Laugh'),(52,'Smile'),
            (57,'MBP'),(64,'AH'),(71,'EE'),(75,'MBP'),(84,'OO'),(93,'OH'),(104,'Concern'),(119,'Surprise'),
            (124,'Blink'),(135,'Wink'),(145,'Smile'),(160,{})),
        'MW • Blink':seq((0,{}),(7,{}),(10,'Blink'),(12,'Blink'),(17,{}),(27,{}),(31,{'eyeBlinkLeft':1.}),(36,{}),
                        (41,{'eyeBlinkRight':1.}),(46,{}),(55,{})),
        'MW • Gaze':seq((0,{}),(8,'Left'),(19,'Left'),(26,'Up'),(32,'Up'),(40,'Right'),(52,'Right'),(58,'Down'),(66,'Down'),(76,{})),
        'MW • Speech':seq((0,{}),(6,'MBP'),(12,'AH'),(20,'EE'),(24,'FV'),(31,'OH'),(38,'OO'),(45,'L'),(51,'IH'),
                        (58,'MBP'),(64,'S'),(72,'AH'),(82,{})),
        'MW • Expressions':seq((0,{}),(16,'Smile'),(31,'Laugh'),(48,{}),(63,'Concern'),(80,'Anger'),(96,'Disgust'),(110,{}),(129,'Surprise'),(146,{})),
        'MW • Jaw':seq((0,{}),(22,'Open'),(33,'Open'),(56,{})),
    }
    return {name:[(t,{k:w for k,w in row.items() if k in controls}) for t,row in frames] for name,frames in test.items()
            if any(set(row)&valid for t,row in frames)}
