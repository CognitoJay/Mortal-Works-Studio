"""Standing quadrupeds. Measure four foot contacts in the ground plane before fitting."""
import numpy as np
from scipy.sparse import coo_matrix,diags
from scipy.sparse.csgraph import dijkstra

def surface_paths(parts,points):
    """Weld coincident split normals/UVs for measurement only. No new mesh topology."""
    xyz,ids=np.unique(points.round(6),axis=0,return_inverse=True)
    ids=ids.ravel()
    faces=[];offset=0
    for part in parts:
        faces.append(ids[part['triangles']+offset])
        offset+=len(part['position'])
    tri=np.vstack(faces)
    edges=np.unique(np.sort(np.stack((tri.ravel(),np.roll(tri,1,axis=1).ravel()),axis=1),axis=1),axis=0)
    u,v=edges.T
    dist=np.linalg.norm(xyz[u]-xyz[v],axis=1)
    graph=coo_matrix((dist,(u,v)),shape=(len(xyz),len(xyz))).tocsr()
    def path(mask):
        seeds=np.unique(ids[mask])
        if not len(seeds):return np.full(len(ids),np.inf)
        return dijkstra(graph,indices=seeds,directed=False,min_only=True)[ids]
    def relax(w):
        # Resolve short-edge jumps on irregular triangulations in welded space.
        r=1./np.maximum(dist,.00025)
        adj=coo_matrix((r,(u,v)),shape=graph.shape).tocsr()
        adj=adj+adj.T
        degree=np.asarray(adj.sum(axis=1)).ravel()
        adj=diags(1./np.maximum(degree,1.e-10))@adj
        _,index=np.unique(ids,return_index=True)
        z=w[index].astype(float)
        for _ in range(5):
            z+=(adj@z-z)*(.53*(degree>0))[:,None]
        return z[ids].astype('f4')
    def condition(w,fit,origin,h,axes):
        # The four-influence cutoff can change abruptly across a sliver. Check
        # both directions of the limb and neck swings on the exported weights.
        # Average only pairs with an extreme stretch or collapse, never positions.
        from motion import fk
        from creature_fit import motions
        _,index=np.unique(ids,return_index=True)
        pts=(xyz*h+origin)@axes
        joints=fit['world_cm']*.01
        test=[]
        for name,(_,poses,_) in motions(dict(fit,profile='animal')).items():
            if name=='Tail sweep':continue
            for pose in poses[3:24:3]:
                rot,center=fk(joints,fit['parent'],pose)
                tr=center-np.einsum('ijk,ik->ij',rot,joints)
                test.append(np.concatenate([rot,tr[:,:,None]],axis=2).reshape(len(joints),12))
        values=w[index].copy()
        n=len(pts)
        valid=dist>1.e-6
        left,right=u[valid],v[valid]
        length=dist[valid]*h
        best=None
        active=np.ones(len(left),bool)
        changed=np.arange(n)
        for _ in range(36):
            local=values[changed]
            smallest=np.partition(-local,3,axis=1)[:,3]
            local[local<(-smallest[:,None])]=0.
            values[changed]=local/local.sum(axis=1,keepdims=True)
            # Only edges incident to updated vertices can change. Retain all
            # previous candidates so successive scores remain comparable.
            ids0=np.flatnonzero(active)
            rows,inverse=np.unique(np.r_[left[ids0],right[ids0]],return_inverse=True)
            i,j=np.split(inverse,2)
            rest=length[ids0]
            bad=np.zeros(len(ids0),bool)
            penalty=0.
            extreme=0
            local=values[rows]
            coord=pts[rows]
            for transforms in test:
                skin=(local@transforms).reshape(-1,3,4)
                q=np.einsum('ijk,ik->ij',skin[:,:,:3],coord)+skin[:,:,3]
                ratio=np.linalg.norm(q[i]-q[j],axis=1)/rest
                extreme+=np.sum((ratio<.50)|(ratio>2.))
                penalty+=np.sum(np.maximum(.56-ratio,0.)**2+np.maximum(ratio-1.87,0.)**2)
                bad|=(ratio<.56)|(ratio>1.87)
            score=(extreme,penalty)
            if best is None or score<best[0]:best=score,values.copy()
            if not extreme:break
            a,b=left[ids0[bad]],right[ids0[bad]]
            rows,inverse=np.unique(np.r_[a,b],return_inverse=True)
            changed=rows
            active[ids0]=bad
            touch=np.zeros(n,bool)
            touch[rows]=True
            active|=touch[left]|touch[right]
            delta=np.zeros_like(values[rows])
            np.add.at(delta,inverse,values[np.r_[b,a]]-values[np.r_[a,b]])
            values[rows]+=.16*delta/np.bincount(inverse)[:,None]
        return best[1][ids]
    return path,relax,condition

def ramp(x,a,b):
    t=np.clip((x-a)/(b-a),0.,1.)
    return t*t*(3.-2.*t)

def frame(v):
    """Principal foot axis determines body length. The crown resolves front/back."""
    z=v[:,2]
    h=np.ptp(z)
    if h<=1.e-8:return
    paws=v[z<z.min()+.06*h,:2]
    if len(paws)<12:return
    cov=np.cov(paws.T)
    eig,vec=np.linalg.eigh(cov)
    if eig[1]<2.15*eig[0]:return
    back=vec[:,-1]
    y=paws@back
    # Separation is detected from the unoccupied span between pairs of paws.
    line=np.sort(y)
    k=np.argmax(np.diff(line))
    if line[k+1]-line[k]<.19*h:return
    mid=.5*(line[k]+line[k+1])
    crown=np.median(v[z>z.min()+.94*h,:2]@back)
    if abs(crown-mid)<.12*h:return
    if crown>mid:back=-back
    axes=np.array([[back[1],-back[0],0.],[*back,0.],[0.,0.,1.]])
    xy=paws@axes[:2,:2].T
    center=np.percentile(xy[:,0],[1,99]).mean()
    fy,ry=sorted([np.median(y[y<=line[k]])*np.sign(back@vec[:,-1]),
                  np.median(y[y>=line[k+1]])*np.sign(back@vec[:,-1])])
    if ry-fy<.36*h:return
    for sign in [-1,1]:
        for leg in [fy,ry]:
            sel=(np.abs(xy[:,1]-leg)<.145*h)&((xy[:,0]-center)*sign>.018*h)
            if sel.sum()<3:return
    return axes,np.array([center,(fy+ry)*.5,z.min()]),h,(ry-fy)*.5/h

def solve(parts,profile='animal'):
    v=np.vstack([p['position'] for p in parts])
    measure=frame(v)
    if measure is None:raise ValueError('Animal fitting needs a standing quadruped with four separate paws, head above the back.')
    axes,origin,h,span=measure
    points=(v@axes.T-origin)/h
    x,y,z=points.T
    roles=[];parent=[];joints=[]
    def bone(name,p,xyz):
        roles.append(name);parent.append(roles.index(p) if p else -1)
        joints.append(np.asarray(xyz,dtype=float))
        return len(roles)-1
    def band(mask,q,default=.5):
        return float(np.percentile(z[mask],q)) if mask.sum()>5 else default
    trunk=np.abs(y)<span*.45
    floor=np.clip(band(trunk,1,.38),.26,.52)
    ridge=np.clip(band(trunk,99,.73),.54,.88)
    core=(floor+ridge)*.5
    off=np.clip(span*.12,.025,.06)
    hind=span-off;front=-span+off
    pelvis=bone('Pelvis',None,[0,hind,core])
    spine=bone('Spine','Pelvis',[0,0,core])
    chest=bone('Chest','Spine',[0,front,core])
    # Measure the skull independently of long muzzles, floppy ears and horns.
    headfront=np.percentile(y[z>.64],.25)
    skull=np.median(y[z>.92])
    behind=min(max(skull+.11,headfront+.18),front+.1)
    high=z[(y<headfront+.065)&(z>.54)]
    chin=np.clip(np.percentile(high,3)-.04 if len(high) else .68,.545,.78)
    headmask=(y<behind)&(z>chin)
    if headmask.sum()<16:raise ValueError('Head outline is obscured. Use a clear, level standing pose.')
    radius=np.percentile(abs(x[headmask]),99.6)
    bounds=np.array([[-radius,headfront,chin],[radius,behind,1.]])*h+origin
    head_y=behind-.038
    head_z=chin+.36*(1.-chin)
    neck=bone('Neck','Chest',[0,front-.04,core+.32*(head_z-core)])
    head=bone('Head','Neck',[0,head_y,head_z])
    # Each row initially interpolates between consecutive trunk joints.
    mass={}
    def add(i,w):mass[i]=mass.get(i,0.)+w
    n=ramp(z-.57*(y-front),core-.018,head_z+.04)*ramp(y,front+.15,front-.03)
    skull_weight=ramp(y-.4*(z-head_z),behind+.075,behind-.055)*ramp(z,chin-.12,chin+.015)
    n=np.maximum(n,skull_weight)
    c=ramp(y,0.,front)
    p=ramp(y,0.,hind)
    add(head,skull_weight);add(neck,n-skull_weight)
    add(chest,(1.-n)*c);add(pelvis,(1.-n)*p);add(spine,(1.-n)*(1.-p-c))
    def overlay(mask,links):
        for j in mass:mass[j]*=1.-mask
        for j,m in links:add(j,m*mask)
    path,relax,condition=surface_paths(parts,points)
    closest=np.full(len(points),np.inf)
    for side,s in (('L',1.),('R',-1.)):
        for fore,mid in ((True,front),(False,hind)):
            limb='Front' if fore else 'Hind'
            def name(j):return limb+j+'.'+side
            # Track cross-sections upward from each sole to its elbow or knee.
            track=(s*x>.012)&(abs(y-mid)<min(.175,span*.76))
            def trace(alt,base):
                near=track&(abs(z-alt)<.028)
                if near.sum()<4:return base
                return np.median(points[near,:2],axis=0)
            sole=trace(.035,[s*.082,mid])
            joint=np.clip(.47*floor,.125,.21)
            elbow=np.clip(floor*.83,.22,.38)
            wrist=trace(joint,sole)
            hinge=trace(elbow,wrist)
            shoulder=[s*max(.045,abs(hinge[0])*.92),hinge[1]+(-.028 if fore else .03)]
            upper=bone(name('Upper'),'Chest' if fore else 'Pelvis',[*shoulder,core])
            lower=bone(name('Lower'),name('Upper'),[*hinge,elbow])
            ankle=bone(name('Ankle'),name('Lower'),[*wrist,joint])
            paw=bone(name('Paw'),name('Ankle'),[*trace(.062,sole),.062])
            center_y=np.interp(z,[.035,joint,elbow,core],[sole[1],wrist[1],hinge[1],shoulder[1]])
            taper=ramp(z,floor-.08,core+.042)
            dist=path(track&(z<.092)&(abs(y-sole[1])<.103))
            closest=np.minimum(closest,dist)
            # A sagging belly or a tail beside the ankle is close in space but
            # distant along the skin. Fade the limb into its own shoulder/hip.
            area=ramp(dist,core-.026,max(.10,floor-.205))*ramp(z,core+.02,floor-.035)
            separate=~np.isfinite(dist)
            if separate.any():
                local=ramp(z,core+.02,floor-.08)*ramp(s*x,.0,.065)
                local*=ramp(abs(y-center_y),span*.9-taper*.035,span*.40-taper*.035)
                area[separate]=local[separate]
            a=ramp(z,.03,.094)
            b=ramp(z,joint-.052,joint+.052)
            e=ramp(z,elbow-.072,elbow+.072)
            overlay(area,[(paw,1.-a),(ankle,a*(1.-b)),(lower,a*b*(1.-e)),(upper,a*b*e)])
    # Trace the free tail beyond the rump in sagittal slices, including sloped tails.
    rear=y.max()-span
    tail0=hind+.09
    if rear>.17:
        near=(y>tail0)&(closest>core-.05)
        if near.sum()>12:
            # Follow a curved or vertical tail by arc length from its root.
            start=near&(y<tail0+.055)&(z>core-.04)
            travel=path(start)
            near &= np.isfinite(travel)
            centers=[]
            extent=np.percentile(travel[near],99.5) if near.any() else 0.
            for t in np.linspace(0.,extent,14):
                bandmask=near&(abs(travel-t)<.03)
                if np.any(bandmask):
                    centers.append(np.median(points[bandmask],axis=0))
            if len(centers)>3 and extent>.1:
                centers=np.array(centers)
                ids=[]
                for k,ci in enumerate([0,len(centers)//3,len(centers)*2//3]):
                    ids.append(bone('Tail'+str(k+1),'Tail'+str(k) if k else 'Pelvis',centers[ci]))
                a=ramp(travel,0.,extent*.55)
                b=ramp(travel,extent*.55,extent)
                mask=ramp(y,tail0-.045,tail0+.06)*ramp(closest,core-.19,core+.04)
                mask[~np.isfinite(travel)]=0.
                overlay(mask,[(ids[0],1.-a),(ids[1],a*(1.-b)),(ids[2],a*b)])
    weights=relax(np.array([mass[i] for i in range(len(roles))],dtype='f4').T)
    fit=dict(roles=np.asarray(roles),parent=np.array(parent),world_cm=(np.asarray(joints)*h+origin)@axes*100.,
             axes=axes,face_bounds=bounds)
    weights=condition(weights,fit,origin,h,axes)
    ids=np.argpartition(-weights,3,axis=1)[:,:4]
    weights=np.take_along_axis(weights,ids,axis=1)
    weights/=weights.sum(axis=1,keepdims=True)
    bindings={};start=0
    for i,part in enumerate(parts):
        stop=start+len(part['position'])
        bindings[f'p{i:02d}_joints']=ids[start:stop].astype('u2')
        bindings[f'p{i:02d}_weights']=weights[start:stop]
        start=stop
    return fit,bindings
