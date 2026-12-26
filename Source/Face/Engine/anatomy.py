"""Geometry-driven alternatives to human portrait landmarks.

Use measured symmetry, paired orbital relief and a horizontal seam. None of
these decisions use the source file name or a known character template.
"""
from dataclasses import dataclass
import numpy as np
from scipy.ndimage import gaussian_filter,gaussian_filter1d,maximum_filter,minimum_filter
from scipy.optimize import minimize_scalar
from scipy.signal import find_peaks
from surface import Frame,bounds,unit,length,ramp,gauss,smooth
from raster import render
from landmarks import lip_evidence,orient,DIRECTIONS,views,crop

def plate(s):
    # Surface flatness relative to a least-squares mounting plane. A tilted
    # shield still counts as flat. Discard lenses and other recesses.
    x,y=np.meshgrid(np.linspace(-33,33,89),np.linspace(-25,17,67))
    z=s.sample(x,y)
    a=np.stack((x,y,np.ones_like(x)),axis=2)
    keep=np.isfinite(z)&(abs(z)<55)
    if keep.mean()<.65:return 0.
    for i in range(4):
        basis=np.linalg.lstsq(a[keep],z[keep],rcond=None)[0]
        error=abs(z-a@basis)
        keep=error<max(.42,np.quantile(error,.65))
    return float(np.mean(error<.47))

def centered(s,extent=24.,span=35.):
    # Robust median reflection error on the inner head, excluding the
    # silhouette and isolated pieces of hair, horns and armour.
    q=np.maximum(s.depth,-75.)
    z=gaussian_filter(q,1.)
    dx,ys=np.meshgrid(np.linspace(1.5,span,39),np.linspace(-39,23,48))
    def score(center):
        a=s.sample(center-dx,ys,z)
        b=s.sample(center+dx,ys,z)
        mask=(a>-65.)&(b>-65.)
        if mask.mean()<.52:return 48.
        delta=np.minimum(abs(a-b),8.)
        return float(delta[mask].mean()+3.*(1.-mask.mean())+.014*abs(center))
    values=np.arange(-extent,extent+.5,.75)
    mid=min(values,key=score)
    fine=minimize_scalar(score,bounds=(mid-1.,mid+1.),method='bounded')
    return float(fine.x),float(fine.fun)

def recenter(parts,frame,at,scale=1.):
    newframe=Frame(frame.world(at),frame.axes,frame.scale*scale)
    return render(parts,newframe)

def direct(parts,found):
    ev=found.evidence
    axes=orient(DIRECTIONS[ev['forward']],DIRECTIONS[ev['up']])
    frame=Frame(found.frame.origin,axes,found.frame.scale)
    s=render(parts,frame)
    shift,score=centered(s)
    s=recenter(parts,frame,[shift,0.,0.])
    return s,dict(ev,reflection_error=round(score,4),center_correction=round(shift,3))

def eye_pair(s,kind):
    # Evaluate both sockets at once. A raised brow hides the true margin from
    # some angles, so favour the shallow ridge just below the orbital trench.
    z=gaussian_filter(np.maximum(s.depth,-65.),1.)
    if kind=='robot':
        x,y=np.meshgrid(np.arange(11.,25.,.48),np.arange(-8.,9.,.48))
        best=(-1.,)
        angles=np.linspace(0.,np.pi*2,32,endpoint=False)
        ct=np.cos(angles);st=np.sin(angles)
        def ring(sign,r):
            return s.sample(sign*(x[:,:,None]+r*ct),y[:,:,None]+r*st,z)
        for rad in np.arange(3.,15.1,.5):
            values=[]
            for sign in (1.,-1.):
                circle=ring(sign,rad)
                inner=ring(sign,rad*.56)
                outer=ring(sign,rad*1.21)
                contrast=np.maximum(abs(circle-inner),abs(circle-outer))
                # Compare against the surrounding mounting plate to avoid
                # interpreting a straight edge as half of a circular aperture.
                depth=np.quantile(contrast,.30,axis=2)
                texture=np.maximum(.0,np.mean(np.minimum(contrast,2.),axis=2))
                values.append(.5*depth+.5*texture)
            score=np.minimum(*values)*.73+.27*np.mean(values,axis=0)
            score-=.014*((x-18.)**2+y*y)+.005*(rad-9.)**2
            j=np.unravel_index(score.argmax(),score.shape)
            if score[j]>best[0]:best=float(score[j]),float(x[j]),float(y[j]),float(rad)
        return best
    x,y=np.meshgrid(np.arange(11.,32.,.24),np.arange(-15.,14.,.24))
    rows=[]
    lum=gaussian_filter(s.rgb@np.array([.25,.60,.15])/255.,1.6)
    for sign in (1.,-1.):
        def at(du,dv,data=z):return s.sample(sign*(x+du),y+dv,data)
        region=at(0.,0.)
        solid=region>-46.
        shadow=np.maximum(0.,at(0.,-3.75,lum)-at(0.,1.8,lum))
        # A heavy brow casts a pronounced vertical drop, followed by a
        # convex lower ridge. The two features survive coarse triangulation.
        ridge=np.minimum(at(0.,4.9)-region,19.)
        crease=np.minimum(at(0.,-4.6)-region,11.)
        outline=(at(-5.,0.)+at(5.,0.))*.5-region
        bridge=at(-9.,-.9)-region
        q=(.32*np.clip(ridge,-6.,11.)+.48*np.clip(crease,-5.,7.)+
            .17*np.clip(outline,-7.,9.)+.09*np.clip(bridge,-7.,15.)+3.1*shadow)
        q[~solid]=-14.
        rows.append(gaussian_filter(q,(2.4,6.)))
    score=np.minimum(*rows)*.69+np.mean(rows,axis=0)*.31
    score-=.0085*(x-19.)**2+.008*(y-1.6)**2
    j=np.unravel_index(score.argmax(),score.shape)
    strength,cx,cy=float(score[j]),float(x[j]),float(y[j])
    if strength>4.3:
        # A slanting overhang creates a deeper false match at the inner
        # canthus. Search along it for the convex exposed ocular surface.
        u,v=np.meshgrid(cx*np.linspace(.98,1.88,85),cy+cx*np.linspace(-.09,.47,65))
        optical=[]
        for sign in (1.,-1.):
            def front(dx,dy):return s.sample(sign*(u+dx*cx),v+dy*cx,z)
            mid=front(0.,0.)
            cap=mid-.5*(front(-.275,-.126)+front(.275,.126))
            lip=mid-front(0.,-.214)
            brow=front(0.,.254)-mid
            support=ramp(brow,1.1,5.)*ramp(abs(mid-s.sample(sign*cx,cy,z)),cx*.38,cx*.19)
            inner=front(-.15,0.)
            exterior=front(.21,0.)
            q=(np.clip(cap,-2.,3.8)+.56*np.clip(lip,-1.,3.)+
               .48*np.minimum(mid-inner,1.8)+.36*np.minimum(mid-exterior,2.2))
            optical.append(gaussian_filter(support*np.clip(q,0.,6.),(2.5,4.)))
        q=np.minimum(*optical)-.28*(((u/cx-1.38)/.4)**2+((v-cy)/cx-.18)**2*32.)
        best=np.unravel_index(q.argmax(),q.shape)
        if q[best]>1.1:
            cx,cy=float(u[best]),float(v[best])
    return strength,cx,cy,max(4.5,cx*.345)

def central_crease(s,kind,expected=None,half=None):
    machine=kind=='robot'
    z=gaussian_filter(np.maximum(s.depth,-48.),1.13)
    lum=gaussian_filter(s.rgb@np.array([.24,.62,.14])/255.,.96)
    lo,hi=(10.,42.) if machine else (15.,50.)
    if expected is not None:lo,hi=max(lo,-expected-9.),min(hi,-expected+9.)
    if hi<lo+3.:lo,hi=15.,50.
    half=half or (17. if machine else 16.)
    y=-np.arange(lo,hi,.125)
    x=np.linspace(-half*.82,half*.82,41)
    def at(offset,data=z):
        return s.sample(x[None,:],y[:,None]+offset,data)
    mid=at(0.)
    rise=np.maximum.reduce([at(h) for h in (1.2,2.3,3.7,5.3)])
    fall=np.maximum.reduce([at(-h) for h in (1.2,2.3,3.7,5.3)])
    groove=np.minimum(rise,fall)-mid
    shadow=np.minimum(at(1.65,lum),at(-1.65,lum))-at(0.,lum)
    rectified=np.maximum(0.,np.minimum(groove,4.))
    groove_score=np.median(rectified,1)
    dark_score=np.median(np.maximum(shadow,0.),1)
    score=groove_score+3.9*dark_score
    visible=np.mean(mid>-39.,axis=1)
    score[visible<.8]=-60.
    if machine:
        score+=np.maximum(0.,np.median(abs(at(.88)-at(-.88)),axis=1)-.32)*.095
        score-=.0021*(y+26.)**2
    else:
        score+=.36*np.quantile(rectified,.75,axis=1)
        score-=.003*(y+(30. if expected is None else -expected))**2
        # A deep gap between chest and chin must not masquerade as a mouth.
        score-=.17*np.maximum(0.,np.median(z[323:376,321:382])-np.median(mid,1)-6.)
    i=int(np.argmax(score))
    my=float(y[i])
    if mid[i].mean()<-37:return None
    curve,quality=lip_evidence(s,[0.,my],half)
    quality.update(paired_depth=float(groove_score[i]),paired_shadow=float(dark_score[i]),score=float(score[i]))
    if machine:
        curve[:,1]=my
    else:
        # A protruding tusk can hide the seam on the sides. Interpolate the
        # central measurement through the hidden section to follow the gum line.
        curve[:,1]=my+np.clip(curve[:,1]-my,-1.2,1.2)
        curve[:,1]=gaussian_filter1d(.5*(curve[:,1]+curve[::-1,1]),3.)
        my=float(np.median(curve[45:84,1]))
    return [0.,my,float(half)],curve,quality

def feature_record(s,kind,eyes,mouth,curve,quality,confidence,ev):
    mx,my,half=mouth
    x,y=np.meshgrid(np.linspace(mx-5.5,mx+5.5,29),np.linspace(my+2.9,-3.,73))
    z=s.sample(x,y)
    i=np.unravel_index(np.argmax(z-.015*x*x-.007*(y-my*.65)**2),z.shape)
    nose=[float(x[i]),float(y[i]),float(z[i])]
    y=np.linspace(my-7,my-34,75)
    d=s.sample(mx,y)
    idx=np.flatnonzero(d<np.median(d[:6])-12.)
    cy=float(y[idx[0]]) if len(idx) else my-23.
    cz=float(s.sample(mx,cy))
    if not np.isfinite(cz) or abs(cz)>120.:
        # An open lower edge is a silhouette, not a point infinitely far
        # behind the face. Trace back to the last reliable surface sample.
        line=np.linspace(my-2.,cy,161)
        samples=s.sample(mx,line)
        stable=np.flatnonzero(np.isfinite(samples)&(abs(samples)<110.))
        if not len(stable):raise ValueError('No supporting surface below the mouth.')
        j=stable[max(0,len(stable)-3)]
        cy,cz=float(line[j]),float(samples[j])
        ev['trimmed_chin']=True
    chin=[float(mx),cy,cz]
    return dict(profile=kind,eyes=eyes,nose=nose,mouth=mouth,chin=chin,curve=curve.tolist(),
                quality=quality,scale=1.,confidence=float(np.clip(confidence,.05,.99)),evidence=ev,
                method='Symmetric surface relief' if kind!='robot' else 'Mechanical panel and paired optics')

def geometry(parts,s,ev,kind):
    score,x,y,w=eye_pair(s,kind)
    machine=kind=='robot'
    depth=s.sample(np.array([-x,x]),np.array([y,y]))
    if np.min(depth)<-58. or abs(np.diff(depth)[0])>18:return None
    new=recenter(parts,s.frame,[0.,y,np.mean(depth)],x/18.)
    w=float(np.clip(w*18./x,4.85,13.5))
    eyes={k:[18.*sign,0.,w,w if machine else max(2.15,w*.38),.26*sign if not machine and score>4.3 else 0.] for k,sign in [('L',1.),('R',-1.)]}
    crease=central_crease(new,kind)
    if not crease:return None
    mouth,curve,quality=crease
    ev=dict(ev,eye_relief=round(score,4),eye_radius=round(w,3),plate_fraction=round(plate(new),4))
    confidence=.47+min(.17,.04*score)+min(.19,.14*max(quality['score'],0.))
    if ev['reflection_error']<1.5:confidence+=.08
    return new,feature_record(new,kind,eyes,mouth,curve,quality,confidence,ev)

def classify(parts,found,profile='auto'):
    from landmarks import measure_human
    if profile not in ('auto','human','monster','animal','robot'):
        raise ValueError('Unrecognised face profile.')
    base=render(parts,found.frame)
    measured=measure_human(base,found)
    if profile=='human':return base,measured
    ev=found.evidence
    tilted=ev.get('yaw_residual',0.)>.20 or ev.get('refined_drift',0.)>3.8
    flat=plate(base)
    if tilted and profile=='auto' and flat<.32:
        # On small heads two lighting passes may update the orbital depth
        # by several millimetres. A centred, repeated lip trace below a
        # distinct nose is more useful than a deeper groove at the nostrils.
        x,y,half=measured['mouth']
        nx,ny,nz=measured['nose']
        confirmed=(ev.get('consensus',0)>=2 and ev.get('refined_yaw',1.)<.18
                   and ev.get('lip_disagreement',99.)<4.4 and ev.get('planar_drift',99.)<5.6
                   and abs(nx-x)<5.4 and 8.<ny-y<27. and -52.<y<-21. and nz>8.8
                   and measured['quality'].get('strength',0.)>.21 and found.score>.76)
        if confirmed:
            ev['confirmed_lip_trace']=True
            return base,measured
    if profile=='auto' and not tilted and flat<.41:
        return base,measured
    frontal,evidence=direct(parts,found)
    selected=profile
    if profile=='auto':
        selected='robot' if plate(frontal)>.43 and measured['nose'][2]<7.5 else 'monster'
    if selected=='monster' and profile=='monster' and not tilted and ev.get('consensus',0)>1:
        measured['profile']='monster'
        return base,measured
    fit=geometry(parts,frontal,evidence,selected)
    if fit:
        survey,f=fit
        if profile!='auto':return fit
        if selected=='robot' and f['evidence']['plate_fraction']>.32 and f['evidence']['eye_relief']>.21:return fit
        if selected=='monster' and f['evidence']['reflection_error']<1.97 and f['quality']['score']>.38:return fit
    if profile!='auto':
        raise ValueError('The requested profile could not find a paired eye region and mouth in this view.')
    return base,measured
