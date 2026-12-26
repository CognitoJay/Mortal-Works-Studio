"""Bilateral, multiscale orbital ellipse selection in matched oblique portraits."""
from __future__ import annotations
from scipy.ndimage import gaussian_filter, maximum_filter, distance_transform_edt, map_coordinates
from scipy.spatial.transform import Rotation
from scipy.signal import fftconvolve
import numpy as np
from raster import render
from surface import Frame,length,gauss,ramp,unit
from landmarks import clay_depth

def rings(photo,radius):
    r=int(np.ceil(radius*1.8))
    y,x=np.mgrid[-r:r+1,-r:r+1]
    d=np.hypot(x,y*1.08)/radius
    outer=gauss(d-1.39,.205);inside=ramp(d,.86,.39);rim=gauss(d-1.,.109)
    outer/=outer.sum();inside/=inside.sum();rim/=rim.sum()
    dark=fftconvolve(photo,outer-inside,mode='same')
    outline=fftconvolve(photo,.56*outer+.44*inside-rim,mode='same')
    return np.maximum(dark,.87*outline)

def refine_orbit(parts,pair,candidates):
    y0=pair.y_tip
    fish=pair.shape=='fish'
    painted=any(p.tex.shape[0]>1 or p.colors is not None for p in parts)
    guess=np.array(candidates[0][1:5]) if candidates else np.array([124.,y0-71.,16.,59.])
    if not painted:guess=np.array([135.,y0*.643,22.,51.])
    look=72. if fish else 52. if painted else 12.
    if painted and guess[0]<110. and not fish:look=36.
    center=np.array([guess[3],-guess[1],-guess[0]])
    photos=[];depths=[]
    span=270. if not fish else 360.
    side=325
    for sign in (1.,-1.):
        axes=pair.frame.axes@Rotation.from_euler('y',sign*look,degrees=True).as_matrix()
        camera=Frame(pair.frame.world(center*[sign,1.,1.]),axes,pair.frame.scale)
        s=render(parts,camera,span=span,size=(side,side))
        if sign>0:base=s
        image=s.rgb.copy() if painted else .63*s.rgb+.37*clay_depth(s)
        if sign<0:
            image=image[:,::-1]
            depth=s.depth[:,::-1]
        else:depth=s.depth
        photos.append((image@np.array([.29,.57,.14]))/255.)
        depths.append(depth)
    scale=base.pitch
    mid=.5*(depths[0]+depths[1])
    valid=(mid>-165)&(abs(depths[0]-depths[1])<28)
    margin=distance_transform_edt(valid)
    if valid.mean()<.064:return None
    lum=.5*(photos[0]+photos[1])
    bright=np.clip(np.percentile(lum[valid],84),.11,1.)
    photo=(lum/bright)**.69
    depth=np.where(valid,mid,-190.)
    # Suppress the silhouette and isolated changes in depth at neck and ears.
    yy,xx=np.indices(photo.shape)
    dx,dy=base.local(xx,yy)
    cf=pair.frame.local(base.frame.world(np.stack((dx,dy,depth),axis=2)))
    ex,ey,ez=cf.transpose(2,0,1)
    bound=valid&(ex>(26 if not fish else 53))&(ex<(156 if not fish else 218))
    bound&=(ey<-21.)&(ey>-y0-(41 if fish else -12))&(ez<-37)&(ez>(-305 if not fish else -437))
    if painted:bound&=(dx*dx+dy*dy<(100 if not fish else 140)**2)
    else:bound&=(abs(ey+.643*y0)<.22*y0)&(abs(ez+128.)<94.)&(ex<99)
    # Depth detail is particularly useful on unpainted stylized eye sockets.
    high=gaussian_filter(depth,1.35)-gaussian_filter(depth,4.4)
    signal=photo+np.clip(high*.038,-.14,.14)
    samples=[]
    for radius in ([5,8,12,16,22,29,37,45] if painted else [12,16,21,25,31,38]):
        rad=radius/scale
        score=rings(signal,rad)
        score[~bound|(margin<rad*1.3)]=-10.
        peaks=score==maximum_filter(score,size=int(rad*.91)+3)
        ids=np.flatnonzero(peaks&(score>.013))
        subset=ids[score.ravel()[ids].argsort()[-29:]]
        for j in subset:
            row,col=np.unravel_index(j,score.shape)
            samples.append((col,row,rad))
    if not samples:return None
    u,v,r=np.array(samples).T
    uu=u[:,None];vv=v[:,None];rr=r[:,None]
    theta=np.linspace(0,2.*np.pi,28,endpoint=False)
    def at(d,q=signal):
        return map_coordinates(q,[vv+rr*np.sin(theta)*d/1.08,uu+rr*np.cos(theta)*d],order=1,mode='nearest')
    inner=.5*(at(.24)+at(.54))
    outer=.5*(at(1.38)+at(1.59))
    rim=np.minimum.reduce([at(.84),at(.96),at(1.08),at(1.20)])
    # Symmetric evidence around a circular boundary is stronger than one
    # dark stroke along the edge of a beak.
    contrast=outer-inner
    edge=.53*inner+.47*outer-rim
    per_angle=np.maximum(contrast,edge)
    uniform=np.minimum(per_angle,np.roll(per_angle,14,axis=1))
    quality=np.mean(np.clip(per_angle,-.16,.45),axis=1)
    radial=np.mean(np.clip(uniform,-.11,.37),axis=1)
    response=np.minimum(.47,quality)*.56+radial*.69
    # Fine circular detail and a local highlight help disambiguate a dark iris
    # from a black feather patch or the shadow beneath a horn.
    detail=np.maximum.reduce([abs(at(.87,photo)-at(.73,photo)),abs(at(1.,photo)-at(.88,photo)),
                             abs(at(1.11,photo)-at(.98,photo)),abs(at(1.23,photo)-at(1.11,photo))])
    rim_score=np.quantile(detail,.32,axis=1)
    depth_center=at(.36,depth)
    rim_depth=at(1.1,depth)
    convex=np.quantile((depth_center+np.roll(depth_center,14,1)-rim_depth-np.roll(rim_depth,14,1))*.5, .32,axis=1)
    sphere=np.clip(convex/(r*scale),-.28,.48)
    pos=cf[v.astype(int),u.astype(int)]
    rel=length(pos-center)
    scale_fit=gauss(np.log((r*scale)/max(7.,guess[2])),.81)
    if painted:
        score=response*.74+.070*gauss(rel,42.)+.041*scale_fit+.023*gauss(pos[:,0]-64.,39.)
        score+=.74*rim_score+.094*sphere
        if not fish:score-=np.maximum(0.,r*scale-21.)*.006
        if candidates and candidates[0][0]>.79:score+=.043*gauss(rel,26.)
        # A pupil may be surrounded by a large dark patch. Within that patch
        # give a small preference to the raised cornea and visible iris rim.
        curvature=np.median(at(.4,depth)-.5*(at(1.25,depth)+np.roll(at(1.25,depth),14,axis=1)),1)
        score+=.139*np.clip(curvature/(r*scale),-.4,.44)
        score+=.213*np.maximum(0.,sphere-.16)*ramp(quality,.15,.25)*ramp(rim_score,.032,.08)
        score+=.105*np.clip(sphere-.04,0.,.44)*ramp(rim_score,.04,.08)
        if candidates and candidates[0][0]>.72 and not fish:score+=.093*gauss(rel,16.)
    else:
        score=response+.123*gauss(rel,51.)+.091*scale_fit+.08*gauss(pos[:,0]-46.,22.)+rim_score*1.87+.086*sphere
        score+=.14*gauss(pos[:,1]+.71*y0,26.)+.05*gauss(r*scale-25.,7.)
    i=int(np.argmax(score))
    ranked=np.column_stack((score,u,v,r*scale,quality,radial,rim_score,sphere,pos))[np.argsort(-score)]
    selected=pos[i]
    rad=r[i]*scale
    return dict(center=selected.tolist(),radius=float(rad),score=round(float(score[i]),4),evidence=round(float(response[i]),4),angle=look,
                front=base,display=[int(u[i]),int(v[i]),float(r[i])],matches=ranked[:26])

def local_socket(survey,painted=True,round_eye=False,fine=False):
    """Measure the iris rim or sculpted socket in one oblique view.

    The initial binocular estimate can run between the two projected eye
    centres on an asymmetric or rolled head. Fine alignment uses a separate
    aperture for each side. Coordinates use a reference half-width of 8.35.
    """
    step=survey.pitch
    light=(survey.rgb@np.array([.28,.59,.13]))/255.
    d=survey.depth
    valid=np.isfinite(d)&(d>-46.)&(d<46.)
    if valid.mean()<.2:return
    surface=gaussian_filter(np.clip(d,-45.,45.),.68)
    high=surface-gaussian_filter(surface,.88/step)
    signal=(light-gaussian_filter(light,1.32/step)) if painted else high
    scale=np.clip(np.percentile(abs(signal[valid]),84.),.015,.091)
    edge=abs(signal/scale)+np.clip(-high/.29,-.35,1.05)
    edge=gaussian_filter(np.clip(edge,0.,4.),.53/step)
    lum=gaussian_filter(light,.36/step)
    dist=distance_transform_edt(valid)*step
    y,x=np.mgrid[-6.:6.1:.82,-12.:12.1:.82]
    iy,ix=y.ravel(),x.ravel()
    theta=np.arange(32)*np.pi/16.
    co=np.cos(theta);si=np.sin(theta)
    winner=None
    for aspect in ([.86,1.] if round_eye or not painted else [.57,.76,.94]):
        scales=[5.6,7.,8.55,10.2,12.1,14.6]
        if fine:scales=[2.65,3.35,4.06,4.85,*scales]
        for rad in scales:
            u,v=survey.pixels(ix,iy)
            ok=map_coordinates(dist,[v,u],order=1,mode='nearest')>rad*1.1
            if not ok.any():continue
            px=u[ok,None];py=v[ok,None]
            def pull(image,k):
                return map_coordinates(image,[py-k*rad*aspect*si/step,px+k*rad*co/step],order=1,mode='nearest')
            rim=.6*pull(edge,1.)+.20*(pull(edge,.88)+pull(edge,1.12))
            # Reward a continuous rim, especially opposite edges rather
            # than one high-contrast strand of fur or an eyebrow.
            balance=np.minimum(rim,np.roll(rim,16,1))
            outline=.46*rim.mean(1)+.54*balance.mean(1)
            if painted:
                diff=(pull(lum,1.31)-pull(lum,.57))
                contrast=np.mean(np.clip(diff,-.2,.4),1)
                outline+=1.89*contrast
                outline+=.86*np.minimum(np.mean(diff,1),np.quantile(diff,.31,1))
            local=gauss(ix[ok],8.1)*gauss(iy[ok],5.9)
            prior=gauss(np.log(rad/8.65),.44)
            score=outline+.51*local+.29*prior
            best=int(np.argmax(score))
            if winner is None or score[best]>winner[0]:
                winner=(float(score[best]),float(ix[ok][best]),float(iy[ok][best]),rad,aspect)
    return winner

def individual(parts,frame,f):
    view=float(f['evidence']['orbital_view'])
    profile=f['evidence']['muzzle_profile']
    paint=any(p.tex.shape[0]>1 or p.colors is not None for p in parts)
    extra={}
    for short,sgn in [('L',1.),('R',-1.)]:
        x,y,r,h,slope=f['eyes'][short]
        ratio=r/8.35
        rot=Rotation.from_euler('y',sgn*view,degrees=True).as_matrix()
        orb=Frame(frame.world([x,y,0.]),frame.axes@rot,frame.scale*ratio)
        sub=render(parts,orb,span=53.,size=(240,240))
        score=local_socket(sub,paint,profile in ('beak','fish'))
        if score is None or score[0]<1.12:continue
        confidence,dx,dy,rad,aspect=score
        # Refuse extreme excursions toward the snout on low-contrast scans.
        direction=np.array([dx,dy,0.])@rot.T
        point=np.array([x,y,0.])+ratio*direction
        if sgn*point[0]<6 or abs(dy)>7:continue
        size=ratio*rad
        if paint and profile!='fish':
            size=max(size,.78*r,3.65 if profile!='beak' else 3.33)
            if confidence<1.92:size=max(size,r)
        f['eyes'][short]=[float(point[0]),float(point[1]),size,size*aspect,slope]
        extra[short]=float(point[2])
    f['orbit_depth']=extra
    if paint and profile=='muzzle':
        refine_mask(parts,frame,f)

def refine_mask(parts,frame,f):
    """A large dark fur patch can surround a much smaller pair of eyes.

    Only accept a second, finer measurement if the broad estimate is
    implausibly large and the two visible rims agree on the correction.
    """
    if min(s[2] for s in f['eyes'].values())<7.83:return
    candidate={}
    for key,sign in (('R',-1),('L',1)):
        x,y,w,h,slope=f['eyes'][key]
        z=f.get('orbit_depth',{}).get(key,0.)
        angle=sign*f['evidence']['orbital_view']
        basis=Rotation.from_euler('y',angle,degrees=True).as_matrix()
        ratio=w/8.35
        center=np.array([x,y,z])
        orb=Frame(frame.world(center),frame.axes@basis,frame.scale*ratio)
        survey=render(parts,orb,span=45.,size=(320,320))
        match=local_socket(survey,fine=True)
        if match is None:return
        confidence,dx,dy,r,aspect=match
        if confidence<1.9 or not 2.98<=r<=5.6 or abs(dx)>7.6 or abs(dy)>4.9:return
        pos=center+ratio*(np.array([dx,dy,0.])@basis.T)
        if sign*pos[0]<10.:return
        candidate[key]=(pos,ratio*r,aspect)
    (p,r,h),(q,s,k)=candidate.values()
    if abs(p[1]-q[1])>max(r,s)*.94 or abs(np.log(r/s))>.247 or abs(h-k)>.22:return
    for key,(center,r,aspect) in candidate.items():
        radius=max(3.5,r*1.136)
        f['eyes'][key]=[float(center[0]),float(center[1]),float(radius),float(radius*aspect),0.]
        f['orbit_depth'][key]=float(center[2])
    f['evidence']['inner_eye_rim']=True
