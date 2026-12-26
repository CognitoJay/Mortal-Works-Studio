"""Fitted eyes for static sockets without altering the original material.

A continuous corneal patch and two articulated margins meet precisely in
face space. The iris is carried by the interior of the patch. Its limbus
and pupil move beneath the margins while the corners remain attached.
"""
import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_filter1d,maximum_filter
from scipy.spatial import cKDTree
from surface import unit,length,ramp,gauss,column
from attachments import attach
from pigment import palette
from solve import add
from eyes import shifts

def inspect_paint(s,f,metrics,tex):
    """Keep a clear, mobile painted gaze. A blurred or collapsed pupil on
    a few large polygons cannot follow the sockets independently. Use the
    same treatment and a common hue for the pair. Never cover an authored
    blink, a lone eye, or a side-mounted eye by this heuristic.
    """
    if f.get('profile')!='human' or f.get('oblique') or f.get('single_eye'):return None
    if any(metrics.get(k,{}).get('mode')!='Fused surface approximation' for k in 'RL'):return None
    u,t=np.meshgrid(np.linspace(-1.05,1.05,68),np.linspace(-.67,.67,36))
    center=(abs(u)<.296)&(abs(t)<.149)
    white=(abs(u)<.78)&(abs(u)>.34)&(abs(t)<.14)
    interior=(abs(u)<.7)&(abs(t)<.26)
    ring=(abs(u)<.31)&(abs(u)>.107)&(abs(t)<.151)
    samples=[]
    for k in 'RL':
        ex,ey,w,h,slope=f['eyes'][k]
        if not 5.4<=w<=11.4 or not .15<=h/w<.495:return None
        x=ex+u*w;y=ey+t*w+slope*u*w
        colors=np.stack([s.sample(x,y,tex[:,:,i]) for i in range(3)],axis=2)
        lum=colors@np.array([.299,.587,.114])
        contrast=float(np.quantile(lum[white],.77)-np.quantile(lum[center],.2))
        sharp=float(np.quantile(np.hypot(*np.gradient(lum))[interior],.86))
        bright=np.quantile(lum[white],.8)
        band=colors[ring & (lum>np.quantile(lum[ring],.18)) & (lum<max(.2,bright*.87))]
        iris=np.median(band,axis=0) if len(band)>7 else np.median(colors[center],axis=0)
        rows=metrics[k].get('supported_rows',0)
        metrics[k].update(paint_contrast=round(contrast,4),edge_detail=round(sharp,4))
        lo,hi=np.quantile(lum[:,abs(u[0])<.8],[.10,.90],axis=1)
        dy=t[:,0]*w
        focus=np.maximum(hi-lo-.04,0.)**1.42*np.exp(-.5*(dy/(w*.46))**4)
        location=np.clip(float(focus@dy)/max(.16,focus.sum()),-w*.288,w*.202)
        samples.append((contrast,sharp,rows,h/w,*iris,location))
    pair=np.array(samples)
    contrast,sharp,rows,aspect,r,g,b,average=pair.mean(axis=0)
    # A small aperture can be an expression. Combine size with texture
    # detail and vertex support before changing its treatment.
    coarse=rows<112 and (sharp<.128 or contrast<.35 or aspect<.265)
    soft=sharp<.093 and (contrast<.3 or aspect<.243)
    distorted=aspect<.255 and sharp<.116 and contrast<.324
    if not (coarse or soft or distorted):return None
    hue='umber' if r-g>.04 and r-b>.045 else ('hazel' if g-b>.035 else 'slate')
    # Prevent a warped UV island on just one side from shifting the entire eye.
    shift={k:float(.61*average+.31*row[-1]) for k,row in zip('RL',samples)}
    return dict(hue=hue,detail='coarse' if coarse else 'limited contrast',shift=shift)

def eye_map(profile,sign,aspect,hue):
    """Bake a small original iris texture in linear light."""
    y,x=np.mgrid[-1.:1.:256j,-1.:1.:512j]
    x=x+sign*.024
    y=y*aspect-.024
    radius=dict(human=.429,monster=.509,animal=.693)[profile]
    r=np.hypot(x,y)/radius
    angle=np.arctan2(y,x)
    # Radial striations, a dark limbus and a warmer, irregular collarette.
    vein=angle+.014*np.sin(17*angle+1.1*r)+.03*np.sin(4*angle-2.7*r)
    fiber=.088*np.sin(135*vein)+.092*np.cos(83*vein-8*r)+.12*np.cos(41*angle+3*r)
    inner=.59+.048*np.sin(15*angle)+.016*np.cos(46*vein)
    amber=ramp(r,inner+.13,inner-.04)*(.87 if hue in ('gold','umber') else .28)
    tint={'umber':[.19,.086,.044],'slate':[.076,.156,.186],'gold':[.47,.212,.039],
          'hazel':[.151,.18,.089],'blue':[.065,.167,.25]}[hue]
    tone=(1.-amber[...,None]) * tint+amber[...,None]*[.234,.125,.053]
    iris=tone*((.71+fiber+.41*gauss(r-.71,.13))*(1.-.44*y/radius))[...,None]
    dark=np.array([.005,.006,.008])
    iris=dark+(iris-dark)*ramp(r,1.,.792)[...,None]
    pupil=np.hypot(x*(1.7 if profile=='monster' else 1.),y)/radius
    iris=dark*.34+(iris-dark*.34)*ramp(pupil,.392,.455)[...,None]
    sclera=np.array([.485,.466,.429]) if profile=='human' else np.array([.43,.375,.295])
    white=sclera*(.931-.52*ramp(abs(x),.25,.91))[...,None]
    color=white+(iris-white)*ramp(r,1.026,.983)[...,None]
    shadow=1.-.665*ramp(y/aspect,.095,.75)-.18*ramp(-y/aspect,.31,.81)
    color*=shadow[...,None]
    for px,py,sx,sy,b in [(-.122,.14,.059,.046,.82),(-.039,.185,.022,.027,.48),(.16,-.14,.075,.026,.14)]:
        dist=np.hypot((x-px)/sx,(y-py)/sy)
        glare=ramp(dist,1.17,.57)*b+.07*gauss(dist,1.62)
        color+=glare[...,None]*[.91,.964,1.]
    return np.clip(color,0.,1.)

def triangles(rows,cols,flip=False):
    a=(np.arange(rows-1)[:,None]*cols+np.arange(cols-1)).ravel()
    t=np.vstack((np.column_stack((a,a+1,a+cols)),np.column_stack((a+1,a+cols+1,a+cols))))
    return t[:,::-1] if flip else t

def shading(xyz,sign=1.):
    a=gaussian_filter(xyz,(1.5,1.8,0.),mode='nearest')
    return unit(sign*np.cross(np.gradient(a,axis=1),np.gradient(a,axis=0))).reshape(-1,3)

def clear_motion(a,fields,key,helper,v,axes,side,pos,edge,turn):
    """Fit moving folds to the actual deformed orbital surface.

    Barycentric depth from the local triangles catches large brow and
    cheek faces that nearest-vertex weights can overlook on coarse scans.
    """
    from scipy.ndimage import map_coordinates
    from surface import triangles
    from raster import raster
    tri=triangles(a,a.primitive(*key))
    lo=pos.min(axis=0)-[9.,11.,9.]
    hi=pos.max(axis=0)+[9.,11.,9.]
    near=((v>=lo)&(v<=hi)).all(1)
    tri=tri[near[tri].any(1)]
    if not len(tri):return
    ids,indices=np.unique(tri.ravel(),return_inverse=True)
    indices=indices.reshape(-1,3).astype('i4')
    inv=np.linalg.inv(axes)
    uv=np.zeros((len(ids),2),'f4')
    tex=np.zeros((1,1,3),'u1')
    tint=np.ones((len(ids),3),'f4')
    pitch=.147
    shape=np.ceil((hi[:2]-lo[:2])/pitch).astype(int)[::-1]
    img=np.empty((*shape,3),'u1')
    mask=np.empty(shape,'i4')
    z=np.empty(shape,'f4')
    # Preserve the outer transition into the scan and both common edges.
    weight=turn*ramp(edge,.711,.498)*ramp(edge,-.035,.106)
    active=np.tile(weight,(2,1)).ravel()
    rows=np.arange(len(pos))
    labels=['browDown'+side,'browInnerUp','browOuterUp'+side,'eyeWide'+side,'eyeSquint'+side,
            'cheekSquint'+side,'noseSneer'+side,'mouthSmile'+side]
    from performance import PRESETS,composed
    # Check combinations as well as individual motions. For instance,
    # upper-lid retraction and the two brow lifts share an orbital ridge.
    motions=[{label:1.} for label in labels]
    for pose in ['Surprise','Anger','Disgust','Laugh','Smile']:
        motions.append({k:w for k,w in composed(PRESETS[pose]).items() if k in labels})
    for motion in motions:
        available={k:w for k,w in motion.items() if helper in fields.get(k,{}) and
                   key in fields[k] and hasattr(fields[k][key],'at')}
        if not available:continue
        delta=sum(fields[k][key].at(ids)*w for k,w in available.items())@inv
        if length(delta).max()<.04:continue
        shift=sum(fields[k][helper].at(rows)*w for k,w in available.items())@inv
        missing=np.zeros(len(pos))
        for value in (.51,1.):
            q=v[ids]+value*delta
            q[:,:2]=(q[:,:2]-lo[:2])/pitch
            z.fill(-1.e6)
            raster(q.astype('f4'),indices,z,img,uv,tex,tint,mask,0)
            live=pos+value*shift
            samples=map_coordinates(z,((live[:,:2]-lo[:2])/pitch).T[::-1],order=1,mode='nearest')
            missing=np.maximum(missing,(samples+.325-live[:,2])/value)
        if (missing*active).max()<.015:continue
        local=np.clip(missing,0.,1.97).reshape(2,*weight.shape)
        local=maximum_filter(local,size=(1,3,3))
        correction=gaussian_filter(local,(0.,1.24,1.44)).ravel()*active
        mass=sum(w*w for w in available.values())
        for label,w in available.items():
            add(fields,label,helper,len(rows),rows,correction[:,None]*axes[2]*(w/mass),combine=True)

def fit_eye(a,fields,key,v,axes,s,f,metrics,side,short,sign,depth,base,tex,painted,paint=None,test=False):
    ex,ey,w,h,slope=f['eyes'][short]
    profile=f.get('profile','human')
    animal=profile=='animal'
    monster=profile=='monster'
    w=float(np.clip(w,5.,11.8))
    portrait=painted and profile=='human'
    h=float(np.clip(h,.243*w if portrait else .298*w,.58*w) if not animal else np.clip(h,.54*w,.86*w))
    slope=float(np.clip(slope,-.4,.4))
    if portrait:
        if paint:ey+=paint['shift'][short]
        # Preserve the narrow apertures on older or deep-set eyes. Average
        # only the width and tilt of the pair, not their measured positions.
        other=f['eyes'].get('R' if short=='L' else 'L')
        if other is not None:
            slope=.7*slope-.3*other[4]
            w=.78*w+.22*other[2]
        h=max(.247*w,h*.95)
    if not painted and not animal:ey-=min(.79,.09*w)
    hue=f.get('iris','auto')
    if hue=='auto' and paint:hue=paint['hue']
    if hue=='auto':hue='gold' if monster else ('umber' if animal else 'slate')
    # Estimate a smooth convex cornea fitted to the measured socket, using
    # the horizontal meridian to avoid accidentally fitting the brow ridge.
    station=np.linspace(-1.4,1.4,147)
    x0=ex+station*w
    center=ey+slope*station*w
    d0=s.sample(x0,center,depth)
    inner=abs(station)<.76
    if not np.isfinite(d0).all() or np.ptp(d0[inner])>13.:return False
    line=gaussian_filter1d(d0,7.8)
    line+=np.clip(np.percentile((d0-line)[inner],93.),.0,1.13)
    def zpos(x,y):
        u=(x-ex)/w
        dy=y-ey-slope*(x-ex)
        est=np.interp(u,station,line)+.29+w*.128*(1.-u*u)-.5*dy*dy/(w*1.51)
        origin=s.sample(x,y,depth)
        return np.maximum(est,np.minimum(est+1.15,origin+.21))
    def span(u):
        return np.maximum(.0004,1.-u*u)**(.54 if animal else .709)
    def centerline(u):
        return ey+slope*u*w+.21*u*sign-.17*(1.-u*u)
    def margin(u,upper):
        return centerline(u)+span(u)*h*((1.12 if upper else -.88)-.118*u*sign)
    # The clear aperture is surrounded by a shaded limbal border. Its
    # extra height is hidden beneath the lids and supplies the wide pose.
    cols=65;rows=33
    u,t=np.meshgrid(np.linspace(-1.,1.,cols),np.linspace(-1.,1.,rows))
    x=ex+u*w
    amp=h*1.21*span(u)
    y=centerline(u)+amp*(t+.094-.088*u*sign)
    z=zpos(x,y)
    z-=ramp(abs(u),.925,1.)*1.19+ramp(abs(t),.818,1.)*1.32
    ball=np.stack((x,y,z),axis=2)
    ids=np.flatnonzero((abs(v[:,0]-ex)<w+7)&(abs(v[:,1]-ey)<h+10)&(v[:,2]>f['nose'][2]-51))
    if len(ids)<12 or np.ptp(z)>22:return False
    tree=cKDTree(v[ids])
    def nearest(q):
        d,idx=tree.query(q.reshape(-1,3),k=5)
        mass=1./np.maximum(d,.34)**2
        return ids[idx],mass/mass.sum(axis=1,keepdims=True)
    nn,mass=nearest(ball)
    if np.median(np.linalg.norm(v[nn[:,0]]-ball.reshape(-1,3),axis=1))>5.:return False
    if test:return True
    # Keep one source of gaze. Moving a painted patch and the underlying
    # sculpt as well would stretch the surrounding skin twice.
    blink='eyeBlink'+side
    for name,_,_ in shifts(side):fields.get(name,{}).pop(key,None)
    lens=attach(a,key,v,axes,'Iris '+side,ball.reshape(-1,3),triangles(rows,cols),[1.,1.,1.],.38,
                inherit=nn[:,0],shading=shading(ball))
    prim=a.primitive(*lens)
    height=h*1.54
    uv=np.column_stack((.5+u.ravel()*.5,.5+(y-centerline(u)).ravel()/(2.*height)))
    table=eye_map(profile,sign,height/w,hue)
    if painted:
        # Temper the whites on a photographed albedo or a shaded scan.
        # Leave the glints brighter than the surrounding corneal surface.
        value=np.clip(np.mean(base)*.91+.194,.52,.94)
        if portrait:value=.6*value+.32*np.mean(base)
        table*=value+(1.-value)*ramp(table,.47,.89)
    prim['attributes']['TEXCOORD_0'],pbr=palette(a,table,uv,.38,'Eye '+side)
    a.doc['materials'][prim['material']]['pbrMetallicRoughness']=pbr
    def drive(name,part,delta):
        value=delta.reshape(-1,3)@axes
        add(fields,name,part,len(value),np.arange(len(value)),value)
    def follow(part,neighbors,weights):
        for name,refs in fields.items():
            if key not in refs or name.startswith(('eyeLook','eyeBlink')) or not hasattr(refs[key],'at'):continue
            data=refs[key].at(neighbors.ravel()).reshape(len(neighbors),-1,3)
            offset=(data*weights[...,None]).sum(1)
            if not offset.any():continue
            # Keep the eyeball rigid. A smile or cheek lift acts on the
            # surrounding orbital tissue. Only the outer lid follows the
            # skin directly. The wet margin slides across the eye instead.
            offset=gaussian_filter(offset.reshape(2,rows,cols,3),(0.,2.8,3.5,0.))
            offset*=ramp(t,.14,.81 if portrait else .87)[None,:,:,None]
            offset=offset.reshape(-1,3)
            weight={'eyeSquint'+side:.392,'cheekSquint'+side:.248,'eyeWide'+side:-.157}.get(name,0.)
            if weight:
                roll=closed-pos
                roll[:rows*cols]*=.56
                offset+=weight*(roll@axes)
            add(fields,name,part,len(neighbors),np.arange(len(neighbors)),offset)
    for name,dx,dy in shifts(side):
        nx=u+dx*.296*ramp(abs(u),1.,.237)
        nt=t+dy*.388*ramp(abs(t),1.,.115)
        ax=ex+nx*w
        ay=centerline(nx)+h*1.21*span(nx)*(nt+.094-.088*nx*sign)
        az=zpos(ax,ay)-ramp(abs(nx),.925,1.)*1.19-ramp(abs(nt),.818,1.)*1.32
        moved=np.stack((ax,ay,az),axis=2)
        drive(name,lens,moved-ball)
        fields[name][lens].normal_override=unit(shading(moved)@np.linalg.inv(axes).T)
    tuck=np.zeros_like(ball)
    tuck[:,:,2]=-(1.055+2.26*ramp(abs(t),.26,.94)+.69*ramp(abs(u),.64,.93))
    if animal:tuck[:,:,2]-=.24+.38*ramp(abs(u)+abs(t),.83,1.33)
    if portrait:tuck[:,:,2]-=.64+.53*ramp(abs(u)+abs(t),.73,1.26)
    drive(blink,lens,tuck)
    # Articulated skin folds. Both margins surround the corneal patch and
    # slide to the same curved seam. Make room along the entire swept path.
    cols=77;rows=19
    extent=1.32 if portrait else 1.18
    u,t=np.meshgrid(np.linspace(-extent,extent,cols),np.linspace(0.,1.,rows))
    x=ex+u*w
    central=centerline(u)
    turn=ramp(abs(u),extent,.95 if portrait else .89)
    guide=np.clip(u,-1.,1.)
    pos=[];closed=[];faces=[];tints=[];start=[];end=[]
    for upper in (True,False):
        direction=1. if upper else -1.
        gap=margin(guide,upper)-centerline(guide)
        rest=central+gap
        edge=central+gap+direction*((4.65 if upper else 5.06)+h*.51 if portrait else 3.4+h*.55)
        mid=central-h*.23*span(guide)-direction*.037
        y0=(1.-t)*rest+t*edge
        y1=(1.-t)*mid+t*edge
        def wrap(y,travel=0.):
            skin=s.sample(x,y,depth)
            active=turn*ramp(t,.928,.31)
            inner=np.maximum(skin+.12,zpos(x,y)+.255)
            front=skin-.31+(inner-skin+.31)*active+.23*gauss(t-.14,.18)*turn
            front-=.45*travel*active
            if portrait:
                band=turn*ramp(t,.946,.58)
                front=np.maximum(front,skin-.28+.70*band+.14*gauss(t-.19,.19)*turn)
            return gaussian_filter(front,(.73,1.06))
        z0=wrap(y0)
        z1=wrap(y1,1.)
        extra=np.zeros_like(z1)
        for step in (.37,.58,.75,1.):
            target=zpos(x,y0+step*(y1-y0))+.11-.61*step*span(guide)
            extra=np.maximum(extra,(target-z0)/step-(z1-z0))
        z1+=np.minimum(1.18,gaussian_filter(extra,(1.1,1.5)))*turn*ramp(t,.49,.16)
        z1=np.maximum(z1,s.sample(x,y1,depth)-.68+.75*ramp(t,.85,.32)*turn)
        if portrait:
            # The chord between the open and shut margins can intersect
            # a high upper crease. Fit a shallow envelope to both endpoints.
            clearance=np.zeros_like(z1)
            for step in (0.,.18,.36,.5,.68,.86,1.):
                actual=s.sample(x,y0+step*(y1-y0),s.depth)
                clearance=np.maximum(clearance,actual+.48-(z0+step*(z1-z0)))
            skin_band=maximum_filter(clearance,size=(3,3))
            pad=np.clip(gaussian_filter(skin_band,(.84,1.02))+.075,0.,1.89)*turn*ramp(t,.76,.49)
            z0+=pad
            z1+=pad
        neutral=np.stack((x,y0,z0),axis=2)
        goal=np.stack((x,y1,z1),axis=2)
        pos.append(neutral.reshape(-1,3));closed.append(goal.reshape(-1,3))
        start.append(shading(neutral,direction));end.append(shading(goal,direction))
        site=central+direction*np.maximum(abs(gap)+1.4,abs(y0-central))
        shade=np.stack([s.sample(x,site,tex[:,:,k]) for k in range(3)],axis=2)
        tint=.65*np.clip(gaussian_filter(shade,(1.6,2.2,0.)),base*.62,base*1.26)+.35*base
        if portrait:
            # Sample the cheek or upper orbital fold beyond the textured
            # pupil. Blend back into the real albedo near the outer seam.
            site=central+direction*np.maximum(abs(y0-central),np.maximum(abs(gap)+2.48,h+2.88))
            shade=np.stack([s.sample(x,site,tex[:,:,k]) for k in range(3)],axis=2)
            medium=np.clip(gaussian_filter(shade,(1.44,3.1,0.)),base*.70,base*1.22)
            tint=.67*medium+.33*base
            outside=np.stack([s.sample(x,y0,tex[:,:,k]) for k in range(3)],axis=2)
            blend=(ramp(t,.43,.83)+.79*ramp(abs(u),.93,1.26)).clip(0.,1.)[...,None]
            tint=tint*(1.-blend)+outside*blend
        stroke=ramp(t,.10,.02)*turn*(.846 if upper else .51)
        wet=.096*gauss(t-.1,.035)*turn
        tint*=np.maximum(.082,1.-stroke+wet-.145*gauss(t-.47,.11)*turn)[...,None]
        tints.append(np.clip(tint**2.2,0.,1.).reshape(-1,3))
        faces.append(triangles(rows,cols,not upper)+(0 if upper else rows*cols))
    pos=np.vstack(pos);closed=np.vstack(closed)
    # Join each pair of closed edges exactly, including depth. Two adjacent
    # sheets meeting at different depths can expose a thin V in profile.
    border=rows*cols
    seam=.5*(closed[:cols]+closed[border:border+cols])
    delay=seam[None,:,:]-closed.reshape(2,rows,cols,3)[:,0]
    closed.reshape(2,rows,cols,3)[:]+=delay[:,None,:,:]*ramp(t,.33,.0)[None,:,:,None]
    closed[:cols]=seam
    closed[border:border+cols]=seam
    if portrait:
        # Maintain a tiny overlap even after the floating point position
        # and morph streams are quantized independently on import.
        closed[:cols,1]-=.035
        closed[border:border+cols,1]+=.035
    nn,mass=nearest(pos)
    if portrait:
        from socket_skin import anchor
        anchor_ids,anchor_mass=anchor(a,key,v,pos,nn,mass)
        band=np.tile(ramp(t,.42,.71),(2,1)).reshape(-1,1)
        nn=np.column_stack((nn,anchor_ids))
        mass=np.column_stack((mass*(1.-band),anchor_mass*band))
        # Ripple in the cheek should lift the lower lid. Restrict the
        # source skin underneath this fixed-depth eye to avoid double
        # movement, especially on coarse meshes during a smile.
        for name,refs in fields.items():
            if key not in refs or name.startswith(('eyeBlink','eyeLook')):continue
            data=refs[key]
            if not hasattr(data,'values') or not hasattr(data,'rows'):continue
            px,py,pz=v[data.rows].T
            patch=ramp(abs(px-ex),1.53*w,.82*w)*ramp(abs(py-ey-slope*(px-ex)),h+7.87,h+2.54)
            patch*=ramp(s.sample(px,py,depth)-pz,5.4,1.3)
            data.values*=1.-.96*patch[:,None]
        # Match the original smooth vertex normals where the lid recedes
        # into the socket. Keep an independent round wet margin at the eye.
        ref=a.primitive(*key)['attributes'].get('NORMAL')
        if ref is not None:
            normal=column(a,ref)
            if len(normal)==len(v):
                local=unit(normal@axes.T)
                tint=unit((local[nn]*mass[...,None]).sum(1))
                blend=np.tile(1.-ramp(t,.74,.17)*ramp(abs(u),1.15,.68),(2,1)).reshape(-1,1)
                def match(items):
                    source=np.vstack(items)
                    alignment=ramp((tint*source).sum(1),.15,.63)[:,None]
                    return [unit(source+(tint-source)*blend*alignment)]
                start=match(start)
                end=match(end)
    helper=attach(a,key,v,axes,'Lid '+side,pos,np.vstack(faces),np.vstack(tints),.78,
                  inherit=nn[:,0],shading=np.vstack(start))
    drive(blink,helper,closed-pos)
    fields[blink][helper].normal_override=unit(np.vstack(end)@np.linalg.inv(axes).T)
    follow(helper,nn,mass)
    surface=fields[blink][key]
    i=surface.rows
    x,y,z=v[i].T
    influence=ramp(abs(x-ex),w*1.12,w*.65)*ramp(abs(y-ey-slope*(x-ex)),h+3.1,h*.65)
    influence*=ramp(s.sample(x,y,depth)-z,5.,1.)
    surface.values*=.09
    surface.values-=influence[:,None]*axes[2]*.688
    if portrait:clear_motion(a,fields,key,helper,v,axes,side,pos,t,turn)
    metrics[short].update(mode='Fitted iris and lids',iris=hue,optics=lens[1],surface=helper[1],
                          lid_rows=len(pos),aperture=[ex,ey,w,h,slope],profile=profile)
    if paint:metrics[short]['eye_paint']=paint['detail']
    return True
