"""Optional deterministic speech acting, independent of the mouth contact targets."""
import math
import numpy as np
from bisect import bisect_right
from performance import paired, look, checked

STYLES=('natural','mouth','warm','intent','pose','dramatic')
VOWEL={'AH','AE','EH','EE','IH','OH','OO','UH'}

def ease(u):
    u=max(0.,min(1.,u))
    return u*u*(3.-2.*u)

def energy(voice):
    """Return a compact 25 Hz amplitude envelope without any audio samples."""
    a=voice.mono
    step=max(1,round(voice.rate/25))
    x=np.pad(a,(0,(-len(a))%step)).reshape(-1,step)
    rms=np.sqrt(np.mean(np.square(x),axis=1))
    lo,hi=np.quantile(rms,[.12,.95])
    return np.round(np.clip((rms-lo)/max(hi-lo,1.e-5),0.,1.)**.65,4).tolist()

def inflect(timing,marks,labels,times,weights):
    """Give stressed, sustained vowels more space than quiet linking sounds.

    Scale whole pose contributions. Changing just the jaw would decouple it
    from the tongue and the rounding and bite corrections. Consonant
    contacts retain their exact targets, regardless of recording gain.
    """
    env=timing.get('energy')
    if not env and not any(q.get('phone') in ('AX','AXR') for q in marks):return
    groups={}
    for mark in marks:
        code=mark['viseme']
        if code not in VOWEL or code not in labels:continue
        a,b=mark['start'],mark['end']
        center=(a+b)*.5
        # The recording envelope uses disjoint 40 ms RMS cells.
        power=max(env[int(a*25):int(b*25)+1],default=.58) if env else 1.
        sustain=ease((b-a-.023)/.116)
        amount=.76+.152*power+.107*sustain if env else 1.
        if code=='AH' and mark.get('phone') in ('AX','AXR'):
            amount*=.39+.16*sustain
        elif code=='AH' and env and mark.get('word','').lower() in ('a','an','the','of','to','and','but','at','for','from','was'):
            amount*=.76+.24*sustain
        if code in ('OO','OH','EE','IH','UH'):amount=.5+.5*amount
        groups.setdefault(code,[]).append((center,min(1.,amount)))
    for code,rows in groups.items():
        at,dose=zip(*rows)
        weights[:,labels.index(code)]*=np.interp(times,at,dose)

class Acting:
    def __init__(self,timing,poses,controls,kind='natural',base=None):
        if kind not in STYLES:raise ValueError('Choose natural, mouth, warm, intent, pose or dramatic delivery.')
        self.kind=kind
        self.duration=float(timing['duration'])
        self.has_eyes=any(k.startswith('eye') or k.startswith('brow') for k in controls)
        self.pose={}
        self.events=[]
        self.gaze=[(0.,0.,0.)]
        self.blinks=[]
        self.samples=[]
        self.active=set(controls)
        if base:
            for name,val in checked(base,controls).items():
                if val<=0.:continue
                if name.startswith(('eye','brow','cheekSquint','noseSneer')):self.pose[name]=val
                elif name.startswith(('mouthSmile','mouthFrown','mouthDimple')):self.pose[name]=min(val,.61)
        if kind=='mouth' or not self.has_eyes:return
        if kind=='warm':self.pose.update(paired('mouthSmile',.23),**paired('cheekSquint',.15))
        if kind=='intent':self.pose.update(paired('browDown',.21),**paired('eyeSquint',.13))
        if kind=='pose':return
        from prosody import expressiveness
        self.contour=expressiveness(timing)
        d=self.duration
        env=timing.get('energy',[])
        accents=[];breaks=[]
        for a,b,key in poses:
            if key=='Neutral' and b-a>.09 and .48<a<d-.34:breaks.append(a+.22*(b-a))
            if key not in VOWEL or b-a<.062:continue
            t=a+.33*(b-a)
            power=max(env[int(a*25):int(b*25)+1],default=.57) if env else min(1.,.22+2.8*(b-a))
            weight=power*.72+.28*min(1.,(b-a)/.18)
            if self.contour:
                lift=self.level(t)
                weight*=.88+.24*abs(lift)
            if weight>.46:accents.append((max(.11,t-.074),weight))
        # Only one eyebrow accent within a syllable cluster. Local maxima
        # keep soft linking vowels from turning into constant brow pumping.
        for t,w in accents:
            if t>d-.15:continue
            if self.events and t-self.events[-1][0]<.68:
                if w>self.events[-1][1]:self.events[-1]=(t,w)
            else:self.events.append((t,w))
        self.stamps=[t for t,_ in self.events]
        # Prefer a phrase break to an arbitrary clock. Enforce room for a
        # complete close and release before returning to neutral.
        t=0.
        while True:
            target=t+(2.11,3.49,2.86,4.05,3.21)[len(self.blinks)%5]
            nearby=[s for s in breaks if t+1.12<s<min(target+.88,d-.25)]
            if nearby:t=min(nearby,key=lambda s:abs(s-target))
            elif target<d-.21:t=target
            else:break
            self.blinks.append(t)
            self.samples.extend([t-.083,t,t+.037,t+.18])
        # Keep the first look on target and shift just before the next beat.
        t=.22
        for i in range(1,1+int(d/1.24)):
            t+= (1.41,2.05,1.36,2.44,1.79)[(i-1)%5]
            if t>d-.42:break
            x,y=[(-.147,.046),(.058,-.053),(.193,.015),(-.086,-.062),(.0,.04)][(i-1)%5]
            if kind=='dramatic':
                x,y=x*3.1,y*2.2
            self.gaze.append((t,x,y))
        self.gaze.append((d-.092,0.,0.))
        self.gaze.sort()
        self.shifts=[t for t,_,_ in self.gaze]

    def level(self,t):
        at=min(len(self.contour)-1,max(0.,25*t-.5))
        i=int(at)
        return self.contour[i]+(self.contour[min(i+1,len(self.contour)-1)]-self.contour[i])*(at-i)

    def apply(self,t,values):
        if self.kind=='mouth' and not self.pose:return
        envelope=ease(t/.115)*ease((self.duration-t)/.16)
        if not envelope:return
        def add(key,x):
            if key not in self.active:return
            if x>0.:values[key]=min(1.,values.get(key,0.)+x*envelope)
        # Retain the actor's pose away from the lips, while protecting the
        # acoustic contacts of closures, bite, round vowels and tongue shapes.
        release=1.-max((values.get(k,0.) for k in ['mouthClose','lipBite','lipsRound','lipsWhistle','tongueTipUp','tongueOut']),default=0.)
        for key,value in self.pose.items():
            if key.startswith('mouth'):value*=release
            add(key,value)
        if not self.has_eyes or self.kind in ('pose','mouth'):return
        i=bisect_right(self.blinks,t+.083)-1
        if i>=0:
            diff=t-self.blinks[i]
            if diff<.18:
                blink=ease((diff+.083)/.083)*ease((.18-diff)/.143)
                for side in ['Left','Right']:add('eyeBlink'+side,blink)
        j=max(0,bisect_right(self.shifts,t)-1)
        start,x,y=self.gaze[j]
        if j:
            _,x0,y0=self.gaze[j-1]
            blend=ease((t-start)/.096)
            x=x0+(x-x0)*blend
            y=y0+(y-y0)*blend
        for key,value in look(x,y).items():add(key,value)
        if self.kind=='dramatic':
            # A reaction follows the stressed vowel, instead of alternating on a clock.
            j=bisect_right(self.stamps,t+.24)-1
            if j>=0:
                at,power=self.events[j]
                dt=t-at
                accent=ease((dt+.24)/.235)*ease((.5-dt)/.43)*power
                active=1.-max(values.get('eyeBlink'+s,0.) for s in ('Left','Right'))
                if j%3==1:
                    for side in ('Left','Right'):
                        add('browDown'+side,.78*accent)
                        add('eyeSquint'+side,.52*accent*active)
                        add('noseSneer'+side,.34*accent*release)
                else:
                    add('browInnerUp',.84*accent)
                    for side in ('Left','Right'):
                        add('browOuterUp'+side,(.86 if side=='Left' else .61)*accent)
                        add('eyeWide'+side,.82*active*accent)
            # Preserve the mouth solver's stops and tongue / incisor contacts.
            for side in ('Left','Right'):
                add('cheekSquint'+side,.19*release)
                add('mouthSmile'+side,.19*release**3)
        # Vary the upper face with the speaker's relative pitch, independently
        # of the mouth contact solve. Intonation leads an accent slightly.
        lift=self.level(t+.06) if self.contour else 0.
        if lift>0.:
            gain=lift*(.16 if self.kind=='intent' else .33)
            add('browInnerUp',gain*.83)
            for side,scale in (('Left',.74),('Right',.9)):
                add('browOuterUp'+side,gain*scale)
                add('eyeWide'+side,gain*.54)
        elif lift<0.:
            gain=-lift*(.17 if self.kind=='warm' else .26)
            for side in ('Left','Right'):
                add('browDown'+side,gain)
                add('eyeSquint'+side,gain*.53)
                add('cheekSquint'+side,gain*(.59 if self.kind=='warm' else .28))
        i=bisect_right(self.stamps,t+.19)-1
        if i>=0:
            at,power=self.events[i]
            delta=t-at
            if delta<.32:
                gain=(.14 if self.kind=='natural' else .22)*power*ease((delta+.19)/.19)*ease((.32-delta)/.32)
                if self.contour:gain*=1.-.58*abs(lift)
                if self.kind=='intent':
                    add('browDownRight',gain)
                    add('browDownLeft',gain*.77)
                else:
                    add('browInnerUp',gain)
                    add('browOuterUpLeft',gain*(.56 if i%2==0 else .84))
                    add('browOuterUpRight',gain*(.88 if i%2==0 else .62))
