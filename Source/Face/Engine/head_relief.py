"""Landmark recovery for detached heads with unreliable human predictions."""
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.spatial import cKDTree
from surface import Frame,length,unit,bounds
from raster import render
from anatomy import geometry,plate
from portrait_plane import bases,refine
from profile_view import projections,measured_pair
from orientation import working_view,restore
from landmarks import locate,measure_human

def roll(cam,degrees):
    return Frame(cam.origin,cam.axes@Rotation.from_euler('x',degrees,degrees=True).as_matrix(),cam.scale)

def facial_plane(parts,cam,depth):
    x=np.vstack([cam.local(q.xyz) for q in parts])
    n=np.vstack([q.n@cam.axes for q in parts])
    keep=(x[:,2]>x[:,2].max()-depth)&(abs(x[:,0])<.35)
    if keep.sum()<300:return cam
    u,h,score=refine(cKDTree(x[keep]),n[keep],np.array([1.,0.,0.]),0.)
    if u[0]<.975 or abs(h)>.09 or score<.32:return cam
    right=cam.axes@u
    z=unit(np.cross(right,cam.axes[:,1]))
    return Frame(cam.world(h*u),np.column_stack((right,np.cross(z,right),z)),cam.scale)

def muzzle(parts,cam,ev):
    fields=facial_plane(parts,cam,.355)
    best=None
    for offset in ([0.,6.,-6.] if ev.get('open_mask') else [6.,-3.,15.]):
        camera=roll(fields,offset)
        v=np.vstack([camera.local(q.xyz) for q in parts])
        z=v[:,2];y=v[:,1]
        height=y.max()-np.median(y[z>z.max()-.015])
        if not .21<height<1.36:continue
        pitch=height/291.
        a=Frame(camera.world([0.,y.max(),z.max()]),camera.axes,cam.scale*pitch)
        t=float((y.max()-np.median(y[z>z.max()-12.*pitch]))/pitch)
        pair=projections(parts,a,t,'muzzle',dict(ev,tip_height=t))
        pair_fit=measured_pair(parts,pair)
        if not pair_fit:continue
        s,f=pair_fit
        score=f['evidence']['orbital_score']
        if score<.405 or f['nose'][2]<15. or f['mouth'][1]>-7.:continue
        if not .0032<s.frame.scale/cam.scale<.021:continue
        if f['quality']['coverage']<.69:continue
        value=score+.09*np.clip(f['quality']['strength'],0.,1.)-.0018*abs(offset)
        if best is None or value>best[0]:best=value,pair_fit
        if score>.75:break
    return best[1] if best else None

def mechanical(parts,cam,ev,detector):
    views=working_view(parts,cam.axes)
    match=locate(views,detector,'+Z','+Y')
    if not match or match.evidence.get('additional_faces'):return
    d=cam.local(cam.axes@match.frame.origin)
    if abs(d[0])>.066:return
    d[0]=0.
    direct=Frame(cam.world(d),cam.axes,match.frame.scale)
    shot=render(parts,direct)
    if plate(shot)<.40:return
    data=dict(match.evidence,reflection_error=ev['reflection_error'])
    fit=geometry(parts,shot,data,'robot')
    if fit is None:return
    s,f=fit
    if f['evidence']['plate_fraction']<.37 or f['evidence']['eye_relief']<.39:return
    return fit

def recessed(parts,cam,ev):
    # A bilateral brow overhang and a strong horizontal lip crease.
    # Estimate initial scale from the projecting central lower face,
    # then use the measured socket spacing as scale for all controls.
    best=None
    for offset in [0.,9.,-8.,17.]:
        view=roll(cam,offset)
        v=np.vstack([view.local(q.xyz) for q in parts])
        x,y,z=v.T
        mask=(z>z.max()-.044)&(abs(x)<.18)
        if mask.sum()<8:continue
        tip=np.median(y[mask])
        height=y.max()-tip
        if not .265<height<1.12:continue
        unit=height/(72. if ev.get('open_mask') else 91.)
        frame=Frame(view.world([0.,tip+26.*unit,z.max()-14.*unit]),view.axes,unit*view.scale)
        shot=render(parts,frame)
        try:fit=geometry(parts,shot,ev,'monster')
        except ValueError:continue
        if fit is None:continue
        s,f=fit
        orbit=f['evidence']['eye_relief']
        seam=f['quality']['score']
        spacing=s.frame.scale/frame.scale
        my=f['mouth'][1]
        if not (.68<spacing<1.39 and orbit>3.6 and seam>.73 and -43.<my<-19.):continue
        if f['quality']['paired_depth']<.29:continue
        rank=min(6.,orbit)*.41+min(4.,seam)*.53-1.47*abs(np.log(spacing))-.035*abs(my+30.)-.012*abs(offset)
        if best is None or rank>best[0]:best=rank,fit
        if orbit>6.2 and seam>2.1 and abs(spacing-1.)<.12:break
    return best[1] if best else None

def human(parts,cam,detector):
    q=working_view(parts,cam.axes)
    found=locate(q,detector,'+Z','+Y')
    if not found or found.score<.73 or found.evidence.get('additional_faces'):return
    if abs(cam.local(cam.axes@found.frame.origin)[0])>.054:return
    s=render(q,found.frame)
    f=measure_human(s,found)
    if f['nose'][2]<6.8 or f['quality']['strength']<.12:return
    if found.evidence.get('consensus',0)<2 and f['quality']['strength']<.41:return
    return restore(parts,s,f,cam.axes,'bilateral camera',found.score)

def scan_lips(parts,cam,detector):
    best=None
    for degrees in (0.,-6.,5.,-10.):
        fit=human(parts,roll(cam,degrees),detector)
        if not fit:continue
        s,f=fit
        mx,my,w=f['mouth']
        nx,ny,nz=f['nose']
        gap=ny-my
        if not 6.7<gap<32. or abs(nx-mx)>7.5:continue
        strength=f['quality']['strength']
        confirmations=f['evidence'].get('consensus',0)
        value=min(1.,strength)+.14*min(2,confirmations)-.015*abs(degrees)-.032*abs(gap-16.)
        if best is None or value>best[0]:best=value,fit
        if strength>.53 and confirmations>1 and gap>12.:break
    return best[1] if best else None

def search(parts,detector,profile):
    rows=sorted(bases(parts),key=lambda q:-q[0])
    if not rows:return
    rank,cam,score,flat,half,full,t,mask=rows[0]
    if rank<.87:return
    ev=dict(reflection_error=round(1.-score,4),registration=round(score,4),open_mask=bool(mask))
    fit=None
    if profile in ('auto','robot') and full>.18:
        for val,plane,_,density,aperture,width,_,_ in sorted(rows[:4],key=lambda q:-q[0] if mask else -q[3]):
            if width<.18 or density<.026:continue
            fit=mechanical(parts,plane,ev,detector)
            if fit:break
    if not fit and profile in ('auto','monster') and full>.115:
        fit=recessed(parts,cam,ev)
        if not fit:
            # The lower jaw can become the most prominent surface when the
            # mouth is wide open. Confirm a second view against a real rim.
            from parted import perimeter
            for score2,basis,_,_,_,breadth,_,_ in rows[1:3]:
                if score2<rank-.15 or breadth<.115:continue
                candidate=recessed(parts,basis,ev)
                if not candidate:continue
                survey,shape=candidate
                if any(perimeter(survey.frame.local(p.xyz),p.tri,shape) is not None
                       for p in parts if len(p.xyz)>350):
                    fit=candidate
                    break
    alternative=None
    if fit and mask and profile=='auto' and fit[1]['profile']=='monster':
        shape=fit[1]
        if shape['quality']['strength']<.47 or shape['evidence']['eye_relief']<4.9:
            alternative,fit=fit,None
    if not fit and profile in ('auto','human'):
        # The centre plane constrains yaw even when the initial camera
        # picked out a cheek or hairpiece on the tilted surface.
        fit=scan_lips(parts,cam,detector) if mask else human(parts,roll(cam,5.),detector)
    if not fit and mask and profile in ('auto','human'):
        fit=scan_lips(parts,Frame(cam.origin,cam.axes@np.diag([-1.,-1.,1.]),cam.scale),detector)
    if not fit and alternative:fit=alternative
    if not fit and profile in ('auto','animal') and full<.195 and half<.162:
        fit=muzzle(parts,cam,ev)
    if fit:
        fit[1]['evidence'].update(alignment='bilateral portrait',registration=round(score,4))
        return fit
