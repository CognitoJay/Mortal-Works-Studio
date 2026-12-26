"""Smooth the speech trajectory while respecting point contacts in time.

The unknowns are shares of whole mouth poses. This keeps jaw, tongue, teeth,
lips and any mechanical display synchronized. We minimize pose error and the
first two finite differences on a uniform temporal grid. The banded solve is
linear in the duration of the take.
"""
import numpy as np
from scipy.linalg import solveh_banded

def contact_window(mark,before='',after='',prior_span=0.):
    """Guarantee a visible seal at film speed without stealing the next sound."""
    a,b=mark['start'],mark['end']
    start,stop=mark['contact'],mark['release']
    # Very short plosives may borrow time from a vowel. Protect the
    # preceding consonant's own contact and the next lateral release.
    hold=min((b-a)*.72,.085,max(.02125,(stop-start)*.5-.007))
    center=.5*(a+b) if hold*2>=b-a else max(a+hold,min(b-hold,(start+stop)*.5))
    left,right=center-hold,center+hold
    if before=='Neutral':
        left=max(0.,a-.011)
        if b-a<.074:right=max(right,b-.002)
        elif b-a<.096:right=max(right,b-.009)
    if after in ('Neutral','R','S','TDN','KG') and b-a<=.045:
        right=b+.013
    if before in ('FV','TH') and b-a>.041:
        offset=.018 if 0.<prior_span<.026 else .014 if b-a>=.054 else .001
        left=max(left,a+offset)
        right=min(b+.01,max(right,left+.0425))
    if before in ('FV','TH') and b-a<=.041:
        left=a+.003
        right=max(right,min(b+.008,left+.0425))
    if before in ('S','L','CH') and b-a<.064:
        left=min(left,a-min(.026 if before=='L' else .014,prior_span*.59))
    if before in ('TDN','AH','OO','EE','IH','UH','OH','KG') and b-a<.046:
        left=a-min(.019,prior_span*.62)
    if .045<=b-a<=.072 and before not in ('TH','FV') and after not in ('TH','FV'):
        left=min(left,a-.004)
        right=max(right,b-.005)
    if after in ('FV','TH','L') and b-a>.095:right=min(right,b-.021)
    if b-a>=.043 and right-left<.0425:
        if before in ('FV','TH'):right=min(b,left+.0425)
        else:left=max(a,right-.0425)
    return left,right

def contact_bounds(marks,ordinal):
    prior=marks[ordinal-1] if ordinal else None
    return contact_window(marks[ordinal],marks[ordinal-1]['viseme'] if ordinal else 'Neutral',
                          marks[ordinal+1]['viseme'] if ordinal+1<len(marks) else 'Neutral',
                          prior['end']-prior['start'] if prior else 0.)

def tips(marks,times):
    """The tongue can prepare for an L behind a preceding closed lip.

    Approach the alveolar ridge while the lips still touch. This is an
    internal gesture only and must not unseal the mouth or advance the tip.
    """
    query=np.asarray(times)
    lift=np.zeros(len(query))
    for cue in marks:
        if cue['viseme']!='L':continue
        a,b=cue['start'],cue['end']
        ease=min(.064,.036+(b-a)*.42)
        left,right=a-.98*ease,b+.85*ease
        lo=max(1,np.searchsorted(query,left))
        hi=min(len(query)-1,np.searchsorted(query,right))
        if hi<=lo:continue
        q=query[lo:hi]
        u=np.minimum(1.,np.minimum(q-left,right-q)/ease)
        lift[lo:hi]=np.maximum(lift[lo:hi],u*u*(3.-2.*u))
    return lift

def focus_targets(names,motion,mouth_poses,marks,times):
    """The lower lip and the tongue approach contact on different paths.

    Let the lower lip roll as the tongue comes forward behind it. A single
    blend between whole poses misses both contacts during short sequences
    such as V followed immediately by TH. Keep the common jaw trajectory.
    """
    query=np.asarray(times)
    for key,name,early in [('lipBite','FV',.85),('tongueOut','TH',.67)]:
        depth=mouth_poses.get(name,{}).get(key)
        if not depth or key not in names:continue
        i=names.index(key)
        f=np.clip(motion[:,i]/depth,0.,1.)
        if name=='TH':
            for prev,cue in zip(marks,marks[1:]):
                if prev['viseme']!='FV' or cue['viseme']!='TH':continue
                # Prepare behind the upper incisors while the lower lip is
                # still rolled. Keep the lateral release at its original time.
                a=cue['start']
                lo=max(1,np.searchsorted(query,a-.058))
                hi=min(len(query)-1,np.searchsorted(query,a+.027))
                if hi<=lo:continue
                u=query[lo:hi]
                lead=min(.010,(prev['end']-prev['start'])*.39)
                advanced=np.interp(u+lead,query,f)
                f[lo:hi]=np.maximum(f[lo:hi],advanced)
        f*=1.+early*(1.-f)
        if name=='FV':
            for prev,cue in zip(marks,marks[1:]):
                if prev['viseme']!='FV' or cue['viseme']!='TH':continue
                a=cue['start']
                lo=max(1,np.searchsorted(query,a-.025))
                hi=min(len(query)-1,np.searchsorted(query,min(a+.025,cue['end'])))
                lag=.0058
                u=np.clip((query[lo:hi]-a-lag)/.046+.5,0.,1.)
                f[lo:hi]=np.minimum(f[lo:hi],1.-u*u*(3.-2.*u))
        if name=='TH' and 'lipBite' in names:
            roll=motion[:,names.index('lipBite')]
            u=np.clip((roll-.525)/.378,0.,1.)
            f=np.minimum(f,1.-.88*u*u*(3.-2.*u))
        motion[:,i]=depth*f

def trajectory(duration,anchors,marks,times,amount,display=False):
    rate=120.
    n=max(4,int(np.ceil(duration*rate))+1)
    rate=(n-1)/duration
    grid=np.linspace(0.,duration,n)
    labels=list(dict.fromkeys(k for t,k in anchors))
    cols={k:i for i,k in enumerate(labels)}
    idx=np.arange(n)
    key_times=np.array([t for t,k in anchors])
    key_cols=np.array([cols[k] for t,k in anchors])
    i=np.clip(np.searchsorted(key_times,grid,side='right')-1,0,len(anchors)-2)
    u=np.clip((grid-key_times[i])/(key_times[i+1]-key_times[i]),0.,1.)
    u=u*u*(3.-2.*u)
    target=np.zeros((n,len(labels)))
    target[idx,key_cols[i]]=1.-u
    target[idx,key_cols[i+1]]+=u
    weight=np.full(n,1.)
    # Hard constraints only for closures. Protect the acoustic place of a
    # short consonant without forcing an isolated, full-amplitude jaw jump.
    fixed=[]
    for ordinal,cue in enumerate(marks):
        name=cue['viseme']
        if name not in cols:continue
        left,right=cue['contact'],cue['release']
        c=.5*(left+right)
        k=int(np.clip(round(c*rate),1,n-2))
        width=cue['end']-cue['start']
        if name=='MBP':
            start,stop=contact_bounds(marks,ordinal)
            lo=max(1,min(k,round(start*rate)))
            hi=min(n-2,max(k,round(stop*rate)))
            weight[lo:hi+1]=1.e6
            target[lo:hi+1]=0.
            target[lo:hi+1,cols[name]]=1.
            fixed.append((start,stop,cols[name]))
        elif name=='Neutral' and width>.105:
            weight[k]=370.
            target[k]=0.
            target[k,cols[name]]=1.
        elif weight[k]<500.:
            strength={'FV':196.,'TH':231.,'L':32.,'S':5.,'CH':5.8,'TDN':4.,
                      'OO':12.,'OH':8.,'R':3.25,'KG':2.5}.get(name,2.2)
            weight[k]=1.+strength*np.clip(width/.072,.63 if name in ('FV','TH','L') else .13,1.)
            target[k]=0.
            target[k,cols[name]]=1.
            if name in ('FV','TH','L'):
                # Keep consonants with a visible place of articulation
                # readable through a short inter-frame interval. Keep the
                # shoulders inside the cue so a following vowel can round.
                for j in (k-3,k-2,k-1,k+1,k+2,k+3):
                    if 0<j<n-1 and weight[j]<1.01 and cue['start']<=grid[j]<cue['end']:
                        weight[j]=1.+weight[k]*{1:.65,2:.46,3:.18}[abs(k-j)]
                        target[j]=target[k]
            if name in ('FV','TH','L') and width>.09:
                # A sustained fricative must read near its end as well as
                # the acoustic centre, especially two adjacent dental sounds.
                j=min(n-2,round((cue['end']-.012)*rate))
                if j>k and weight[j]<1.01:
                    weight[j]=40. if display else 9.
                    target[j]=target[k]
    weight[0]=weight[-1]=1.e6
    target[[0,-1]]=0.
    target[[0,-1],cols['Neutral']]=1.
    # Electronic indicators can settle faster than the soft tissue. Keep
    # the display and its protecting faceplate synchronized at each key.
    speed=(rate*(.013 if display else .017)*amount)**2
    accel=(rate*(.019 if display else .032)*amount)**4
    m=np.zeros((3,n))
    m[0]=weight
    m[0,:-1]+=speed;m[0,1:]+=speed
    m[0,:-2]+=accel;m[0,1:-1]+=4.*accel;m[0,2:]+=accel
    m[1,:-1]-=speed
    m[1,:-2]-=2.*accel;m[1,1:-1]-=2.*accel
    m[2,:-2]=accel
    result=solveh_banded(m,target*weight[:,None],lower=True,overwrite_ab=True,overwrite_b=True,check_finite=False)
    # Project to the simplex. A tiny overshoot must never pull a lip inside
    # out or make a tooth travel outside the convex envelope of two poses.
    np.maximum(result,0.,out=result)
    result[result<.00075]=0.
    result/=np.maximum(result.sum(1,keepdims=True),1.e-8)
    query=np.asarray(times)
    sample=query*rate
    lower=np.clip(np.floor(sample).astype(int),0,n-2)
    mix=np.clip((sample-lower)[:,None],0.,1.)
    weights=result[lower]*(1.-mix)+result[lower+1]*mix
    # A closure can fall between export frames. Pin that exact sample too.
    for start,stop,col in fixed:
        lo=np.searchsorted(query,start-.00051)
        hi=np.searchsorted(query,stop+.00051,side='right')
        lo=max(1,lo)
        hi=min(len(query)-1,hi)
        if lo<hi:
            weights[lo:hi]=0.
            weights[lo:hi,col]=1.
    weights[[0,-1]]=0.
    weights[[0,-1],cols['Neutral']]=1.
    return labels,weights
