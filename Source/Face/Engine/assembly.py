"""Find mechanical faces from oriented concentric parts, independent of a human face detector.

Use only geometry: a common surface normal, repeated lens stacks, the width of
the surrounding housing, and the offset of an independent mouth panel.
"""
import numpy as np
from dataclasses import dataclass
from collections import defaultdict
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from surface import length,unit,Frame,bounds,welded
from landmarks import DIRECTIONS,orient
from raster import render

@dataclass
class Piece:
    part:int
    ids:np.ndarray
    xyz:np.ndarray
    mid:np.ndarray
    axis:np.ndarray
    radius:float
    radial:float
    flat:float

def components(p):
    tri=p.tri
    first,reverse=welded(p.xyz,max(1.e-10,np.max(np.ptp(p.xyz,0))*3.e-7))
    linked=reverse[tri]
    graph=coo_matrix((np.ones(linked.size,'u1'),(linked.ravel(),linked[:,[1,2,0]].ravel())),shape=(len(first),)*2)
    count,labels=connected_components(graph,directed=False)
    if count==1:
        yield np.arange(len(p.xyz),dtype='i4')
        return
    labels=labels[reverse]
    order=np.argsort(labels)
    slices=np.r_[0,np.cumsum(np.bincount(labels))]
    for j in np.flatnonzero(np.diff(slices)>=12)[:550]:
        yield order[slices[j]:slices[j+1]]

def inspect(parts,force=False):
    sizes=np.linalg.norm(np.ptp(np.vstack([p.xyz[::max(1,len(p.xyz)//3000)] for p in parts]),0))
    out=[]
    for i,p in enumerate(parts):
        if len(p.xyz)>165000 and not force:continue
        for ids in components(p):
            if len(ids)<10 or len(ids)>350000:continue
            ids=np.sort(ids)
            pts=p.xyz[ids]
            if np.max(np.ptp(pts,0))<sizes*.00265:continue
            avg=pts.mean(0)
            eig,axes=np.linalg.eigh(np.cov(pts.T))
            if eig[-2]<1.e-16:continue
            plane=(pts-avg)@axes
            offset=.5*(plane.max(0)+plane.min(0))
            plane-=offset
            center=avg+offset@axes.T
            radial=np.linalg.norm(plane[:,1:],axis=1)
            radius=float(np.max(radial))
            flat=float(np.ptp(plane[:,0])/max(radius,1.e-10))
            # Uniform angular support distinguishes a cylinder from the
            # sharp or rounded corner clusters of a panel.
            angle=np.arctan2(plane[:,2],plane[:,1])
            shell=radial>radius*.945
            coverage=len(np.unique(np.floor((angle[shell]+np.pi)*24/(2.*np.pi))))/24.
            roundness=coverage*min(1.,eig[1]/eig[2]*1.15)
            out.append(Piece(i,ids,pts,center,axes[:,0],radius,float(roundness),flat))
    return out

def optics(pieces):
    disks=[i for i,q in enumerate(pieces) if q.radial>.72 and q.flat<1.24]
    if len(disks)<2 or len(disks)>650:return []
    stacks=[]
    used=set()
    for i in sorted(disks,key=lambda k:-pieces[k].radius):
        if i in used:continue
        main=pieces[i]
        front=main.axis
        rows=[i]
        for j in disks:
            if j==i or j in used:continue
            p=pieces[j]
            if p.radius<.135*main.radius or abs(front@p.axis)<.977:continue
            d=p.mid-main.mid
            if abs(d@front)>main.radius*1.85 or length(d-front*(d@front))>main.radius*.108:continue
            rows.append(j)
        if len(rows)>=2:
            used.update(rows)
            stacks.append(rows)
    return stacks

def candidates(pieces,stacks,forward,up):
    # Try both normals of each plane. The lips and broad cranial shell
    # establish the vertical direction even on a rolled model.
    for i,row in enumerate(stacks):
        a=pieces[row[0]]
        if len(row)<3:continue
        for j in range(i,len(stacks)):
            other=stacks[j]
            b=pieces[other[0]]
            if len(other)<3 or b.radius<.65*a.radius:continue
            delta=b.mid-a.mid
            sep=length(delta)
            if i!=j and (not 1.88<sep/a.radius<7.6 or abs(a.axis@b.axis)<.97 or abs(delta@a.axis)>sep*.18):continue
            for side in [-1,1]:
                normal=a.axis*side
                if forward!='auto' and normal@DIRECTIONS[forward]<.63:continue
                if i==j:
                    # Single optics require strong nested evidence.
                    if len(row)<3:continue
                    options=[orient(normal,np.array(value)) for k,value in DIRECTIONS.items() if abs(normal@value)<.83]
                else:
                    upright=unit(np.cross(normal,delta))
                    options=[orient(normal,upright),orient(normal,-upright)]
                for axes in options:
                    if up!='auto' and axes[:,1]@DIRECTIONS[up]<.7:continue
                    origin=.5*(a.mid+b.mid)
                    scale=sep/36. if i!=j else a.radius/14.
                    yield Frame(origin,axes,scale),[i,j] if i!=j else [i]

def propose(pieces,stacks,forward='auto',up='auto'):
    if not stacks:return []
    centers=np.array([p.mid for p in pieces])
    radii=np.array([p.radius for p in pieces])
    queue=[]
    for frame,indices in candidates(pieces,stacks,forward,up):
        coords=frame.local(centers)
        x,y,z=coords.T
        rr=radii/frame.scale
        main=stacks[indices[0]][0]
        # The small disc lies farther out than the outer mounting ring.
        mount=stacks[indices[0]]
        smallest=min(mount,key=lambda k:rr[k])
        outward=z[smallest]-z[main]
        if outward<-.2:continue
        total=np.max(np.ptp(coords,0))
        if total<20.:continue
        # Mouth slot and chin plates are measured in the candidate frame.
        near=np.flatnonzero((abs(x)<9.)&(y< -8.)&(y> -53.)&(z> -38.)&(z<12.)&(rr>5.5)&(rr<60.))
        lips=[];jaws=[]
        for k in near:
            q=frame.local(pieces[k].xyz)
            lo,hi=q.min(0),q.max(0)
            w,h,d=hi-lo
            if abs((hi[0]+lo[0])*.5)>w*.15 or hi[2]<-15.:continue
            if 15.<w<62. and 1.<h<13.5 and w/h>3.25 and d<17. and -44.<y[k]<-13.:
                score=.3*min(11.,w/h)+.10*(hi[2]+6)-.004*(y[k]+26.)**2-.064*abs(w-39.)
                lips.append((score,k,lo,hi))
            if 25.<w<94. and 8.<h<38. and w/h>1.23 and 2.<d<75. and -52.<y[k]<-17.:
                jaws.append((k,lo,hi))
        if not lips:continue
        head=np.flatnonzero((abs(x)<11.)&(abs(y)<15.)&(z<1.)&(z> -55.)&(rr>28.)&(rr<85.))
        plates=0
        for k in head:
            q=frame.local(pieces[k].xyz)
            size=np.ptp(q,0)
            if size[0]>50. and size[1]>21. and size[0]<131. and q[:,2].max()>-22.:plates+=1
        if not plates:continue
        pair=len(indices)>1
        sensors=indices[:]
        for j,stack in enumerate(stacks):
            if j in sensors or len(stack)<3:continue
            k=stack[0]
            if (abs(x[k])<38. and -15.<y[k]<30. and abs(z[k])<9. and
                rr[main]*.31<rr[k]<rr[main]*1.31 and abs(frame.axes[:,2]@pieces[k].axis)>.96):
                sensors.append(j)
        if not pair and len(sensors)>1:continue
        if pair and len(sensors)>2 and abs(np.mean([x[stacks[j][0]] for j in sensors]))>5.:continue
        score,k,lo,hi=max(lips,key=lambda a:a[0])
        valid=[(idx,u,v) for idx,u,v in jaws if abs(v[1]-lo[1])<4. and u[1]<lo[1]-6. and v[2]>hi[2]-6.]
        # Symmetric companion stacks that do not belong to this face (ear
        # hardware and neck sockets) receive a substantial down-weight.
        strength=score+min(4.,plates*.65)+min(2.,outward*.52)+sum(min(5.,len(stacks[j]))*.54 for j in sensors)
        if valid:strength+=1.4
        strength+=.45*max(frame.axes[1,1],frame.axes[2,1])+.08*frame.axes[2,2]
        if not pair:strength-=.7
        if strength<6.6:continue
        queue.append((strength,frame,sensors,k,lo,hi,valid))
    return sorted(queue,key=lambda item:-item[0])


def find(parts,forward='auto',up='auto',force=False,pieces=None):
    if pieces is None:pieces=inspect(parts,force)
    if len(pieces)<4:return
    groups=optics(pieces)
    candidates=propose(pieces,groups,forward,up)
    if not candidates:return
    for strength,frame,sensors,k,lo,hi,jaws in candidates[:4]:
        center=frame.local(pieces[k].mid)
        eye_specs={};switches=[]
        s=render(parts,frame)
        valid=True
        for i,index in enumerate(sensors):
            stack=groups[index]
            ring=pieces[stack[0]]
            x,y,z=frame.local(ring.mid)
            r=ring.radius/frame.scale
            if not (1.3<r<24.):valid=False;break
            read=float(s.sample(x,y))
            # A real sensor must face outward. A wheel, knob or buried fastener
            # may resemble one in projection, but cannot be the visible pupil.
            visible=max(np.max(frame.local(pieces[j].xyz)[:,2]) for j in stack)
            if abs(read-visible)>max(.74,.18*r):valid=False;break
            side=('L' if x>=0 else 'R') if len(sensors)>1 else 'L'
            tag=side if i<2 else 'Aux'+str(i-1)
            eye_specs[tag]=[float(x),float(y),float(r),float(r),0.]
            moving=[int(j) for j in stack if pieces[j].radius<ring.radius*.635]
            switches.append(dict(name=tag,side=side,group=list(map(int,stack)),moving=moving))
        if not valid or not eye_specs:continue
        if len(sensors)==1:eye_specs['R']=eye_specs['L'].copy()
        jaw=[];cy=float(center[1]-15.)
        if jaws:
            j,bot,top=max(jaws,key=lambda row:row[2][0]-row[1][0])
            cy=float(bot[1]);jaw=[int(j)]
            for i,q in enumerate(pieces):
                if i==j or i==k:continue
                v=frame.local(q.mid)
                if (abs(v[0]-center[0])<(top[0]-bot[0])*.47 and bot[1]<v[1]<top[1]-1.4
                    and top[2]-2.8<v[2]<top[2]+4.1 and q.radius/frame.scale<(top[0]-bot[0])*.46):
                    jaw.append(i)
        mx,my=map(float,center[:2])
        half=float((hi[0]-lo[0])*.5)
        curve=np.column_stack((np.linspace(mx-half,mx+half,129),np.full(129,my)))
        support=int(pieces[k].part)
        if not force:
            # A tessellated mouth lining can be as flat as a display.
            # Its two outer rows are, however, shared with the face.
            from scipy.spatial import cKDTree
            candidate=parts[support]
            if any(name in candidate.label for name in ('tongue','teeth','dental','inner lip')):continue
            mucosa=False
            for p in parts:
                if p is candidate or len(p.xyz)<max(380,len(candidate.xyz)*2):continue
                close=cKDTree(p.xyz).query(candidate.xyz)[0]<frame.scale*.025
                if close.sum()>=12 and close.mean()>.095 and np.ptp(frame.local(candidate.xyz[close])[:,0])>half*1.36:
                    mucosa=True
                    break
            if mucosa:continue
        evidence=dict(sensor_count=len(sensors),geometric_score=round(float(strength),3),
            rigid_chin=bool(jaw),sensor_layers=[len(q['group']) for q in switches])
        info=dict(profile='robot',method='Independent optical assemblies and panel geometry',
            eyes=eye_specs,mouth=[mx,my,half],nose=[mx,my*.55,float(s.sample(mx,my*.55))],
            chin=[mx,cy,float(hi[2])],curve=curve.tolist(),evidence=evidence,scale=1.,
            confidence=min(.98,.51+.03*float(strength)),quality=dict(strength=float(strength)),
            assembly=dict(sensors=switches,jaw=jaw,mount=support,parts=len(pieces),force=force,panel_z=float(hi[2])))
        return s,info

def assemble(a,parts,s,f,out,keep,report):
    from mechanism import camera_lens,spectrum
    from solve import add
    from eyes import shifts
    from export_face import target_names
    info=f['assembly']
    pieces=inspect(parts,info.get('force',True))
    if len(pieces)!=info['parts']:raise ValueError('Panel structure changed. Refit the source mesh.')
    main=parts[info['mount']]
    v=s.frame.local(main.xyz)
    key=main.key
    axes=main.local_axes(s.frame)
    channels=defaultdict(dict)
    report.update(source_face=dict(mesh=main.mi,primitive=main.pi,node=main.ni,rows=len(v)),partition=None,
                  original_keys=target_names(a.doc['meshes'][main.mi]),assembly=f['evidence'])
    # Custom pieces may share one primitive and their vertex indices must
    # remain distinct. Each repeated drive adds disjoint rows to the field.
    def rigid(targets,name,piece,delta):
        p=parts[piece.part]
        add(targets,name,p.key,len(p.xyz),piece.ids,
            np.broadcast_to(np.asarray(delta)@p.local_axes(s.frame),(len(piece.ids),3)),combine=True)
    for index in info['jaw']:
        piece=pieces[index]
        for channel,delta in [('jawOpen',[0.,-6.28,0.]),('jawLeft',[1.45,-.5,0.]),('jawRight',[-1.45,-.5,0.]),
                              ('jawForward',[0.,-.28,1.16]),('mouthClose',[0.,.44,0.])]:
            rigid(channels,channel,piece,delta)
    report['mouth']=dict(route='Rigid lower jaw assembly' if info['jaw'] else 'Fixed speech display',pieces=len(info['jaw']))
    report['eyes']={}
    for index,spec in enumerate(info['sensors']):
        short=spec['name']
        half=spec['side']
        side,sign=('Left',1.) if half=='L' else ('Right',-1.)
        loc=f['eyes'][short]
        r=loc[2]
        local=defaultdict(dict)
        center=abs(loc[0])<.35 or len(info['sensors'])==1
        moving=spec['moving']
        description=dict(mode='Original lens group',radius=r)
        if not keep:
            description=camera_lens(a,local,key,v,axes,s,f,side,short,sign,bool(moving))
        for j in moving:
            piece=pieces[j]
            for name,dx,dy in shifts(side):rigid(local,name,piece,[dx*r*.254,dy*r*.236,0.])
            if keep:rigid(local,'eyeBlink'+side,piece,[0.,0.,-r*.49])
        description['moving_components']=len(moving)
        report['eyes'][short]=description
        def merge(label,part,field,dose):
            from solve import Field
            others=channels[label]
            adjusted=field if dose==1. else Field(field.n,field.rows,field.values*dose)
            others[part]=others[part].plus(adjusted) if part in others else adjusted
        for name,refs in local.items():
            for part,field in refs.items():
                if not name.endswith(side):merge(name,part,field,1.);continue
                primary=name[:-len(side)]
                if short.startswith('Aux'):merge(primary+short,part,field,1.)
                merge(name,part,field,.5 if center else 1.)
                if center:
                    base={'eyeLookIn':'eyeLookOut','eyeLookOut':'eyeLookIn'}.get(primary,primary)
                    merge(base+('Right' if side=='Left' else 'Left'),part,field,.5)
    if len(info['sensors'])==1:
        report['eyes']['R']=dict(mode='Shared central sensor')
    if not keep:
        report['anatomy']=spectrum(a,channels,key,v,axes,s,f)
        report['notes'].append('Original optics use independent rigid motion. Extra shutters follow the main eyes and also have individual controls.')
    else:report['notes'].append('Keeping topology preserves the physical optics. It omits added shutter and speech surfaces.')
    return channels
