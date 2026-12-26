"""A fitted, skin-coloured lid for a painted eye on a single closed surface.

The neutral lid lives beneath the orbital surface. It slides over the existing
paint on closure. The brow, cheek, and gaze remain independent.
"""
import numpy as np
from scipy.ndimage import gaussian_filter,gaussian_filter1d, minimum_filter, maximum_filter
from scipy.spatial import cKDTree
from surface import length, unit, ramp, gauss,smooth
from raster import render
from attachments import attach
from solve import add
from organic import SIDES

def sample_skin(survey,depth,ex,ey,w,h,slope,short):
    span=max(7.,h+2.45)
    y,x=np.mgrid[-span:span:35j,-1.:1.:37j]
    xx=ex+x*w
    yy=ey+slope*(xx-ex)+y
    tex=survey.rgb.astype(float)/255.
    colors=np.stack([survey.sample(xx,yy,tex[:,:,i]) for i in range(3)],axis=2)
    # A sensor plate or untextured socket does not need a painted eyelid.
    if np.max(np.std(colors,axis=(0,1)))<.039:return None
    luminance=colors@np.array([.25,.6,.15])
    # Only add a shell over compact high-contrast detail in a visible socket.
    interior=(abs(y)<h)&(abs(x)<.95)
    lum=luminance[interior]
    if np.quantile(lum,.95)-np.quantile(lum,.08)<.15:return None
    valid=(abs(y)>h+.5)&(abs(x)<.91)
    base=np.quantile(colors[valid],.58,axis=0)
    stroke=np.quantile(colors[interior],.06,axis=0)
    if length(base)<.15:return None
    return base,stroke,tex

def build_lids(a,fields,parts,key,v,axes,s,f,metrics,sides=SIDES):
    part=next((part for part in parts if part.mi==key[0] and part.pi==key[1]),None)
    if part is None:part=max(parts,key=lambda p:len(p.xyz))
    painted=part.tex.shape[0]>=8 or part.colors is not None
    albedo=render(parts,s.frame,style='albedo')
    # Scans can contain pinholes at UV seams. Only repair isolated missing
    # depth samples in this construction surface, leaving the original intact.
    local=maximum_filter(s.depth,size=5)
    reference=np.where(s.depth<local-13.,local,s.depth)
    reference=np.maximum(reference,-80.)
    depth=gaussian_filter(reference,.86)
    ridge=gaussian_filter(maximum_filter(reference,size=(3,3)),.85)
    inside=minimum_filter(reference,size=(3,3))
    temple=minimum_filter(reference,size=(15,9))
    rounded=gaussian_filter(maximum_filter(depth,size=(5,4)),(3.5,2.7))
    tex=albedo.rgb.astype(float)/255.
    policy=f.get('eye_finish','auto')
    paint=None
    if policy=='auto' and painted:
        from optics import inspect_paint,fit_eye
        paint=inspect_paint(s,f,metrics,tex)
        if paint and not all(key in fields.get('eyeBlink'+side,{}) and
            fit_eye(a,fields,key,v,axes,s,f,metrics,side,short,sign,depth,None,tex,True,paint,True)
            for side,short,sign in sides):paint=None
    for side,short,sign in sides:
        blink='eyeBlink'+side
        if short not in metrics or key not in fields.get(blink,{}):continue
        if metrics[short]['mode']!='Fused surface approximation':continue
        ex,ey,w,h,slope=f['eyes'][short]
        side_view=f.get('oblique',False)
        hx=max(7.35,w*(1.27 if side_view else 1.14))
        hy=np.clip(max(h*1.35,w*.406),2.73,9.78 if side_view else 6.33)
        skin=sample_skin(albedo,depth,ex,ey,hx,hy,slope,short)
        if skin is None:
            # With an unpainted sculpt there is still a real socket. Carry
            # the surrounding material over it without inventing an iris.
            tex=albedo.rgb.astype(float)/255.
            a0,b0=s.pixels(ex,ey)
            hx0=int(hx/s.pitch);hy0=int((hy+2.)/s.pitch)
            patch=tex[max(0,int(b0)-hy0):int(b0)+hy0+1,max(0,int(a0)-hx0):int(a0)+hx0+1]
            if not patch.size:continue
            base=np.quantile(patch.reshape(-1,3),.68,axis=0)
            skin=base,base*.54,tex
        base,stroke,tex=skin
        if policy=='fit' or (policy=='auto' and not painted) or paint:
            from optics import fit_eye
            if fit_eye(a,fields,key,v,axes,s,f,metrics,side,short,sign,depth,base,tex,painted,paint):continue
        vertices=[];closed=[];tri=[];tints=[];goal_normals=[];start_normals=[]
        # Independently anchored upper and lower sheets meet along a curved crease.
        # Extra columns beyond the canthi taper the margin into the existing skin.
        cols=69;rows=23
        r,t=np.meshgrid(np.linspace(-1.33,1.33,cols),np.linspace(0.,1.,rows))
        radius=hx*r
        center=ey+slope*radius
        curve=center-1.07+1.14*np.minimum(1.,r*r)
        u=ex+radius
        opening=hy*np.sqrt(np.maximum(.066,1.-.82*r*r)) if side_view else hy*(1.-.44*np.minimum(1.,r*r))
        fade=ramp(abs(r),1.23,.89)
        front=s.sample(u,center,depth)
        if not np.isfinite(front).all() or np.ptp(front)>32:continue
        for upper in (True,False):
            direction=1 if upper else -1
            edge=center+direction*opening*.76
            if not side_view:
                arc=np.sqrt(np.maximum(.042,1.-.99*np.minimum(r*r,1.)))
                edge=center+direction*hy*arc*(.89 if upper else .71)
            back=center+direction*(opening+2.65)
            y0=edge*(1.-t)+back*t
            y1=(curve-.04*direction)*(1.-t)+back*t
            y1=y0+(y1-y0)*ramp(abs(r),1.33,1.16)
            z0=s.sample(u,y0,inside)-(.72+.27*t)
            if not side_view:
                start=s.sample(u,y0,reference)
                z0+=np.minimum(.45,np.maximum(0.,start-.32-z0))*ramp(abs(r),.94,.58)*ramp(t,.6,.32)
            # Round over steep changes in the original upper lash line. At the
            # outer rim meet the surrounding skin tangentially from the inside.
            skin_z=s.sample(u,y1,depth)
            cap=s.sample(u,y1,rounded)
            envelope=fade*ramp(t,.92,.26)
            travel=.93+.14*np.sin(t*np.pi)
            # Taper under the socket at the full outer contour. Limit the
            # envelope at fur tufts and hard brow ridges above stylized eyes.
            z1=skin_z-.22+(np.minimum(1.15,cap-skin_z)+travel*.81)*envelope
            # A linear GLB morph must clear the lash ridge during its sweep
            # as well as at the end. Check mid-travel against the measured skin.
            pad=np.zeros_like(z1)
            for step in (.53,.78,1.):
                path_y=y0+step*(y1-y0)
                front=s.sample(u,path_y,depth)
                need=(front+.12-(z0+step*(z1-z0)))/step
                pad=np.maximum(pad,need)
            z1+=np.clip(gaussian_filter(pad,(1.9,1.6)),0.,1.26)*fade*ramp(t,.88,.42)
            z1=gaussian_filter(z1,(.92,1.12))
            if not side_view:
                # Sweep a conservative envelope over the core of the aperture.
                # A straight interpolation can otherwise expose a second strip
                # of iris above the moving margin where the socket is convex.
                boost=np.zeros_like(z1)
                for step in (.375,.46,.57,.67,.78,.9,1.):
                    at=s.sample(u,y0+step*(y1-y0),ridge)
                    boost=np.maximum(boost,(at+.09-z0)/step-(z1-z0)-.21)
                boost=gaussian_filter(maximum_filter(boost,size=(3,3)),(1.36,1.63))
                z1+=np.minimum(2.,boost)*ramp(abs(r),1.08,.71)*ramp(t,.78,.48)
                # A convex cap alone leaves a hard oval where the lid meets
                # the cheek. Fade the bulge into the resting orbital surface.
                edge_fade=ramp(t+.21*abs(r)**2,.88,.37)
                z1=skin_z-.28+(z1-skin_z+.28)*edge_fade
                envelope*=edge_fade
                # A protruding eyebrow can be in front of the actual skin.
                # Stow the corner behind the nearest temple and brow surface
                # so the neutral sheet cannot peek out from an oblique view.
                outer=ramp(abs(r),.55,1.02)
                recess=np.clip(z0-s.sample(u,y0,temple)+.87,.32,5.2)*outer
                z0-=recess
                z1-=recess*ramp(abs(r),1.04,1.28)
            if side_view:
                # At the outer corners both borders are already under skin.
                # Limit outliers from silhouettes between hair strands.
                # A raised lash ridge can cut the upper fold part-way through
                # the blink. Cover the sweep and taper behind the surrounding fur.
                guard=np.zeros_like(z1)
                for step in (.49,.62,.77,.91,1.):
                    surface=s.sample(u,y0+step*(y1-y0),ridge)
                    guard=np.maximum(guard,(surface+.095-z0)/step-(z1-z0))
                pad=gaussian_filter(maximum_filter(guard,size=(3,3)),(1.24,1.27))
                z1+=np.clip(pad,0.,1.69)*ramp(abs(r),1.14,.72)*ramp(t,.81,.48)
                stow=ramp(abs(r),.78,1.27)
                z0-=stow*1.17
                z1-=stow*.56
                z1=z0+np.clip(z1-z0,-10.,11.)
            points=np.stack((u,y0,z0),axis=2)
            goal=np.stack((u,y1,z1),axis=2)
            def shading(xyz,blur):
                q=gaussian_filter(xyz,(blur,blur,0.),mode='nearest')
                return unit(direction*np.cross(np.gradient(q,axis=1),np.gradient(q,axis=0)))
            # Match the lid surface to the existing socket at its boundary and
            # use a smooth moving normal through the closure, including grazing views.
            start_normals.extend(shading(points,2.7).reshape(-1,3))
            skin_points=np.stack((u,y1,skin_z),axis=2)
            back_normal=shading(skin_points,2.2)
            sheet=shading(goal if side_view else goal*.47+.53*skin_points,3.3)
            eased=ramp(envelope,.23,.9)[...,None]
            end_normal=unit((1.-eased)*back_normal+eased*sheet)
            goal_normals.extend(end_normal.reshape(-1,3))
            site=center+direction*(opening+.72+t*1.16)
            sample=np.stack([s.sample(u,site,tex[:,:,i]) for i in range(3)],axis=2)
            sample=gaussian_filter(sample,(1.,1.84,0.))
            sample=np.clip(sample,base*.55,base*1.3)
            blend=.48+.48*ramp(t,.19,.8)*fade
            skin_tint=blend[...,None]*sample+(1.-blend[...,None])*base
            outside=np.stack([s.sample(u,y1,tex[:,:,i]) for i in range(3)],axis=2)
            if not side_view:
                # Never paint the sclera or iris back on top of the moving lid.
                # Only borrow border colours from beyond the resting aperture.
                safe=center+direction*np.maximum(abs(y1-center),opening+.37)
                outside=np.stack([s.sample(u,safe,tex[:,:,i]) for i in range(3)],axis=2)
                outside=gaussian_filter(outside,(.74,.84,0.))
                outside=np.clip(outside,base*.58,base*1.36)
            weight=ramp(envelope,.13,.68)[...,None]
            skin_tint=skin_tint*weight+(1.-weight)*outside
            if side_view and painted:
                # Continue the colour of the coat across the aperture.
                # Source fine detail only outside the painted eyeball.
                sample_y=center+direction*(opening+.64+4.1*t)
                coat=np.stack([s.sample(u,sample_y,tex[:,:,i]) for i in range(3)],axis=2)
                coat=np.clip(coat,base*.41,base*1.47)
                average=gaussian_filter(coat,(1.53,2.51,0.))
                detail=np.clip(coat-average,-.15,.15)
                outside=np.clip(outside,base*.46,base*1.64)
                transfer=.75*average+.25*base+1.15*detail
                edge_weight=ramp(t+.24*abs(r)**2,.78,.46)[...,None]
                skin_tint=outside*(1.-edge_weight)+edge_weight*transfer
                skin_tint*=1.-.13*gauss(t-.138,.13)[...,None]
            rim=np.clip(.59*stroke+.015,.008,.39)
            if not painted:rim=np.clip(base*.57,.025,.76)
            shade=ramp(t,.107,.010)**1.57 * ramp(abs(r),1.12,.81)
            if not upper:shade*=.64
            col=skin_tint*(1.-shade[:,:,None])+rim*shade[:,:,None]
            k=len(vertices)
            vertices.extend(points.reshape(-1,3))
            closed.extend(goal.reshape(-1,3))
            tints.extend((np.clip(col,0.,1.)**2.2).reshape(-1,3))
            for j in range(rows-1):
                for i in range(cols-1):
                    a0=k+j*cols+i;a1=a0+1;b0=a0+cols;b1=b0+1
                    tri.extend([(a0,a1,b0),(a1,b1,b0)] if upper else [(a0,b0,a1),(a1,b0,b1)])
        vertices=np.asarray(vertices);closed=np.asarray(closed)
        candidates=np.flatnonzero((abs(v[:,0]-ex)<hx+9)&(abs(v[:,1]-ey)<hy+11)&(v[:,2]>f['nose'][2]-49))
        if len(candidates)<20 or length(closed-vertices).max()>(16.5 if side_view else 13.):continue
        d,neighbors=cKDTree(v[candidates]).query(vertices,k=3)
        neighbors=candidates[neighbors]
        if np.median(d[:,0])>4.:continue
        # An inset backing prevents a fringe from showing through at rest.
        ids=np.arange(len(vertices))
        helper=attach(a,key,v,axes,'Lid '+side,vertices,tri,np.asarray(tints),.78,
                      inherit=neighbors[:,0],shading=start_normals)
        add(fields,blink,helper,len(vertices),ids,(closed-vertices)@axes)
        fields[blink][helper].normal_override=unit(np.asarray(goal_normals)@np.linalg.inv(axes).T)
        surface=fields[blink][key]
        surface.values*=.13
        # Withdraw the painted detail a little behind the mobile surface. Avoid
        # pinching actual triangles or moving the neighbouring nose and cheeks.
        i=surface.rows
        x,y,z=v[i].T
        extent=ramp(abs(x-ex),hx*1.18,hx*.61)*ramp(abs(y-ey-slope*(x-ex)),hy+2.,hy*.52)
        support=ramp(s.sample(x,y,depth)-z,5.,1.)
        surface.values-=((.82 if side_view else 1.31)*extent*support)[:,None]*axes[2]
        mass=1./np.maximum(d,.1)**2
        mass/=mass.sum(1,keepdims=True)
        for name,refs in fields.items():
            if name.startswith('eyeBlink') or key not in refs:continue
            movement=refs[key].at(neighbors.ravel()).reshape(len(vertices),3,3)
            offset=(movement*mass[:,:,None]).sum(1)
            add(fields,name,helper,len(vertices),ids,offset)
        mode='Fitted lid over painted eye' if painted else 'Fitted lid over sculpted socket'
        metrics[short].update(mode=mode,surface=helper[1],lid_rows=len(vertices))
