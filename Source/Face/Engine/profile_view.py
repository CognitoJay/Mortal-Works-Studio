"""Side-view evidence for long muzzles, lateral eyes and beaks."""
from dataclasses import dataclass
import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_filter1d, maximum_filter, distance_transform_edt, median_filter
from scipy.signal import find_peaks
from surface import Frame,Survey,bounds,unit,length,gauss,ramp,smooth
from raster import render
from landmarks import orient,DIRECTIONS

@dataclass
class SideViews:
    frame:Frame
    left:Survey
    right:Survey
    y_tip:float
    shape:str
    evidence:dict

def longitudinal(parts,forward='auto',up='auto',force=False):
    """Select a forward-facing tip by comparing endpoint silhouettes."""
    lo,hi=bounds(parts)
    dims=hi-lo
    if up=='auto':up='+Y'
    a='XYZ'.index(up[1])
    along=max([i for i in range(3) if i!=a],key=lambda i:dims[i])
    cross=next(i for i in range(3) if i not in (a,along))
    if dims[a]<1.e-8:return None
    slim=dims[along]/max(1.e-8,dims[cross])
    ratio=dims[along]/dims[a]
    if not force and (slim<1.78 or ratio<.80 or ratio>4.7 or dims[cross]>.94*dims[a]):return None
    if forward=='auto':candidates=['+'+'XYZ'[along],'-'+'XYZ'[along]]
    elif forward[-1]==up[-1]:return None
    else:candidates=[forward]
    best=None
    costs=[]
    for direction in candidates:
        axes=orient(DIRECTIONS[direction],DIRECTIONS[up])
        xlo,xhi=bounds(parts,axes)
        h=xhi[1]-xlo[1]
        origin=np.array([.5*(xlo[0]+xhi[0]),xhi[1],xhi[2]])
        frame=Frame(axes@origin,axes,h/1000.)
        pts=np.concatenate([frame.local(p.xyz[::len(p.xyz)//130000+1]) for p in parts])
        y=-pts[:,1]
        dz=-pts[:,2]
        tip=y[dz<14.]
        inner=y[dz<160.]
        if len(tip)<3 or len(inner)<13:continue
        y0,y1=np.quantile(tip,[.06,.94])
        middle=np.median(tip)
        head=np.quantile(inner,.54)
        # Tail tips are usually lower or span most of the body height. The
        # inner band rejects a single raised tail at the back of a goat.
        score=.5*middle+.5*head+.81*(y1-y0)
        costs.append(score)
        if best is None or score<best[0]:
            best=score,frame,float(middle),direction
    if best is None:return None
    score,frame,y_tip,direction=best
    body='fish' if ratio>1.9 and y_tip>395. else 'muzzle'
    if not force and (score>700. or (body!='fish' and y_tip>475.)):return None
    return frame,y_tip,body,dict(forward=direction,up=up,length_to_height=float(ratio),end_difference=float(np.ptp(costs)),
                aspect=float(slim),tip_height=float(y_tip),tip_cost=float(score))

def animal_first(parts,forward='auto',up='auto'):
    result=longitudinal(parts,forward,up)
    if not result:return False
    frame,tip,kind,ev=result
    if forward!='auto':
        return bool(ev['length_to_height']>.87)
    # The two hands of a T pose have similar heights and the feet are
    # closer together. Quadrupeds have feet spanning the body length.
    pts=np.concatenate([frame.local(p.xyz[::len(p.xyz)//30000+1]) for p in parts])
    lower=pts[pts[:,1]<-820.,2]
    base=np.ptp(np.quantile(lower,[.05,.95]))/max(1.,np.ptp(pts[:,2])) if len(lower)>8 else 0.
    return bool(kind=='fish' or ev['end_difference']>119. or base>.385)

def align_head(parts,params):
    from scipy.spatial import cKDTree
    from scipy.optimize import minimize
    from scipy.spatial.transform import Rotation
    frame,tip,shape,ev=params
    coords=np.concatenate([frame.local(p.xyz[::max(1,len(p.xyz)//200000)]) for p in parts])
    p=coords[(coords[:,2]>-526.)&(-coords[:,1]<tip+142.)]
    if len(p)<300:return params
    upper=p[(p[:,2]>-243)&(-p[:,1]<tip+35.)]
    if len(upper)<160:return params
    tree=cKDTree(p)
    central=np.array([0.,-tip+59.,-134.])
    sample=upper[::len(upper)//390+1]-central
    def metric(row):
        yaw,shift=row
        angle=np.radians(yaw)
        normal=np.array([np.cos(angle),0.,-np.sin(angle)])
        other=sample-2.*(sample@normal-shift)[:,None]*normal+central
        dist=tree.query(other,distance_upper_bound=21.)[0]
        return np.mean(np.minimum(21.,dist))+.0045*abs(yaw)
    guess=[0.,0.]
    error=metric(guess)
    if error>4.5 and shape!='fish':
        seeds=[]
        for angle in range(-72,73,9):
            normal=np.array([np.cos(np.radians(angle)),0.,-np.sin(np.radians(angle))])
            c=np.median(sample@normal)
            seeds.extend([[float(angle),shift] for shift in np.arange(c-55,c+55,8.)])
        guess=min([guess]+seeds,key=metric)
    opt=minimize(metric,guess,method='Powell',options={'maxiter':9,'xtol':.005})
    yaw,shift=opt.x
    ev.update(symmetry_error=round(float(opt.fun),3))
    if abs(yaw)>77 or abs(shift)>172 or error-opt.fun<.36 or opt.fun>9.4:return params
    axes=Rotation.from_euler('y',yaw,degrees=True).as_matrix()
    mid=central+shift*axes[:,0]
    near=(p-mid)@axes
    muzzle=near[(abs(near[:,0])<105.)&(near[:,1]>-154.)]
    if len(muzzle)<40:return params
    end=muzzle[:,2].max()
    tip_y=float(-np.median(muzzle[muzzle[:,2]>end-12.,1])-mid[1])
    pos=mid+end*axes[:,2];pos[1]=0.
    aligned=Frame(frame.world(pos),frame.axes@axes,frame.scale)
    ev.update(head_yaw=round(float(yaw),3),nose_offset=round(float(shift),3),tip_height=tip_y)
    if shape=='muzzle' and opt.fun>4.5 and abs(yaw)>11.:
        # A turned head can still be pulled toward the shoulders. Anchor
        # the centre plane to the front of the muzzle and the eye sockets.
        from head_relief import facial_plane
        center=aligned.world([0.,-tip_y*.68,-131.])
        cam=Frame(center,aligned.axes,aligned.scale*np.clip(1.42*tip_y,330.,472.))
        focused=facial_plane(parts,cam,.355)
        if focused is not cam:
            corrected=Frame(focused.origin,focused.axes,aligned.scale)
            points=np.vstack([corrected.local(q.xyz) for q in parts])
            near=points[(abs(points[:,0])<126)&(abs(points[:,1])<177)]
            if len(near)>83:
                z=np.max(near[:,2])
                level=np.median(near[near[:,2]>z-12.,1])
                top_y=corrected.local(aligned.origin)[1]
                height=float(top_y-level)
                delta=np.degrees(np.arccos(np.clip(aligned.axes[:,0]@corrected.axes[:,0],-1.,1.)))
                if abs(tip_y-height)<24. and .42<delta<11.4 and 101.<z<161.:
                    ev.update(orbit_adjustment=float(delta),tip_height=height)
                    return Frame(corrected.world([0.,top_y,z]),corrected.axes,aligned.scale),height,shape,ev
    return aligned,tip_y,shape,ev

def surveys(parts,front='auto',up='auto',force=False):
    params=longitudinal(parts,front,up,force)
    if params is None:return None
    return projections(parts,*align_head(parts,params))

def projections(parts,frame,y_tip,shape,ev):
    # Both cameras measure inward from the nose. Left and right projection
    # coordinates share the same nose-to-neck axis for joint evaluation.
    portraits=[]
    wide=570 if shape=='fish' else 432
    top=max(0.,y_tip-293.) if shape=='fish' else 0.
    for sign in (1.,-1.):
        axes=frame.axes@orient([sign,0.,0.],[0.,1.,0.])
        origin=frame.world([0.,-top-wide*.5,-wide*.5])
        camera=Frame(origin,axes,frame.scale)
        shot=render(parts,camera,span=wide,size=(600,600))
        if sign<0:
            shot.rgb=shot.rgb[:,::-1].copy()
            shot.depth=shot.depth[:,::-1].copy()
            shot.owners=shot.owners[:,::-1].copy()
        portraits.append(shot)
    central=.5*(portraits[0].depth+portraits[1].depth)
    valid=(central>0)&(central<500)
    if valid.mean()<.029:return None
    ev.update(side_span=wide,top=top,side_coverage=float(valid.mean()))
    return SideViews(frame,*portraits,y_tip,shape,ev)

def eye_candidates(pair):
    s=pair.left
    pitch=s.pitch
    top=pair.evidence['top']
    yy,xx=np.indices(s.depth.shape)*pitch
    zz=.5*(s.depth+pair.right.depth)
    inside=zz>1.5
    dist=distance_transform_edt(inside)*pitch
    fish=pair.shape=='fish'
    tip=pair.y_tip
    expected_y=tip-top
    lo=max(17.,expected_y-(128. if fish else 242.))
    hi=expected_y+(65. if fish else 6.)
    # Compare orbital sites against bilateral surrounding tissue, at several
    # scales. A dark spot alone would also match a nostril or the ear lining.
    can=(xx>(65. if fish else 33.))&(xx<(390. if fish else 258.))&(yy>=lo)&(yy<hi)&(dist>8.)
    if not np.any(can):return []
    seats=[]
    lum=(.5*s.rgb+.5*pair.right.rgb)@np.array([.28,.52,.2])/255.
    L=lum[inside]
    gain=max(.19,float(np.percentile(L,86)))
    lum=lum/gain
    depth=np.where(inside,zz,0.)
    for rad in ([8.,13.,20.,30.] if fish else [4.3,7.,10.5,15.5,22.]):
        radius=rad/pitch
        fine=gaussian_filter(lum,radius*.46)
        broad=gaussian_filter(lum,radius*1.36)
        contrast=broad-fine
        soft=gaussian_filter(depth,radius*.47)
        large=gaussian_filter(depth,radius*1.14)
        relief=(soft-large)/rad
        # Correct for projected convexity near the silhouette.
        cue=np.maximum(0.,contrast)*2.8+np.minimum(.25,np.maximum(0.,relief))*.66
        inside_eye=can&(dist>rad*1.48)
        cue[~inside_eye]=-2.
        hot=(maximum_filter(cue,size=max(7,int(radius*1.7)))==cue)&(cue>.033)&inside_eye
        for j,i in np.argwhere(hot):
            seats.append([float(cue[j,i]),float(xx[j,i]),float(yy[j,i]+top),float(rad),
                          float(zz[j,i]),float(contrast[j,i]),float(relief[j,i]),float(dist[j,i])])
    candidates=[]
    luminances=[shot.rgb@np.array([.28,.52,.2])/255./gain for shot in (s,pair.right)]
    angles=np.arange(24)*np.pi/12.
    for approx,u,v,rad,w,shade,relief,deep in sorted(seats,reverse=True)[:100]:
        if any(length(np.subtract(pt[1:3],[u,v]))<rad*.48 for pt in candidates):continue
        def at(data,x,y):
            from scipy.ndimage import map_coordinates
            return map_coordinates(data,[(y-top)/pitch,x/pitch],order=1,mode='nearest')
        region=[]
        for shot,center in zip((s,pair.right),luminances):
            def ring(r,data):return at(data,u+rad*r*np.cos(angles),v+rad*r*np.sin(angles))
            valley=ring(.35,center)
            swing=ring(1.7,center)-np.median(valley)
            curvature=ring(.42,shot.depth)-.5*(ring(1.42,shot.depth)+np.roll(ring(1.42,shot.depth),12))
            region.append([float(np.mean(swing)),float(np.quantile(swing,.24)),
                          float(np.quantile(curvature,.31)/rad),float(np.std(valley))])
        tint,roundness,peak,noise=np.minimum(*region)
        eye_colour=np.clip((.64*shade+.25*tint+.4*roundness),0.,.66)
        protrusion=np.clip(.65*peak+.40*relief,-.27,.34)
        x0=150. if fish else np.clip(83.+.17*tip,86.,148.)
        y0=tip-(5. if fish else max(41.,min(93.,tip*.34)))
        shape=np.clip((w-15.)/34.,0.,1.)
        prior=.44*gauss(u-x0,116. if fish else 79.)+.38*gauss(v-y0,87.)+.18*shape
        score=1.43*eye_colour+.49*protrusion+.25*prior-.13*np.clip(noise,0.,1.)
        candidates.append([float(score),u,v,rad,w,round(eye_colour,3),round(protrusion,3),round(deep,1)])
    return sorted(candidates,reverse=True)

def mouth_path(pair,eye):
    """Infer the side crease from a stable lower outline and two camera views.

    Coordinates are measured inward from the snout and down from the crown.
    A beak is much narrower than a muzzle at the leading edge. Its hinge is
    posterior and there is no assumption of two human lip corners.
    """
    from scipy.ndimage import map_coordinates
    tip=pair.y_tip
    s=pair.left
    pitch=s.pitch;top=pair.evidence['top']
    ex,ey,ez=eye
    u=np.arange(0.,min(229.,-ez*1.19+18.),.9)
    v=np.arange(max(top,tip-129.),min(top+len(s.depth)*pitch,tip+143.),.68)
    if len(v)<17 or len(u)<48:raise ValueError('Muzzle is outside the measured portrait.')
    def lookup(data):
        return map_coordinates(data,np.meshgrid((v-top)/pitch,u/pitch,indexing='ij'),order=1,mode='nearest')
    z1=lookup(s.depth);z2=lookup(pair.right.depth)
    depth=.5*(z1+z2)
    inside=(z1>-130.)&(z2>-130.)&(depth>0.)
    width=(np.where(inside,depth,0.)).max(0)
    slim=float(np.median(width[(u>=5.)&(u<=14.)]))
    bill=slim<14.8 and tip<257.
    shape='fish' if pair.shape=='fish' else 'beak' if bill else 'muzzle'
    amplitude=1.49 if shape=='fish' else 1.
    # Leading edge and lower jaw contour. Ignore isolated whisker points.
    valid=inside&(depth>np.maximum(2.,.13*width[None,:]))
    height_y=np.where(valid,v[:,None],np.nan)
    contour=np.max(np.where(valid,v[:,None],-1.),0)
    good=contour>0.
    if good.sum()<26:raise ValueError('The snout does not have a continuous silhouette.')
    contour=np.interp(u,u[good],contour[good])
    contour=gaussian_filter1d(median_filter(contour,size=7),2.8)
    if bill:
        end=float(np.clip(-ez*.84,66.,181.))
        high=float(np.median(contour[(u>17.)&(u<37.)]))
        main0=min(high-7.,tip-3.)
        if slim<6.:main0-=8.
        fall=np.clip((tip+ey)*.18,2.,13.)
        prior=main0-fall*np.clip((u-8.)/max(50.,end),0.,1.)
        prior=np.minimum(prior,contour-3.)
    else:
        end=float(np.clip(-ez*.76,57.,157.))
        if ex>94.:end=max(end,113.)
        # The chin lies below the mouth, but its rear silhouette can also
        # contain fur, a beard or a wattle. Only use the front third.
        front=(u>=24.)&(u<=52.)
        delta=np.clip((np.median(contour[front])-tip)*.65,11.,45.)
        main0=tip+delta
        pivot=np.clip((tip+ey)/max(73.,-ez),.15,1.45)
        prior=main0-(u-27.)*(.24*pivot-.045)
        prior=np.minimum(prior,np.maximum(tip+5.,contour-6.))
    # Retain the useful initial part of a short snout. A detached, very
    # narrow beak requires a separate path on either side of the head.
    finish=max(23,min(len(u)-1,int(end/.9)))
    near=np.maximum(depth,0.)
    z=gaussian_filter(near,1.62)
    lum=.5*(s.rgb.astype(float)+pair.right.rgb)@np.array([.23,.58,.19])/255.
    tone=gaussian_filter(lookup(lum),1.32)
    def centered_dip(field,dy):
        k=max(1,int(dy/.68))
        return np.minimum(np.roll(field,k,axis=0),np.roll(field,-k,axis=0))-field
    groove=np.maximum.reduce([centered_dip(z,t) for t in (3.,6.,9.,13.)])
    dark=np.maximum.reduce([centered_dip(tone,t) for t in (2.6,4.5,7.,11.)])
    curvature=z-gaussian_filter(z,(7.,1.9))
    contrast=gaussian_filter(tone,(7.5,2.))-tone
    score=.56*np.clip(groove,-1.,4.)+4.5*np.clip(dark,-.11,.36)+.45*np.clip(-curvature,-.99,2.3)+3.1*contrast
    score=gaussian_filter(score,(.76,1.3))
    ok=valid&(v[:,None]<contour[None,:]-2.9)
    score[~ok]=-1.
    # A Viterbi path in a narrow corridor. Evaluate both lip texture and
    # actual surface relief, while regularising drops through open nostrils.
    k=31 if bill else int(44*amplitude)
    offsets=np.arange(-k,k+1)*.79
    rows=np.clip(((prior[:,None]+offsets[None,:]-v[0])/.68).round().astype(int),0,len(v)-1)
    gain=score[rows,np.arange(len(u))[:,None]]
    cost=gain*.85-.0027*(offsets[None,:]/amplitude)**2
    back=np.zeros(cost.shape,'i4')
    value=cost[0]
    jump=.41*(offsets[None,:]-offsets[:,None])**2
    for i in range(1,finish+1):
        choices=value[:,None]-jump
        back[i]=choices.argmax(0)
        value=cost[i]+choices.max(0)
    best=int(np.argmax(value));ids=np.zeros(finish+1,'i4')
    for i in range(finish,-1,-1):
        ids[i]=best
        if i:best=int(back[i,best])
    y=gaussian_filter1d(prior[:finish+1]+offsets[ids],3.15)
    # The first few columns often belong only to the nose, and the lip seam
    # should continue behind it rather than hooking up onto its front face.
    start=int(min(finish*.48,10 if bill else 32))
    y[:start]=y[start]
    if shape=='muzzle':
        # A blunt, inclined nose projects above the lip. Continue the observed
        # front slope underneath it instead of cutting through the nasal plane.
        v0=np.max(y[start:min(finish+1,start+21)])
        y[:start]=max(y[start],v0-1.2)
        y=gaussian_filter1d(y,5.5)
    elif bill:y=gaussian_filter1d(y,4.1)
    active=np.arange(start,finish+1)
    response=gain[active,ids[active]]
    depth_quality=float(np.median(response))
    x=u[:finish+1]
    z0=map_coordinates(near,[(y-v[0])/.68,x/.9],order=1,mode='nearest')
    return dict(shape=shape,rail=np.column_stack((x,y)),quality=depth_quality,
                half=float(np.quantile(z0[active],.64)),slim=slim,coverage=float((z0[active]>3.).mean()))

def animal_guides(parts,forward='auto',up='auto',force=False):
    return measured_pair(parts,surveys(parts,forward,up,force),force)

def measured_pair(parts,pair,force=False):
    from orbit import refine_orbit
    if pair is None:return None
    if not force and pair.evidence.get('symmetry_error',0.)>11.7:return None
    candidates=eye_candidates(pair)
    orbit=refine_orbit(parts,pair,candidates)
    if orbit is None or orbit['score']<(.17 if force else .29):return None
    eye=np.array(orbit['center'])
    try:result=mouth_path(pair,eye)
    except ValueError:return None
    if not force and (result['coverage']<.52 or result['half']<3.2):return None
    x,y,z=eye
    origin=np.array([0.,y,z])
    scale=x/18.
    if not 1.<scale<15.:return None
    f=Frame(pair.frame.world(origin),pair.frame.axes,pair.frame.scale*scale)
    shot=render(parts,f)
    profile=result['shape']
    radius=float(np.clip(orbit['radius']/scale,3.,10.))
    aspect=.80 if profile=='beak' else .59 if profile=='muzzle' else .86
    eyes={k:[18.*d,0.,radius,radius*aspect,.0] for k,d in [('L',1.),('R',-1.)]}
    path=result['rail']
    rail=np.column_stack(((-path[:,0]-z)/scale,(-path[:,1]-y)/scale))[::-1]
    half=float(np.clip(result['half']/scale,3.5,25.))
    my=float(np.median(rail[-max(6,len(rail)//3):,1]))
    curve=np.column_stack((np.linspace(-half,half,81),np.full(81,my)))
    ev=dict(pair.evidence,orbital_score=orbit['score'],orbit_relief=orbit['evidence'],orbital_view=orbit['angle'],
            taper=result['slim'],side_coverage=result['coverage'],muzzle_profile=profile)
    confidence=np.clip(.35+.49*orbit['score']+.23*np.clip(result['quality'],.0,1.),.1,.94)
    features=dict(profile='animal',eyes=eyes,scale=1.,nose=[0.,(-pair.y_tip-y)/scale,-z/scale],
                  mouth=[0.,my,half],chin=[0.,my-5.8,-z/scale-8.],curve=curve.tolist(),profile_path=rail.tolist(),
                  quality=dict(strength=result['quality'],coverage=result['coverage']),confidence=float(confidence),
                  evidence=ev,method='Bilateral side and oblique portraits • '+profile)
    from orbit import individual
    individual(parts,f,features)
    from mandible import frontal
    frontal(shot,features)
    return shot,features
