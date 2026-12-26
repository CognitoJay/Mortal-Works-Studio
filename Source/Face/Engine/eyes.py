"""Lid aperture fitting, optical movement and lash transport."""
from collections import defaultdict
import numpy as np
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter
from portrait_lids import detect,components,track_layers
from surface import ramp,gauss,length,unit,welded,smooth
from solve import add,Field
from organic import SIDES

def shifts(side):
    sign=1 if side=='Left' else -1
    return [('eyeLookIn'+side,-sign,0.),('eyeLookOut'+side,sign,0.),
            ('eyeLookUp'+side,0.,1.),('eyeLookDown'+side,0.,-1.)]

def discs(fields,parts,key,v,tri,axes,s,f):
    # Some authors put the corneal sheets and iris in separate primitives,
    # others in a different object entirely. Analyse them together but keep
    # the original ownership and local transform of every shape.
    targets=[(key,0,len(v),axes)]
    merged=[v];topology=[tri];offset=len(v)
    for p in parts:
        if p.key==key or not any(k in p.label for k in ('eye','iris','sclera','pupil','cornea','optic')):continue
        if any(k in p.label for k in ('brow','lash','lid detail','glasses','liner','groom')):continue
        world=s.frame.local(p.xyz)
        if np.min(length(world-[0.,0.,0.]))>41.:continue
        if np.ptp(world[:,0])>86.:continue
        merged.append(world);topology.append(p.tri+offset)
        targets.append((p.key,offset,len(world),p.local_axes(s.frame)))
        offset+=len(world)
    cloud=np.vstack(merged) if len(merged)>1 else v
    mesh=np.vstack(topology) if len(merged)>1 else tri
    lids=[detect(cloud,mesh,f,k,len(v)) for k in ('L','R')]
    if not all(lids) or np.intersect1d(lids[0].optical,lids[1].optical).size:return
    for lid in lids:lid.fibres=lid.fibres[lid.fibres<len(v)]
    optics=np.concatenate([l.optical for l in lids])
    supports=np.concatenate([np.r_[l.carrier,l.fibres] for l in lids])
    lash={}
    for p in parts:
        if 'lash' not in p.label or p.key==key:continue
        q=s.frame.local(p.xyz)
        first,w=welded(q,.0001)
        t=w[p.tri]
        groups=components(len(first),np.column_stack((t.ravel(),t[:,[1,2,0]].ravel())))[w]
        lash[p.key]=q,p.local_axes(s.frame),groups
    # Derive shared motion at the margins to keep a smile from reopening a blink.
    inv=np.linalg.inv(axes)
    for name,refs in list(fields.items()):
        if key not in refs or name.startswith('eyeLook'):continue
        field=refs[key]
        ids=np.setdiff1d(np.union1d(field.rows,supports),optics)
        offset=field.at(ids)
        for lid in lids:
            mask=np.isin(ids,lid.carrier)
            q=v[ids[mask]]
            if not len(q):continue
            blend=lid.skin_weights(q)[:,None]
            contact=lid.follow(v,field,q)
            offset[mask]+=blend*(contact-offset[mask])
            hairs=np.isin(ids,lid.fibres)
            if hairs.any():offset[hairs]=lid.follow(v,field,v[ids[hairs]])
        if 'Squint' in name:
            offset+=np.maximum(0.,(offset@inv)[:,1,None])*.56*axes[2]
        refs[key]=Field(len(v),ids,offset)
    metrics={}
    for lid,(side,short,sign) in zip(lids,SIDES):
        ids=np.union1d(lid.carrier,lid.fibres)
        delta=lid.blink(v[ids])
        if len(lid.fibres):delta[np.isin(ids,lid.fibres)]=lid.blink(v[lid.fibres],lash=True)
        blink='eyeBlink'+side
        add(fields,blink,key,len(v),ids,delta@axes)
        count=len(lid.fibres)
        for k,(q,local,groups) in lash.items():
            x,y,z=q.T
            ly,lz,uy,uz=lid.profile(x)
            keep=(x>=lid.upper[0,0]-7)&(x<=lid.upper[-1,0]+7)&(abs(y-.5*(ly+uy))<11)&(abs(z-.5*(lz+uz))<10)
            ix=np.flatnonzero(keep)
            if len(ix)<3:continue
            count+=len(ix)
            add(fields,blink,k,len(q),ix,lid.blink(q[ix],lash=True,strands=groups[ix])@local)
            for name,refs in fields.items():
                if key not in refs or name.startswith(('eyeBlink','eyeLook')):continue
                follow=lid.follow(v,refs[key],q[ix])@inv
                if 'Squint' in name:follow[:,2]+=.56*np.maximum(0.,follow[:,1])
                add(fields,name,k,len(q),ix,follow@local,combine=True)
        if len(lid.iris):
            rows=np.sort(lid.optical);eye=cloud[rows]
            for name,dx,dy in shifts(side):
                movement=track_layers(lid,eye,np.isin(rows,lid.iris),dx,dy)
                for k,first,n,ax in targets:
                    selected=(rows>=first)&(rows<first+n)
                    if selected.any():add(fields,name,k,n,rows[selected]-first,movement[selected]@ax)
        metrics[short]=dict(rim_rows=len(lid.upper)+len(lid.lower)-2,iris_rows=len(lid.iris),
                            optical_rows=len(lid.optical),lash_rows=count,mode='Paired margins and optical sheets')
    return metrics

def fused(fields,key,v,axes,s,f,skip=(),sides=SIDES):
    depth=gaussian_filter(np.maximum(s.depth,-80.),1.23)
    metrics={}
    for side,short,sign in sides:
        ex,ey,w,h,m=f['eyes'][short]
        w=max(w*1.14,7.5);h=np.clip(max(h*1.22,w*.35),2.6,6.5)
        ids=np.flatnonzero((abs(v[:,0]-ex)<w*1.65)&(abs(v[:,1]-ey)<3*h+5)&(v[:,2]>f['nose'][2]-49.))
        x,y,z=v[ids].T
        u=x-ex
        t=y-ey-m*u
        support=ramp(s.sample(x,y,depth)-z,7.,2.)*ramp(abs(u),w*1.49,w*.84)
        span=h*(1.-.32*np.minimum((u/w)**2,1.))
        visible=support*ramp(abs(t),span+np.where(t>0.,5.8,7.5),span)
        if (visible>.36).sum()<6:continue
        center=-.55+.74*np.minimum((u/w)**2,1.)
        dz=s.sample(x,ey+m*u+center,depth)-z
        move=.78*visible*(center-t)
        delta=np.column_stack((np.zeros_like(u),move,.66*visible*np.clip(dz,-2.8,2.8)+.24*visible))
        blink='eyeBlink'+side
        if blink not in skip:add(fields,blink,key,len(v),ids,delta@axes)
        for name,dx,dy in shifts(side):
            amount=support*gauss(u,w*.62)*gauss(t,h*.92)
            ax=amount*dx*w*.199
            ay=amount*dy*h*.279
            az=np.clip(s.sample(x+ax,y+ay,depth)-s.sample(x,y,depth),-.85,.85)
            add(fields,name,key,len(v),ids,np.column_stack((ax,ay,az))@axes)
        metrics[short]=dict(mode='Fused surface approximation',supported_rows=int((visible>.36).sum()))
    return metrics

def has_orbital_detail(s,f):
    """Reject featureless socket predictions on smooth masks.

    Use both texture and deviation from the local quadratic head surface.
    Bilateral absence is deliberately conservative. A single measured
    feature is enough to keep the ordinary eye solver.
    """
    for ex,ey,w,h,m in f['eyes'].values():
        u,v=np.meshgrid(np.linspace(-w,w,39),np.linspace(-5.6,5.6,29))
        x=ex+u;y=ey+v+m*u
        depth=s.sample(x,y)
        design=np.column_stack([q.ravel() for q in [np.ones_like(u),u,v,u*v,u*u,v*v]])
        residual=depth.ravel()-design@np.linalg.lstsq(design,depth.ravel(),rcond=None)[0]
        if np.std(residual)>.138:return True
        signal=np.stack([s.sample(x,y,s.rgb[:,:,i]) for i in range(3)],axis=2)
        if np.max(np.std(signal,axis=(0,1)))>10.5 or np.ptp(signal,axis=(0,1)).max()>49.:return True
    return False
