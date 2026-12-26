"""Find and articulate complete ocular globes with concentric iris surfaces."""
from dataclasses import dataclass
from collections import defaultdict
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.spatial import cKDTree
from surface import length,unit,Frame,area_vectors,gauss,ramp
from landmarks import DIRECTIONS,orient
from raster import render
from assembly import inspect

@dataclass
class Orb:
    globe:int
    followers:list
    forward:np.ndarray
    center:np.ndarray
    radius:float

def balls(pieces):
    """Fit in dimensionless coordinates, including microscopic imported meshes."""
    if len(pieces)<2 or len(pieces)>1600:return []
    centers=np.array([q.mid for q in pieces])
    sizes=np.array([q.radius for q in pieces])
    ratios=np.array([q.radial for q in pieces])
    widths=np.array([q.flat for q in pieces])
    results=[]
    for i,p in enumerate(pieces):
        if not 1.21<p.flat<2.61 or p.radius<max(sizes)*.015 or len(p.xyz)<36:continue
        # A globe has a volume, unlike the shallow ring stack on a visor.
        unit_p=(p.xyz-p.mid)/p.radius
        if np.linalg.eigvalsh(np.cov(unit_p.T))[0]<.112:continue
        fit=np.linalg.lstsq(np.column_stack((2.*unit_p,np.ones(len(unit_p)))),(unit_p**2).sum(1),rcond=None)[0][:3]
        radial=length(unit_p-fit)
        r=np.median(radial)
        if not .72<r<1.36 or np.std(radial)/r>.106:continue
        radius=p.radius*r
        center=p.mid+p.radius*fit
        delta=(centers-center)/radius
        breadth=sizes/radius
        dist=length(delta)
        valid=(dist>.45)&(dist<1.35)&(breadth>.12)&(breadth<.989)
        valid&=(ratios>.45)&(widths<1.29)
        layers=[]
        for j in np.flatnonzero(valid):
            u=(pieces[j].xyz-center)/radius
            if np.max(abs(length(u)-1.))>.343 or abs(unit(delta[j])@pieces[j].axis)<.83:continue
            layers.append(int(j))
        if not layers:
            # A sculpt, painted UV eye, or single-material scan can have a
            # closed eyeball and no separate pupil. Keep only whole spheres.
            if np.std(radial)/r<.027 and np.quantile(abs(radial/r-1.),.992)<.067:
                results.append(Orb(i,[],None,center,float(radius)))
            continue
        lead=max(layers,key=lambda j:breadth[j])
        forward=unit(delta[lead])
        rows=[j for j in layers if unit(delta[j])@forward>.915]
        # A single concentric pupil also counts when it conforms to the globe.
        if len(rows)==1 and (pieces[lead].radial<.67 or np.std(length(pieces[lead].xyz-center))/radius>.056):continue
        small=(dist>.77)&(dist<1.25)&(breadth<.14)&(delta@forward>.75)
        followers=list(dict.fromkeys([*rows,*[int(j) for j in np.flatnonzero(small)]]))
        results.append(Orb(i,followers,forward,center,float(radius)))
    return results

def shell_groups(parts,pieces,orbs):
    # Cluster on the same supporting shell. This prevents an object at the
    # other end of an armature from changing the facial frame.
    owners=defaultdict(list)
    if not orbs:return owners
    for i,p in enumerate(pieces):
        if len(p.xyz)<260:continue
        nearby=[o for o in orbs if 2.0*o.radius<p.radius<200*o.radius and
                length(p.mid-o.center)<1.84*p.radius]
        if not nearby:continue
        tree=cKDTree(p.xyz)
        for o in nearby:
            offset,_=tree.query(o.center)
            if offset/o.radius>=1.22:continue
            if o.forward is None:
                if not .056<o.radius/p.radius<.38 or not .32<length(o.center-p.mid)/p.radius<1.48:continue
            owners[i].append(o)
    for i,system in list(owners.items()):
        bare=[o for o in system if o.forward is None]
        if not bare:continue
        shell=pieces[i]
        oriented=[o for o in system if o.forward is not None]
        if len(bare)>10:
            owners[i]=oriented
            continue
        # Fit the eye-facing principal plane on the supporting shell. The
        # orbital centre alone points up on a forehead or high central eye.
        axes=np.linalg.eigh(np.cov(shell.xyz.T))[1]
        mean=unit(np.mean([o.center for o in system],axis=0)-shell.mid)
        projected=mean@axes
        index=np.argmax(abs(projected))
        front=axes[:,index]*np.sign(projected[index])
        if oriented:front=unit(np.mean([o.forward for o in oriented],axis=0))
        owners[i]=oriented+[Orb(o.globe,[],front,o.center,o.radius) for o in bare
                            if (o.center-shell.mid)@front>o.radius*.8]
    return owners


def frames(shell,orbs,forward,up):
    orbs=sorted(orbs,key=lambda o:-o.radius)
    for i,a in enumerate(orbs):
        if a.radius<orbs[0].radius*.56:continue
        others=[b for b in orbs if a.forward@b.forward>.65 and .254<b.radius/a.radius<2.95
                and length(b.center-a.center)<a.radius*9.6]
        if len(others)>12:continue
        direction=unit(np.sum([o.forward*o.radius for o in others],axis=0))
        if forward!='auto' and direction@np.asarray(DIRECTIONS[forward])<.6:continue
        if len(others)==1:
            pos=a.center
            scale=a.radius/14.
            starts=[pos-shell.mid]
            cov=np.cov(shell.xyz.T)
            for p in np.linalg.eigh(cov)[1].T[::-1]:
                if abs(p@direction)<.84:starts.extend((p,-p))
            starts.extend(np.array(d) for d in DIRECTIONS.values() if abs(np.array(d)@direction)<.85)
            used=[]
            for seed in starts:
                if length(np.cross(seed,direction))<1.e-11:continue
                axes=orient(direction,seed)
                if up!='auto' and axes[:,1]@DIRECTIONS[up]<.60:continue
                if any(p@axes[:,1]>.995 for p in used):continue
                used.append(axes[:,1])
                yield Frame(pos,axes,scale),[a],others
        else:
            for b in orbs[i+1:]:
                if not any(b is o for o in others) or b.radius/a.radius<.6:continue
                d=b.center-a.center
                span=length(d)
                if not 1.87<span/a.radius<7.75 or abs(d@direction)>span*.25:continue
                for sign in (1.,-1.):
                    axes=orient(direction,sign*np.cross(direction,d))
                    if up!='auto' and axes[:,1]@DIRECTIONS[up]<.60:continue
                    frame=Frame(.5*(a.center+b.center),axes,span/36.)
                    centers=frame.local(np.array([o.center for o in others]))
                    if np.min(centers[:,1])<-8. or np.max(abs(centers[:,0]))>50:continue
                    yield frame,[a,b],others

def find(parts,pieces,forward='auto',up='auto',profile='auto',force=False):
    """Select a head using visible globes, cheek surface and lip relief."""
    from anatomy import central_crease,feature_record
    groups=shell_groups(parts,pieces,balls(pieces))
    # A glint can itself be a tiny perfect sphere. Its iris, pupil
    # and eyeball are too small to be separate crania. Do this before
    # limiting the number of possible actors in the scene.
    occupied={i for orbs in groups.values() for orb in orbs if orb.followers
                    for i in (orb.globe,*orb.followers)}
    groups={i:orbs for i,orbs in groups.items() if orbs and i not in occupied}
    if not groups or len(groups)>15:return
    choices=[]
    for owner,orbs in groups.items():
        support=pieces[owner]
        for f,main,all_eyes in frames(support,orbs,forward,up):
            local=f.local(support.xyz)
            lo,hi=local.min(0),local.max(0)
            if lo[1]>-27. or hi[1]<10. or lo[0]>-24. or hi[0]<24.:continue
            if max(abs(lo[0]),abs(hi[0]))<80. and abs(lo[0]+hi[0])>23.:continue
            center=abs(np.mean([f.local(o.center)[0] for o in all_eyes]))
            influence=np.mean([o.radius/f.scale for o in main])
            # Favor well supported near-pairs without assuming a world axis.
            width=np.ptp(local[:,0])
            score=1.34*gauss(influence-(10.5 if len(main)>1 else 14.),4.67)+.63*gauss(center,8.)
            score+=.75*gauss(np.log(width/90.),.55)+.48*gauss(hi[1]-42.,24.)
            score+=.22*min(6.,len(all_eyes))
            choices.append((score,f,owner,main,all_eyes))
    best=None
    for rank,fr,owner,primary,systems in sorted(choices,key=lambda k:-k[0])[:12]:
        support=pieces[owner]
        s=render(parts,fr)
        measured=central_crease(s,'monster')
        if not measured:continue
        mouth,curve,q=measured
        mx,my,w=mouth
        i,j=s.pixels(np.linspace(-14.,14.,23),np.full(23,my))
        visible=s.owners[j.astype(int),i.astype(int)]
        if np.mean(visible==support.part)<.61:
            # Teeth or a dark inner wall are visible through an open
            # aperture. Check the actual cranium for a matching boundary.
            from parted import perimeter
            skin=parts[support.part]
            limit=float(np.max(fr.local(skin.xyz)[:,2]))
            if perimeter(fr.local(skin.xyz),skin.tri,dict(mouth=mouth,nose=[0.,0.,limit])) is None:continue
        valid=True
        specs=[];slots={}
        other=[o for o in systems if not any(o is prim for prim in primary)]
        ordered=primary+sorted(other,key=lambda o:tuple(fr.local(o.center)[[1,0]]))
        for k,o in enumerate(ordered):
            x,y,z=map(float,fr.local(o.center));r=float(o.radius/fr.scale)
            if not 1.<r<23. or abs(s.sample(x,y)-z-r)>r*.49:valid=False;break
            if y-r<my+2.6:valid=False;break
            side='L' if x>=0. or len(ordered)==1 else 'R'
            slot=side if k<len(primary) else 'Aux'+str(k-len(primary)+1)
            specs.append(dict(slot=slot,side=side,index=int(o.globe),attached=o.followers,z=z))
            slots[slot]=[x,y,r,r,0.]
        if not valid:continue
        single=len(primary)==1
        if single:slots['R']=list(slots['L'])
        gaze_strength=float(q.get('paired_depth',0.)+2.73*q.get('paired_shadow',0.))
        bare=sum(not o.followers for o in ordered)
        if bare and not any(o.followers for o in primary):
            # A ball on a stick or a row of buttons is insufficient evidence.
            if gaze_strength<.68 or q['strength']<.15:continue
            if len(ordered)==2 and min(o.radius/fr.scale for o in primary)<7.2:continue
        inferred=gaze_strength<.33
        if inferred:
            # Only a strongly supported eye cluster on a convex head can
            # justify a new aperture when no lower-face crease is visible.
            if not all(len(o.followers)>=2 for o in primary):continue
            my=-31.
            x=np.linspace(-16.,16.,81)
            depth=s.sample(x,np.full(len(x),my))
            if np.min(depth)<-31. or np.ptp(depth)<.79 or np.ptp(depth)>21.:continue
            curve=np.column_stack((x,my+.89*(x/16.)**2))
            mouth=[0.,my,16.]
            q=dict(q,inferred=True)
        evidence=dict(globe_count=len(specs),single_eye=single,socket_layers=[len(o.followers) for o in ordered],unmarked=bare)
        kind='monster' if len(specs)!=2 or profile=='monster' else 'human'
        value=rank+min(4.,gaze_strength)*1.86+min(1.,q['strength'])*.92
        if single:value+=.68*gauss(fr.local(support.mid)[0],5.)
        if best is None or value>best[0]:
            feature=feature_record(s,kind,slots,mouth,curve,q,.61+.097*min(3.,gaze_strength),evidence)
            feature.update(method='Fitted ocular globes and facial surface',globes=dict(sensors=specs,
                force=force,owner=support.part,pieces=len(pieces)))
            best=value,s,feature
    if best:return best[1],best[2]


def lid_sheet(a,key,v,axes,center,radius,color,name):
    from attachments import attach
    cols=53;lines=29
    vertices=[];closed=[];colors=[];tri=[];norm0=[];norm1=[]
    polar,t=np.meshgrid(np.linspace(-np.pi*.498,np.pi*.498,cols),np.linspace(0.,1.,lines))
    u=np.sin(polar);d=np.cos(polar)
    for direction in (1.,-1.):
        def point(theta):
            return np.stack((u,d*np.sin(theta),d*np.cos(theta)),2).reshape(-1,3)
        folded=point(direction*np.radians(57.+91.*t))
        crease=-(.082+.11*(1.-u**2))*(1.-t)
        # Enclose the far side too. A cropped hemisphere exposes the rear
        # corner of a protruding globe when the viewer orbits the face.
        extended=point(crease+direction*(np.radians(180.4)*t-.018*(1.-t)))
        base=center+folded*radius*.958
        end=center+extended*radius*(1.034 if direction>0 else 1.028)
        # Closed surfaces meet in a dark, slightly curved lash line. At rest
        # each is folded inside the original globe, under its own skin.
        k=len(vertices)
        vertices.extend(base);closed.extend(end)
        norm0.extend(folded);norm1.extend(extended)
        rim=(.21+.79*ramp(t,.012,.094))*(.88+.12*d)
        tone=(.83+.17*t)*rim
        colors.extend(color*tone.reshape(-1,1))
        i=k+np.arange((lines-1)*cols).reshape(-1,cols)[:,:-1].ravel()
        shell=np.vstack((np.column_stack((i,i+1,i+cols)),np.column_stack((i+1,i+cols+1,i+cols))))
        tri.extend(shell if direction>0 else shell[:,::-1])
    hint=np.asarray(vertices)
    ref=int(np.argmin(length(v-(center-[0.,0.,radius*.52]))))
    helper=attach(a,key,v,axes,'Lid '+name,hint,tri,np.asarray(colors),roughness=.69,
                  inherit=np.full(len(hint),ref),shading=norm0)
    return helper,(np.asarray(closed)-hint)@axes,unit(np.asarray(norm1)@np.linalg.inv(axes).T)

def drive_mappings(short,side,x,single):
    from eyes import shifts
    name='Left' if side=='L' else 'Right'
    opposite='Right' if name=='Left' else 'Left'
    center=abs(x)<.48 or single
    for label,dx,dy in [('eyeBlink'+name,0.,0.),*shifts(name)]:
        root=label[:-len(name)]
        yield label,dx,dy,.5 if center else 1.
        if center:
            part={'eyeLookIn':'eyeLookOut','eyeLookOut':'eyeLookIn'}.get(root,root)
            yield part+opposite,dx,dy,.5
        if short.startswith('Aux'):yield root+short,dx,dy,1.

def animate(a,fields,parts,key,v,axes,s,f,keep,report):
    from solve import Field,add
    info=f['globes']
    pieces=inspect(parts,info['force'])
    if len(pieces)!=info['pieces']:raise ValueError('Eye geometry changed. Refit from the original mesh.')
    count=len(info['sensors'])
    metrics={}
    orb_parts=defaultdict(list)
    for spec in info['sensors']:
        for k in [spec['index'],*spec['attached']]:
            p=pieces[k]
            orb_parts[parts[p.part].key].append(p.ids)
    # A fused multi-material export can include separate iris islands inside
    # the same primitive as the head. No flesh fields belong on those islands.
    if key in orb_parts:
        mask=np.ones(len(v),bool)
        mask[np.concatenate(orb_parts[key])]=False
        for refs in fields.values():
            field=refs.get(key)
            if not isinstance(field,Field):continue
            good=mask[field.rows]
            refs[key]=Field(len(v),field.rows[good],field.values[good])
    albedo=render(parts,s.frame,style='albedo')
    for spec in info['sensors']:
        short,side=spec['slot'],spec['side']
        x,y,r,_,_=f['eyes'][short]
        c=np.array([x,y,spec['z']])
        offsets=[spec['index'],*spec['attached']]
        metric=dict(mode='Articulated eye globe',components=len(offsets),radius=r)
        if not keep:
            theta=np.linspace(0.,np.pi*2.,90)
            u,w=albedo.pixels(x+1.31*r*np.cos(theta),y+1.31*r*np.sin(theta))
            u=np.clip(np.rint(u).astype(int),0,albedo.depth.shape[1]-1)
            w=np.clip(np.rint(w).astype(int),0,albedo.depth.shape[0]-1)
            ok=albedo.owners[w,u]==info['owner']
            color=np.median(albedo.rgb[w[ok],u[ok]],axis=0) if ok.sum()>4 else np.median(parts[info['owner']].tex,axis=(0,1))
            color=np.clip((color/255.)**2.2,.002,1.)
            helper,diff,n=lid_sheet(a,key,v,axes,c,r,color,short)
            metric.update(surface=helper[1],lid_rows=len(diff))
        for label,dx,dy,weight in drive_mappings(short,side,x,count==1):
            blink=label.startswith('eyeBlink')
            if blink and not keep:
                add(fields,label,helper,len(diff),np.arange(len(diff)),diff*weight)
                fields[label][helper].normal_override=n if weight==1. else None
            if not blink:
                rotate=Rotation.from_rotvec(np.radians([-dy*21.,dx*24.,0.])).as_matrix()
            for k in offsets:
                p=pieces[k]
                part=parts[p.part]
                q=s.frame.local(p.xyz)
                mat=part.local_axes(s.frame)
                if blink:
                    if keep:
                        rel=q-c
                        delta=np.column_stack((0.*rel[:,0],-.91*rel[:,1],-.12*rel[:,2]))
                    else:delta=np.array([0.,0.,-.29*r])-.089*(q-c)
                else:
                    delta=(q-c)@(rotate-np.eye(3)).T
                    if not spec['attached']:delta+=r*np.array([dx*.068,dy*.058,0.])
                add(fields,label,part.key,len(v) if part.key==key else len(part.xyz),p.ids,weight*delta@mat,combine=True)
        metrics[short]=metric
    if count==1:metrics['R']=dict(mode='Shared central globe')
    if count>2:report['notes'].append('Extra eyes follow the main gaze and can also be posed individually.')
    if f['evidence'].get('unmarked'):report['notes'].append('Some globes have no separate iris. A slight shift helps show the gaze without painting a pupil.')
    if keep:report['notes'].append('With topology locked, closure compresses the original eye surface.')
    return metrics
