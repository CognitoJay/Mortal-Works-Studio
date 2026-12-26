"""Profile-local expression controls for rigged monsters, quadrupeds and machines.

Build only sparse morph fields. No retopology, inserted eye geometry or claim
that a single fused surface can open a cavity or articulate separate panels.
"""
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from scipy.optimize import minimize
from face_sdk import write_json
from motion import BASIS
from portrait04 import ORDER, SparseField, source_keys


def ramp(x,a,b):
    u=np.clip((x-a)/(b-a),0.,1.)
    return u*u*(3.-2.*u)


def head_frame(a,axes,bounds):
    """An animal can be looking sideways. Estimate a local plane of symmetry.

    Minimize the trimmed mirrored nearest-surface distance over yaw and offset.
    Accept a large turn only when both sides of the skull support that plane.
    """
    lo,hi=bounds
    span=hi-lo
    unit=np.max(span)
    points=[]
    for ni,node in enumerate(a.doc['nodes']):
        if 'mesh' not in node:continue
        world=a.world_matrix(ni)
        for p in a.doc['meshes'][node['mesh']]['primitives']:
            v=a.array(p['attributes']['POSITION'])
            v=v[::max(1,len(v)//150000)]
            xyz=(v@world[:3,:3].T+world[:3,3])@BASIS@axes.T
            q=(xyz-lo)/span
            points.append(xyz[((q>-.04)&(q<1.04)).all(1)]/unit)
    if not points or sum(map(len,points))<350:return axes,bounds
    points=np.vstack(points)
    sample=points[::max(1,len(points)//6000)]
    focus=sample[::max(1,len(sample)//950)]
    origin=np.median(sample[:,:2],axis=0)
    tree=cKDTree(sample)
    def score(v):
        yaw,offset=v
        right=np.array([np.cos(yaw),np.sin(yaw)])
        proj=(focus[:,:2]-origin)@right-offset
        mirror=focus.copy()
        mirror[:,:2]-=2*proj[:,None]*right
        d=tree.query(mirror,k=1)[0]
        return np.mean(np.minimum(d,np.quantile(d,.8)))+.0005*yaw**2
    starts=min((score((t,0.)),t) for t in np.linspace(-1.,1.,13))[1]
    ans=minimize(score,(starts,0.),method='Powell',tol=.0003)
    yaw,offset=ans.x
    if not (.12<abs(yaw)<1.22 and ans.fun<.033 and ans.fun<.7*score((0.,0.))):
        return axes,bounds
    c,s=np.cos(yaw),np.sin(yaw)
    rotation=np.array([[c,s,0.],[-s,c,0.],[0.,0.,1.]])
    center=(origin@rotation[0,:2]+offset)*unit
    local=points@rotation.T*unit
    left,right=np.quantile(local[:,0],[.01,.99])-center
    if min(-left,right)<.65*max(-left,right):return axes,bounds
    width=max(abs(left),abs(right))*1.06
    front,back=np.quantile(local[:,1],[.001,.995])
    if min(width,back-front)<.06*unit:return axes,bounds
    return rotation@axes,np.array([[center-width,front,lo[2]],[center+width,back,hi[2]]])


def components(a,key,part):
    """Find disconnected pieces fully inside the face box, accounting for UV seams."""
    ids,p,_,count,label=part
    prim=a.primitive(*key)
    tri=(a.array(prim['indices']) if 'indices' in prim else np.arange(count)).reshape(-1,3)
    lookup=np.full(count,-1,dtype='i4')
    lookup[ids]=np.arange(len(ids))
    tri=lookup[tri]
    inside=(tri>=0).all(1)
    boundary=tri[~inside].ravel()
    boundary=boundary[boundary>=0]
    if not inside.any():return
    _,weld=np.unique(np.round(p,5),axis=0,return_inverse=True)
    faces=weld[tri[inside]]
    n=int(weld.max())+1
    links=coo_matrix((np.ones(faces.size,dtype='u1'),(faces.ravel(),faces[:,[1,2,0]].ravel())),shape=(n,n))
    groups=connected_components(links,directed=False)[1][weld]
    skip=set(groups[boundary])
    order=np.argsort(groups)
    for g in np.split(order,np.flatnonzero(np.diff(groups[order]))+1):
        if len(g)>=3 and groups[g[0]] not in skip:
            yield g


def panels(a,parts):
    """Identify a sliding lower plate and independent, similarly sized eye panels."""
    possible=defaultdict(list)
    for key,part in parts.items():
        _,p,_,_,name=part
        for group in components(a,key,part):
            lo=p[group].min(0)
            hi=p[group].max(0)
            x,y,z=.5*(lo+hi)
            w,d,h=hi-lo
            if y>.67 or d>.66 or z<.015 or z>.88:continue
            if (.10<x<.90 and abs(x-.5)<.15 and .13<w<.94 and h<.44 and z<.47):
                explicit=any(word in name for word in ('jaw','mandible','chin','lower mouth'))
                if explicit or (z<.36 and y<.4 and w>.24):
                    possible['jaw'].append((2.*explicit+w-abs(z-.24)-y,key,group,[w,h]))
            if .35<z<.84 and .075<abs(x-.5)<.46 and .035<w<.45 and h<.31:
                explicit=any(word in name for word in ('eye','shutter','lens','optic','lid'))
                if explicit or (.44<z<.72 and y<.33 and .075<w<.36):
                    side='L' if x>.5 else 'R'
                    score=2.*explicit-abs(z-.56)-.7*y-abs(abs(x-.5)-.21)+.35*w
                    possible[side].append((score,key,group,[w,h]))
    chosen={}
    if possible['jaw']:
        chosen['jaw']=max(possible['jaw'],key=lambda t:t[0])[1:3]
    best=-np.inf
    for l in sorted(possible['L'],key=lambda t:-t[0])[:8]:
        for r in sorted(possible['R'],key=lambda t:-t[0])[:8]:
            u,v=[parts[t[1]][1][t[2]].mean(0) for t in (l,r)]
            delta=np.abs(u-[1.-v[0],v[1],v[2]])
            ratio=np.maximum(l[3],r[3])/np.maximum(.01,np.minimum(l[3],r[3]))
            if np.any(delta>[.12,.14,.11]) or np.max(ratio)>2.:continue
            score=l[0]+r[0]-np.sum(delta)
            if score>best:
                best=score
                chosen.update(L=l[1:3],R=r[1:3])
    return chosen


def pupil_pair(asset,parts):
    """Look for compact bilateral pupil clusters on the animal's base color.

    Work with the actual UV rows, including seams, so the landmarks stay in
    head space on side-facing eyes. Reject weak, dispersed or unmatched pairs.
    """
    from texture04 import decode
    clouds=[]
    cache={}
    doc=asset.doc
    for key,(ids,p,_,_,_) in parts.items():
        prim=asset.primitive(*key)
        if 'material' not in prim:continue
        mat=doc['materials'][prim['material']].get('pbrMetallicRoughness',{})
        ref=mat.get('baseColorTexture',{})
        attr='TEXCOORD_'+str(ref.get('texCoord',0))
        if 'index' not in ref or attr not in prim['attributes'] or 'extensions' in ref:continue
        source=doc['textures'][ref['index']].get('source')
        if source is None:continue
        image=doc['images'][source]
        if 'bufferView' not in image:continue
        if source not in cache:
            view=doc['bufferViews'][image['bufferView']]
            start=view.get('byteOffset',0)
            cache[source]=decode(bytes(asset.blob[start:start+view['byteLength']]))
        tex=cache[source]
        h,w=tex.shape[:2]
        uv=asset.array(prim['attributes'][attr])[ids]
        u,v=np.floor(uv*[w,h]).astype('i8').T
        clouds.append(np.column_stack((p,tex[v%h,u%w,:3].mean(1))))
    if not clouds:return {}
    data=np.vstack(clouds)
    x,y,z,lum=data.T
    band=(z>.375)&(z<.7)&(y>.08)&(y<.56)
    found={}
    for side,sign in [('L',1.),('R',-1.)]:
        rows=np.flatnonzero(band&((x-.5)*sign>.076))
        if len(rows)<32:return {}
        sel=rows[np.argsort(lum[rows])[:max(12,len(rows)//16)]]
        cluster=data[sel,:3]
        if (np.median(lum[sel])>.78*np.median(lum[rows]) or
                np.any(cluster.std(0)>[.09,.07,.055])):return {}
        found['eye'+side]=np.median(cluster,0)
    x,y,z=found['eyeL']
    if np.any(abs(found['eyeR']-[1.-x,y,z])>[.13,.09,.08]):return {}
    return found


def guides(points,profile,panels,parts):
    """Estimate bilateral supports from the occupied surface in head space."""
    animal=profile=='animal'
    x,y,z=points.T
    result={}
    for side,sign in [('L',1.),('R',-1.)]:
        if side in panels:
            key,group=panels[side]
            result['eye'+side]=parts[key][1][group].mean(0)
            continue
        # Quadruped eyelids sit on the sides of the skull behind the muzzle.
        # For a biped, seek a pair on the frontal surface beneath the brow.
        target=np.array([.5+sign*(.17 if animal else .19),.33 if animal else .08,.43 if animal else .55])
        scale=np.array([.105,.12,.10]) if animal else np.array([.10,.16,.10])
        metric=np.sum(((points-target)/scale)**2,axis=1)
        metric[(x-.5)*sign<.06]=np.inf
        use=np.flatnonzero(metric<9.)
        if len(use)>=3:
            local=points[use]
            center=np.average(local,axis=0,weights=np.exp(-1.2*metric[use]))
            result['eye'+side]=.75*center+.25*target
    if 'jaw' in panels:
        key,group=panels['jaw']
        result['mouth']=parts[key][1][group].mean(0)
    else:
        near=(abs(x-.5)<.23)&(z<.54)&(z>.01)
        if near.any():
            front=np.quantile(y[near],.08)
            band=near&(y<=front+.19)
            if np.count_nonzero(band)>=3:
                zz=np.quantile(z[band],[.04,.96])
                if animal:
                    height=np.clip(zz[0]+.05,.08,.39)
                else:
                    height=np.clip(zz[0]+(.44 if profile=='robot' else .38)*np.ptp(zz),.14,.40)
                result['mouth']=np.array([.5,front+.09,height])
    return result


def protect_slivers(asset,key,part,fields):
    """Project unsafe displacements back onto a positive signed area.

    Narrow imported triangles can fold even under a smooth displacement.
    Correct in the direction of the signed area gradient and propagate the
    adjustment to UV duplicates. Leave inactive rows and source morphs alone.
    """
    ids,_,_,count,_=part
    controls={k:v[key] for k,v in fields.items() if isinstance(v.get(key),SparseField)}
    if not controls:return 0
    prim=asset.primitive(*key)
    pos=asset.array(prim['attributes']['POSITION'])
    tri=(asset.array(prim['indices']) if 'indices' in prim else np.arange(count)).reshape(-1,3)
    active=np.zeros(count,bool)
    active[ids]=True
    tri=tri[active[tri].any(1)]
    if not len(tri):return 0
    rows,t=np.unique(tri,return_inverse=True)
    t=t.reshape(-1,3)
    p=pos[rows].astype('f8')
    _,weld=np.unique(p,axis=0,return_inverse=True)
    n=len(p)
    def normal(x):
        return np.cross(x[:,1]-x[:,0],x[:,2]-x[:,0])
    rest=normal(p[t])
    mag=(rest*rest).sum(1)
    valid=mag>1.e-24
    changed=set()
    values={k:v.at(rows).astype('f8') for k,v in controls.items()}
    alone=[(k,) for k in values]
    mixed=[('BlinkL','BlinkR','JawAh'),('BlinkL','BlinkR','BrowUpL','BrowUpR')]
    cases=alone+[keys for keys in mixed if all(k in values for k in keys)]
    for _ in range(6):
        issues=0
        for keys in cases:
            posed=(p+sum(values[k] for k in keys))[t]
            area=(normal(posed)*rest).sum(1)
            bad=valid&(area<.17*mag)
            if not bad.any():continue
            issues+=1
            x=posed[bad]
            grad=np.cross(x[:,[1,2,0]]-x[:,[2,0,1]],rest[bad,None,:])
            local=t[bad].ravel()
            strength=np.stack([np.linalg.norm(values[k][local],axis=1) for k in keys])
            strength/=np.maximum(1.e-18,strength.sum(0))
            grad*=strength.sum(0).reshape(-1,3,1)
            gain=(.27*mag[bad]-area[bad])/np.maximum((grad*grad).sum((1,2)),1.e-50)
            step=(grad*gain[:,None,None]).reshape(-1,3)
            for k,mass in zip(keys,strength):
                if not mass.any():continue
                corr=np.zeros((n,3))
                np.add.at(corr,weld[local],step*mass[:,None])
                values[k]+=corr[weld]*(np.any(values[k]!=0.,axis=1)[:,None])
                changed.add(k)
        if not issues:break
    for k in changed:
        fields[k][key]=SparseField(count,rows,values[k])
    return len(changed)


def build(a,out,profile,fit):
    """Build head-local controls after body skinning. Supports an open NpzFile."""
    if profile not in ('animal','monster','robot'):raise ValueError('Unknown face profile')
    axes=np.asarray(fit['axes'],float)
    bounds=np.asarray(fit['face_bounds'],float)
    if (axes.shape!=(3,3) or bounds.shape!=(2,3) or not np.isfinite(bounds).all()
            or not np.allclose(axes@axes.T,np.eye(3),atol=2.e-4)
            or np.min(bounds[1]-bounds[0])<1.e-6):
        raise ValueError('Invalid fitted head frame')
    if profile=='animal':axes,bounds=head_frame(a,axes,bounds)
    lo,hi=bounds
    span=hi-lo
    names=list(fit['roles'])
    head=names.index('Head')
    pivot=np.asarray(fit['world_cm'][head],float)@axes.T*.01
    if not np.isfinite(pivot).all():raise ValueError('Invalid head pivot')
    parts={}
    for ni,node in enumerate(a.doc['nodes']):
        if 'mesh' not in node:continue
        mi=node['mesh']
        mesh=a.doc['meshes'][mi]
        world=a.world_matrix(ni)
        frame=world[:3,:3].T@BASIS@axes.T
        inverse=np.linalg.inv(frame)
        shift=world[:3,3]@BASIS@axes.T-lo
        for j,prim in enumerate(mesh['primitives']):
            attrs=prim['attributes']
            xyz=a.array(attrs['POSITION'])
            p=(xyz@frame+shift)/span
            ix=np.flatnonzero(((p>-.14)&(p<1.14)).all(1))
            if len(ix)<3:continue
            label=' '.join([node.get('name',''),mesh.get('name','')]).lower()
            if any(k in label for k in ('backpack','weapon','cloak','cape','shoulder')):continue
            # Reject rows bound to distant limbs crossing the head box.
            if 'JOINTS_0' in attrs and 'WEIGHTS_0' in attrs:
                jnt=a.array(attrs['JOINTS_0'])[ix]
                mass=a.array(attrs['WEIGHTS_0'])[ix]
                if np.issubdtype(mass.dtype,np.integer):mass=mass.astype(float)/np.iinfo(mass.dtype).max
                ix=ix[((jnt==head)*mass).sum(1)>.05]
            if len(ix)>=3:parts[mi,j]=ix,p[ix],inverse,len(xyz),label

    active=panels(a,parts) if profile=='robot' else {}
    refs=source_keys(a)
    fields=defaultdict(dict)
    for name,values in refs.items():fields[name].update(values)
    points=np.vstack([part[1] for part in parts.values()]) if parts else np.empty((0,3))
    marks=guides(points,profile,active,parts)
    pupils=pupil_pair(a,parts) if profile=='animal' else {}
    marks.update(pupils)
    if 'face_marks' in fit:
        for label,values in fit['face_marks'].items():
            if label not in ('eyeL','eyeR','mouth'):continue
            q=np.asarray(values,float)
            if q.shape!=(3,) or not np.all(np.isfinite(q)) or np.any(q<0) or np.any(q>1):
                raise ValueError('Head-space markers must lie inside the fitted head')
            marks[label]=q
    animal=profile=='animal'
    robot=profile=='robot'
    for key,(ids,p,inverse,count,label) in parts.items():
        x,y,z=p.T
        # Keep the field zero at the crop. This avoids discontinuities where a
        # single connected skin leaves the fitted head region.
        base=np.prod(ramp(p,-.14,.01)*ramp(p,1.14,.99),axis=1)
        def setfield(name,delta,rows=None):
            if name in refs:return
            rows=np.arange(len(ids)) if rows is None else np.sort(rows)
            value=np.broadcast_to(delta,(len(rows),3))@inverse
            field=SparseField(count,ids[rows],value)
            if len(field.rows)>=3:fields[name][key]=field
        def move(name,weight,dx=0.,dy=0.,dz=0.):
            delta=np.column_stack((weight*dx,weight*dy,weight*dz))*span
            setfield(name,delta)
        if 'jaw' in active:
            k,group=active['jaw']
            if k==key:
                # A prismatic joint is rigid at every interpolated morph dose.
                setfield('JawAh',span*[0.,.025,-.112],group)
        elif 'mouth' in marks:
            mx,my,mz=marks['mouth']
            lower=mz+(.30 if animal else .04)*(y-my)
            jaw=base*ramp(y,my+(.69 if animal else .51),my)*ramp(z-lower,.085,-.095)
            jaw*=ramp(abs(x-mx),.48,.21)
            if robot:
                move('JawAh',jaw,dy=.012,dz=-.064)
            else:
                # Hinge about the back of the mandible in metric space.
                hinge=np.clip((pivot-lo)/span,[.3,my+.28,mz],[.7,.87,mz+.22])
                angle=.12 if animal else .16
                s,c=np.sin(angle),np.cos(angle)
                by=(y-hinge[1])*span[1]
                bz=(z-hinge[2])*span[2]
                delta=np.column_stack((np.zeros_like(x),by*(c-1.)-bz*s,by*s+bz*(c-1.)))
                setfield('JawAh',jaw[:,None]*delta)
                lip=base*np.exp(-.5*(((x-mx)/.19)**2+((z-lower)/.096)**2+((y-my)/.215)**2))
                move('MBP',lip,dx=-.05*(x-mx),dy=.018,dz=-.23*(z-lower))
                move('OO',lip,dx=-.24*(x-mx),dy=-.064,dz=-.024)
                move('EE',lip,dx=.16*(x-mx),dz=-.015)
                snout=base*np.exp(-.5*(((x-mx)/.16)**2+((z-lower-.105)/.11)**2+((y-my)/.19)**2))
                move('Sneer',snout,dy=.016,dz=.052)
                if not animal:
                    cheek=base*np.exp(-.5*(((abs(x-mx)-.19)/.11)**2+((z-mz)/.102)**2+((y-my)/.245)**2))
                    move('Smile',cheek,dx=.034*np.tanh((x-mx)*16.),dz=.067)
                    move('Frown',cheek,dz=-.051)
                else:
                    move('Puff',snout,dx=.31*(x-mx),dy=-.024)
        for side,sign in [('L',1.),('R',-1.)]:
            if side in active:
                k,group=active[side]
                if k==key:
                    setfield('Blink'+side,span*[0.,.025,-.086],group)
                    setfield('BrowUp'+side,span*[0.,0.,.043],group)
                continue
            if 'eye'+side not in marks:continue
            ex,ey,ez=marks['eye'+side]
            distance=((x-ex)/(.16 if animal else .14))**2+((y-ey)/(.14 if animal else .19))**2
            support=base*ramp(sign*(x-.5),.008,.09)*ramp(distance,3.4,.42)
            radius=np.clip(.083*span[1]/span[2],.05,.081) if animal else .081
            eyelid=support*ramp(abs(z-ez),radius*2.18,radius*.74)
            move('Blink'+side,eyelid,dy=.008,dz=-.72*(z-ez+radius*.115))
            eyebrow=support*np.exp(-.5*((z-ez-.115)/.083)**2)
            move('BrowUp'+side,eyebrow,dz=.048)
    corrected=sum(protect_slivers(a,key,part,fields) for key,part in parts.items())
    controls=[name for name in ORDER if fields.get(name)]
    frame=dict(profile=profile,axes=axes.tolist(),face_bounds=bounds.tolist(),units='normalized right, back, up')
    record=dict(source_sha256=a.source_sha,frame=frame,face_marks={k:q.tolist() for k,q in marks.items()})
    write_json(Path(out)/'face-markers.json',record)
    notes=['Review the head guides. Fused surface controls preserve the original topology.']
    if 'jaw' not in active:notes.append('Jaw motion follows the existing lower surface. No mouth interior was added.')
    eye_text='Sliding eye panels' if 'L' in active else 'Surface compression. Separate eyelids and gaze are unverified.'
    if robot and active:notes.append('Rigid sliding parts include '+', '.join(sorted(active))+'.')
    status='Limited facial motion' if controls else 'Needs face markers'
    report=dict(status=status,controls=controls,eyes=eye_text,landmarks=record,notes=notes,
                source_keys=list(refs),rigid_parts=sorted(active),profile=profile,
                paired_pupils=bool(pupils),corrected_fields=corrected,
                source_face=dict(rows=len(points),primitives=len(parts)))
    return {name:fields[name] for name in controls},report
