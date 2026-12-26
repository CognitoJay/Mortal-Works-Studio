"""Find a face in a scene, fit its own coordinate system, and trace the surface relief."""
from dataclasses import dataclass
import math
import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates
from scipy.spatial.transform import Rotation
from PIL import Image, ImageDraw
from surface import Frame, Survey, bounds, length, unit, gauss, smooth, ramp
from raster import render
from vision import Locator

# +X is the actor's left. Right-handed local coordinates, nominal pupil spacing 36.
EYES={'R':([33,246,161,160,159,158,157,173,133],[33,7,163,144,145,153,154,155,133],468),
      'L':([362,398,384,385,386,387,388,466,263],[362,382,381,380,374,373,390,249,263],473)}
LIP_UP=[78,191,80,81,82,13,312,311,310,415,308]
LIP_DOWN=[78,95,88,178,87,14,317,402,318,324,308]

@dataclass
class Candidate:
    frame:Frame
    marks:np.ndarray
    score:float
    evidence:dict

def inspect_hypothesis(s,uv):
    if len(uv)<478 or not np.isfinite(uv).all():return
    # Include both canthi to remain stable on sculpted heads with a painted iris.
    eyes=np.array([uv[ids].mean(0) for ids in ([33,133],[362,263])])*.68+uv[[468,473]]*.32
    center=eyes.mean(0)
    pupil=eyes[1]-eyes[0]; d=float(length(pupil))
    if d<.056*len(s.depth) or d>.57*len(s.depth):return
    right=pupil/d
    down=np.array([-right[1],right[0]])
    lip=uv[[13,14]].mean(0)
    mouthheight=(lip-center)@down/d
    width=(uv[291]-uv[61])@right/d
    noseheight=(uv[1]-center)@down/d
    if not (.46<mouthheight<1.67 and .30<width<1.52 and .06<noseheight<mouthheight-.08):return
    test=s.points(np.vstack((eyes,uv[[1,13,14,61,291,168,234,454,152]])))
    if (test[:8,2]<-1e5).any():return
    left3,right3=test[:2]
    if abs(left3[2]-right3[2])>.82*d*s.pitch:return
    horizontal=right3-left3
    horizontal[2]=np.sign(horizontal[2])*max(0.,abs(horizontal[2])-d*s.pitch*.036)
    horizontal=unit(horizontal)
    # Mild yaw correction is remeasured in the second, aligned survey.
    if abs(horizontal[2])>.5:return
    forward=unit(np.cross(horizontal,np.array([0.,1.,0.])))
    vertical=unit(np.cross(forward,horizontal))
    axes=s.frame.axes@np.stack((horizontal,vertical,forward),axis=1)
    scale=s.frame.scale*float(length(right3-left3))/36.
    frame=Frame(s.frame.world(.5*(left3+right3)),axes,scale)
    cloud=s.points(uv)
    marks=frame.local(s.frame.world(cloud))
    challenge=(cloud[:,2]<-1.e5)
    if challenge.mean()>.16:return
    # Do not let missing contour points move halfway across the canvas.
    if challenge.any():
        cloud[challenge,2]=np.mean(test[:2,2])
        marks=frame.local(s.frame.world(cloud))
    off=abs((lip-center)@right)/d
    slope=abs(horizontal[2])
    edge=np.quantile(np.minimum(uv, np.array(s.rgb.shape[1::-1])-uv),.01)
    extent=float(marks[1,2])
    symmetry=float(abs(marks[61,2]-marks[291,2]))
    score=.98-.21*abs(mouthheight-1.01)-.22*off-.19*slope-.2*max(0.,(.11-d/len(s.depth))/.11)
    score-=.14*min(1,max(0,-edge/d))+.16*min(1,symmetry/13)+.22*min(1,max(0.,(3.-extent)/4.))
    if not -13.<extent<33 or off>.42:return
    return Candidate(frame,marks,float(score),dict(projected_eye_distance_px=round(d,2),nose_depth=round(extent,3),
                   ratio=round(float(mouthheight),3),yaw_residual=round(float(slope),3)))

def clay_depth(s):
    """Relight the actual z-buffer. This improves casts without vertex normals or texture."""
    valid=s.depth>-1.e4
    p=np.where(valid,s.depth,0.)
    z=gaussian_filter(p,1.15)
    gy,gx=np.gradient(z/s.pitch)
    n=unit(np.stack((-gx,gy,np.ones_like(z)),axis=2))
    value=.38+.58*np.maximum(0.,n@np.array([-.44,.55,.71]))+.12*np.maximum(0.,n@np.array([.61,-.42,.48]))
    value+=np.clip((z-gaussian_filter(z,6.2))/(s.pitch*7.),-.27,.12)
    rgb=np.clip(value[...,None]*np.array([236,205,177]),0,255).astype('u1')
    rgb[~valid]=[36,40,46]
    return rgb

def crop(parts,axes,span,mid=None):
    lo,hi=bounds(parts,axes)
    height=hi[1]-lo[1]
    if height<=1.e-9:raise ValueError('The mesh has no measurable height.')
    origin=(lo+hi)/2
    # Crop around the upper mass, robust to a hand or sword extended sideways.
    above=[]
    for part in parts:
        pts=part.xyz[::1+len(part.xyz)//40000]@axes
        above.append(pts[pts[:,1]>=hi[1]-height*min(.14,span*.7),0])
    above=np.concatenate(above)
    if mid is not None:origin[0]=mid
    elif len(above)>50:
        a,b=np.quantile(above,[.035,.965])
        if (b-a)<.82*height or (hi[0]-lo[0])<height*.9:
            origin[0]=(a+b)*.5
    origin[1]=hi[1]-height*(span*.435)
    return Frame(origin@axes.T,axes,height/1000.)

def orient(front,up):
    front=unit(np.asarray(front,float))
    right=unit(np.cross(up,front))
    return np.stack((right,np.cross(front,right),front),axis=1)

DIRECTIONS={'+Z':[0,0,1],'-Z':[0,0,-1],'+X':[1,0,0],'-X':[-1,0,0],'+Y':[0,1,0],'-Y':[0,-1,0]}

def views(parts,forward='auto',up='auto'):
    lo,hi=bounds(parts);size=hi-lo
    if np.max(size)<1e-8:raise ValueError('The character has no measurable surface.')
    if forward!='auto' and up!='auto' and forward[-1]==up[-1]:
        raise ValueError('The forward and up axes must be different.')
    prioritized=[('+Z','+Y'),('-Z','+Y'),('-Y','+Z'),('+Y','+Z'),('+X','+Y'),('-X','+Y'),('+X','+Z'),('-X','+Z')]
    if forward=='auto' and up in ('auto','+Y') and size[2]>1.38*size[0]:
        # A sideways biped presents a shoulder to a +Z portrait camera.
        # Test the plane through its outstretched arms first.
        prioritized=[('+X','+Y'),('-X','+Y')]+prioritized
    prioritized.extend((f,u) for f in DIRECTIONS for u in DIRECTIONS if f[-1]!=u[-1])
    offered=set()
    for idx,(f,u) in enumerate(prioritized):
        if (f,u) in offered or (forward!='auto' and f!=forward) or (up!='auto' and u!=up):continue
        offered.add((f,u))
        axes=orient(DIRECTIONS[f],DIRECTIONS[u])
        w,h,d=size@np.abs(axes)
        if h<max(w,d)*.32 or min(w,h,d)<1e-6*max(w,h,d):continue
        # Most models are full figures. A bust or a floating head needs an additional wide pass.
        spans=[.236,.398,.69,1.15] if d/h<.53 else [1.15,.69,.398,.236]
        if idx>1 and forward=='auto' and up=='auto' and d>1.22*w and d>.65*h:continue
        yield f,u,axes,spans

def hypotheses(parts,locator,forward='auto',up='auto',limit=18):
    best=None
    alternatives=[]
    scanned=0
    for f,u,axes,spans in views(parts,forward,up):
        for prop in spans:
            if scanned>=limit:break
            frame=crop(parts,axes,prop)
            s=render(parts,frame,span=1000*prop,size=(480,480))
            scanned+=1
            for passname in ['lit','clay']:
                if passname=='clay' and best and best.score>.76:break
                found=[]
                for row in locator.find(s.rgb if passname=='lit' else clay_depth(s)):
                    hypothesis=inspect_hypothesis(s,row)
                    if not hypothesis:continue
                    hypothesis.evidence.update(forward=f,up=u,span=prop,lighting=passname,view=scanned)
                    found.append(hypothesis)
                if len(found)>1:
                    # Never silently transfer a face to a neighbouring actor.
                    found.sort(key=lambda c:-c.score)
                    for alt in found[1:]:
                        if length(alt.frame.origin-found[0].frame.origin)>found[0].frame.scale*54 and alt.score>.67:
                            alternatives.append(alt)
                for c in found:
                    if best is None or c.score>best.score:best=c
            if best and best.score>.83 and abs(best.marks[152,1])>36:break
        if scanned>=limit or (best and best.score>.74):break
    if best is None:return None
    if alternatives:
        best.evidence['additional_faces']=len(alternatives)
    # Reproject and fit the centers again at a consistent resolution.
    survey=render(parts,best.frame,span=157,size=(560,560))
    options=[]
    for rgb in (survey.rgb,clay_depth(survey)):
        for uv in locator.find(rgb):
            fine=inspect_hypothesis(survey,uv)
            if fine and length(best.frame.local(fine.frame.origin))<10 and .65<fine.frame.scale/best.frame.scale<1.55:
                options.append(fine)
    if options:
        fine=max(options,key=lambda k:k.score)
        delta=length(best.frame.local(fine.frame.origin))
        if fine.score>best.score-.12 and delta<6:
            refined=fine.evidence.copy()
            fine.evidence.update(best.evidence)
            fine.evidence['refined_drift']=round(float(delta),3)
            fine.evidence['refined_yaw']=refined['yaw_residual']
            # An improved depth estimate on a low-resolution face is not
            # a rotation. Measure agreement on the facial plane separately.
            projected=best.frame.local(fine.frame.origin)
            fine.evidence['planar_drift']=round(float(length(projected[:2])),3)
            mouths=np.array([best.frame.local(c.frame.world(c.marks[[13,14]].mean(0)))[:2] for c in options])
            fine.evidence['lip_disagreement']=round(float(np.linalg.norm(np.ptp(mouths,axis=0))),3)
            fine.evidence['consensus']=len(options)
            best=fine
    return best

def lip_evidence(survey,center,half,estimate=None):
    """Two-dimensional crease search with a smoothness cost between neighbouring columns."""
    x,y=center
    xx=np.linspace(x-half,x+half,129)
    yy=np.linspace(y-6.,y+6.,97)
    depth=gaussian_filter(np.maximum(survey.depth,-60.),1.2)
    lum=gaussian_filter(survey.rgb@np.array([.3,.59,.11])/255.,1.1)
    def region(a,h):
        return survey.sample(xx[None,:],yy[:,None]+h,a)
    def trench(a,h):
        return np.minimum(region(a,h),region(a,-h))-region(a,0.)
    groove=.57*trench(depth,2.4)+.43*trench(depth,3.9)
    value=.58*trench(lum,1.6)+.42*trench(lum,3.)
    score=np.clip(groove,-.8,2.)*.57+np.clip(value,-.18,.4)*3.25
    prior=np.full(len(xx),y) if estimate is None else np.interp(xx,estimate[:,0],estimate[:,1])
    cost=score-.028*(yy[:,None]-prior)**2
    jump=(yy[:,None]-yy)**2*1.28
    path=np.empty(cost.shape,dtype='i4')
    cum=cost[:,0].copy()
    for i in range(1,len(xx)):
        before=cum[None,:]-jump
        path[:,i]=np.argmax(before,axis=1)
        cum=cost[:,i]+before.max(axis=1)
    pos=int(np.argmax(cum)); best=[]
    for i in range(len(xx)-1,-1,-1):
        best.append(pos)
        if i:pos=path[pos,i]
    ij=(np.asarray(best[::-1]),np.arange(len(xx)))
    evidence=float(np.median(score[ij][30:99]))
    trace=gaussian_filter1d(yy[ij[0]],2.)
    return np.column_stack((xx,trace)),dict(groove=float(np.median(groove[ij][30:99])),shadow=float(np.median(value[ij][30:99])),strength=evidence)

def measure_human(s,c):
    m=c.marks
    eyes={}
    for side,(top,bot,iris) in EYES.items():
        a,b=m[top[0]],m[top[-1]]
        cx,cy=.5*(a[:2]+b[:2])
        cx=.77*cx+.23*m[iris,0]
        cy=.43*cy+.57*np.mean(m[top[2:-2]+bot[2:-2],1])
        w=np.clip(.525*(b[0]-a[0]),5.,16.)
        h=np.clip((m[top[2:-2],1]-m[bot[2:-2],1]).mean()*.61,1.75,7.)
        slope=np.clip((b[1]-a[1])/max(1.,b[0]-a[0]),-.34,.34)
        eyes[side]=[float(cx),float(cy),float(w),float(h),float(slope)]
    mid=.5*(m[13]+m[14]);half=np.clip(.48*(m[291,0]-m[61,0]),8.,22.)
    mx,my=mid[:2]
    estimate=(m[LIP_UP]+m[LIP_DOWN])*.5
    curve,quality=lip_evidence(s,(mx,my),half,estimate)
    if quality['strength']<.19:
        # In a monochrome cast the model can place the seam on the upper lip.
        # Require a common depression between raised tissue on both halves.
        yy=np.arange(my-6.,my+6.,.16)
        vals=[]
        for sign in (-1,1):
            xx=mx+sign*np.arange(.25,half*.47,.25)
            def at(dy):
                return s.sample(xx[None,:],(yy+dy)[:,None])
            groove=np.minimum(np.maximum.reduce([at(d) for d in (2.8,3.6,4.4,5.1)]),
                              np.maximum.reduce([at(-d) for d in (2.8,3.6,4.4,5.1)]))-at(0)
            vals.append(np.median(groove,axis=1))
        q=np.minimum(*vals)
        q[yy>m[1,1]-11.5]=-99
        i=int(np.argmax(q-.0035*(my-yy)**2))
        if q[i]>.17 and 0<i<len(q)-1:
            my=float(yy[i])
            half=max(half,12.6)
            curve,quality=lip_evidence(s,(mx,my),half)
            quality['paired_depth']=float(q[i])
    if quality['strength']>.09 or 'paired_depth' in quality:
        my=float(np.median(curve[49:80,1]))
    else:
        curve[:,1]=np.interp(curve[:,0],estimate[:,0],estimate[:,1])
    tip=m[1].copy()
    x,y=np.meshgrid(np.linspace(tip[0]-5,tip[0]+5,31),np.linspace(tip[1]-6,tip[1]+6,37))
    z=s.sample(x,y)
    idx=np.unravel_index(np.argmax(z-.041*((x-tip[0])**2+(y-tip[1])**2)),z.shape)
    tip=np.array([x[idx],y[idx],z[idx]])
    return dict(profile='human',eyes=eyes,nose=tip.tolist(),mouth=[float(mx),float(my),float(half)],
                chin=m[152].tolist(),curve=curve.tolist(),quality=quality,scale=1.,
                confidence=float(c.score),evidence=c.evidence,method='Image landmarks and surface relief',
                outlines={k:dict(upper=m[t,:2],lower=m[b,:2]) for k,(t,b,_) in EYES.items()})

def annotate(s,f,path):
    im=Image.fromarray(s.rgb)
    draw=ImageDraw.Draw(im)
    def xy(x,y):
        u,v=s.pixels(x,y)
        return float(u),float(v)
    def pin(x,y,color):
        a,b=xy(x,y)
        draw.ellipse((a-5,b-5,a+5,b+5),fill=color,outline='#102030',width=2)
    for side,(cx,cy,w,h,slope) in f['eyes'].items():
        if f.get('evidence',{}).get('eyeless'):continue
        if side=='R' and (f.get('evidence',{}).get('single_eye') or f.get('evidence',{}).get('sensor_count')==1):continue
        t=np.linspace(0,np.pi*2,90)
        draw.line([xy(cx+w*np.cos(v),cy+h*np.sin(v)+w*slope*np.cos(v)) for v in t],fill='#59ffcf',width=2)
        pin(cx,cy,'#59ffcf')
    pin(*f['nose'][:2],'#ffdf7a')
    pin(*f['mouth'][:2],'#ff938d')
    draw.line([xy(x,y) for x,y in f['curve']],fill='#ff938d',width=2)
    im.save(path)

def symmetry(parts,found):
    """Fit a reflection plane to a trimmed sample of both cheeks, the nose and forehead."""
    from scipy.spatial import cKDTree
    from scipy.optimize import minimize
    f=found.frame
    base=orient(DIRECTIONS[found.evidence['forward']],DIRECTIONS[found.evidence['up']])
    initial=f.axes[:,0]@base
    center=f.origin
    groups=[]
    for part in parts:
        if any(word in part.label for word in ('lash','groom','hair','brow','hat ','horn','necklace')):continue
        pts=(part.xyz[::max(1,len(part.xyz)//120000)]-center)@base/f.scale
        keep=(np.abs(pts[:,0])<47)&(pts[:,1]>-57)&(pts[:,1]<32)&(pts[:,2]>-39)&(pts[:,2]<41)
        if keep.sum()>20:groups.append(pts[keep])
    if not groups:return found
    p=np.concatenate(groups)
    if len(p)<110:return found
    p=p[::max(1,len(p)//33000)]
    region=p[(abs(p[:,0])<36)&(p[:,2]>-17)&(abs(p[:,1]+10)<35)]
    if len(region)<75:return found
    sample=region[::max(1,len(region)//900)]
    tree=cKDTree(p)
    def metric(q):
        normal=unit(np.array([1.,q[0],q[1]]))
        pair=sample-2.*((sample@normal-q[2])[:,None]*normal)
        distance=tree.query(pair,distance_upper_bound=6.)[0]
        return np.minimum(distance,3.).mean()+.008*abs(q[2])
    init=[initial[1]/initial[0],initial[2]/initial[0],0.]
    if max(abs(init[0]),abs(init[1]))>1.6:return found
    seeds=[init,[0,0,0]]
    for seed in [init,[0,0,0]]:
        for dc in (-4.,-2.,-.85,.85,2.,4.):seeds.append([seed[0],seed[1],dc])
    seed=min(seeds,key=metric)
    res=minimize(metric,seed,method='Powell',options={'maxiter':9,'xtol':.00015})
    if res.fun>1.68 or res.fun>metric(init)*.985 or abs(res.x[2])>8.:return found
    right=unit(base@np.r_[1.,res.x[:2]])
    if right@f.axes[:,0]<.63:return found
    forward=unit(np.cross(right,base[:,1]))
    axes=np.column_stack((right,unit(np.cross(forward,right)),forward))
    origin=center+f.scale*right*res.x[2]
    aligned=Frame(origin,axes,f.scale)
    marks=aligned.local(f.world(found.marks))
    drift=max(abs(marks[468,0]+marks[473,0]),abs(marks[61,0]+marks[291,0]))
    if drift>15.:return found
    evidence=dict(found.evidence,symmetry_error=round(float(res.fun),4),axis_correction=round(float(length(f.axes-axes).max()),4))
    return Candidate(aligned,marks,found.score,evidence)

def canonical(parts,found,locator):
    aligned=symmetry(parts,found)
    if aligned.evidence.get('axis_correction',0.)>.068:
        s=render(parts,aligned.frame,span=160.,size=(536,536))
        choices=[]
        for rgb in (s.rgb,clay_depth(s)):
            for uv in locator.find(rgb):
                test=inspect_hypothesis(s,uv)
                if test and length(aligned.frame.local(test.frame.origin))<13.:
                    choices.append(test)
        if choices:
            candidate=max(choices,key=lambda f:f.score)
            horizontal=aligned.frame.axes[:,0]
            center=candidate.frame.origin
            center-=((center-aligned.frame.origin)@horizontal)*horizontal
            frame=Frame(center,aligned.frame.axes,candidate.frame.scale)
            marks=frame.local(candidate.frame.world(candidate.marks))
            aligned=Candidate(frame,marks,candidate.score,aligned.evidence)
    return aligned

def locate(parts,locator,forward='auto',up='auto'):
    """Resolve ambiguous matches against a fresh view of the other side.

    A hair bun or a pattern on a helmet sometimes passes a broad portrait
    search. In a real face the eyes and mouth should reappear in the new
    eye-aligned survey, with both the source light and the clay light.
    """
    found=hypotheses(parts,locator,forward,up)
    if not found:return
    if forward!='auto' or found.evidence.get('additional_faces'):
        return canonical(parts,found,locator)
    def repeated(c):
        e=c.evidence
        return (e.get('consensus',0)>1 and e.get('lip_disagreement',99.)<4.5
             and e.get('planar_drift',99.)<5.6 and e.get('refined_yaw',1.)<.22)
    if repeated(found):return canonical(parts,found,locator)
    e=found.evidence
    axis=e['forward']
    other=('+' if axis[0]=='-' else '-')+axis[1]
    alt=hypotheses(parts,locator,other,e['up'])
    if not alt:return canonical(parts,found,locator)
    def evidence(c):
        aligned=canonical(parts,c,locator)
        s=render(parts,aligned.frame)
        m=measure_human(s,aligned)
        e=aligned.evidence
        strength=m['quality']['strength']
        value=(aligned.score+.19*repeated(aligned)+.06*min(2,e.get('consensus',0))
            +.117*np.clip(strength,-.7,1.)+.061*np.clip((m['nose'][2]-5.)/10.,0.,1.)
            -.083*min(.5,e.get('yaw_residual',0.)))
        return float(value),aligned
    chosen=max([evidence(found),evidence(alt)],key=lambda row:row[0])[1]
    chosen.evidence['opposite_view_checked']=True
    return chosen
