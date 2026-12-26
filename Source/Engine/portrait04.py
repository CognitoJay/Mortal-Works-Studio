"""R04 surface expression fitting and localized shape keys. Keeps source UVs and original expressions."""
import numpy as np
from pathlib import Path
from collections import defaultdict
from scipy.ndimage import map_coordinates,gaussian_filter
from face_sdk import write_json
from motion import BASIS
from anatomy04 import length,smooth
from markers04 import inspect,pixel
import seam04

ORDER=('BlinkL','BlinkR','GazeL','GazeR','JawAh','MBP','EE','OO','Smile','Frown','BrowUpL','BrowUpR','BrowDown','Squint','Puff','Sneer','JawLower')
ALIASES={'blink.l':'BlinkL','blink.r':'BlinkR','blinkl':'BlinkL','blinkr':'BlinkR','jaw open':'JawAh','jawah':'JawAh',
         'glance left':'GazeL','glance right':'GazeR','dimple smile':'Smile','smile':'Smile'}

class SparseField:
    """Build localized deltas without expanding every expression to a million points."""
    def __init__(self,count,ids,values):
        assert len(ids)==len(values) and np.shape(values)==(len(ids),3)
        keep=np.any(np.abs(values)>1.e-9,axis=1)
        self.rows=np.asarray(ids[keep],dtype='i4')
        self.values=np.asarray(values[keep],dtype='f4')
        self.n=count
    def at(self,ids):
        ix=np.searchsorted(self.rows,ids)
        out=np.zeros((len(ids),3),'f4')
        if len(self.rows):
            mask=(ix<len(self.rows))&(self.rows[np.minimum(ix,len(self.rows)-1)]==ids)
            out[mask]=self.values[ix[mask]]
        return out
    def put(self,a,n):
        if n!=self.n:raise ValueError('Expression row count mismatch')
        if not len(self.rows):return zero(a,n)
        if self.rows[0]<0 or self.rows[-1]>=n or not np.all(np.diff(self.rows)>0):raise ValueError('Invalid sparse expression rows')
        if not np.all(np.isfinite(self.values)):raise ValueError('Nonfinite expression field')
        def append(v):
            a.blob.extend(b'\0'*(-len(a.blob)%4))
            data=np.ascontiguousarray(v)
            view=dict(buffer=0,byteOffset=len(a.blob),byteLength=data.nbytes)
            refs=a.doc.setdefault('bufferViews',[]);refs.append(view)
            a.blob.extend(data.tobytes())
            return len(refs)-1
        small=self.rows[-1]<65536
        idx=append(self.rows.astype('u2' if small else 'u4'))
        val=append(self.values)
        lo=self.values.min(0);hi=self.values.max(0)
        if len(self.rows)<n:lo=np.minimum(lo,0.);hi=np.maximum(hi,0.)
        desc=dict(count=n,type='VEC3',componentType=5126,min=lo.tolist(),max=hi.tolist(),
                  sparse=dict(count=len(self.rows),indices=dict(bufferView=idx,componentType=5123 if small else 5125),values=dict(bufferView=val)))
        a.doc['accessors'].append(desc)
        return len(a.doc['accessors'])-1

def zero(a,n):
    a.doc['accessors'].append(dict(count=n,type='VEC3',componentType=5126,min=[0.,0.,0.],max=[0.,0.,0.]))
    return len(a.doc['accessors'])-1

def ramp(x,lo,hi):return smooth((x-lo)/(hi-lo))
def gaussian(x,w):return np.exp(-.5*(x/w)**2)

def surface_points(a,ni,pi,d):
    mi=a.doc['nodes'][ni]['mesh']
    prim=a.primitive(mi,pi)
    pos=a.array(prim['attributes']['POSITION'])
    m=a.world_matrix(ni)
    frame=m[:3,:3].T
    points=(pos@frame+(m[:3,3]-d['anchor']@BASIS.T))/d['unit']
    return points,np.linalg.inv(frame)*d['unit']

def main_surface(a,d,f):
    best=None
    mx,my,r=f['mouth']
    for ni,node in enumerate(a.doc['nodes']):
        if 'mesh' not in node:continue
        mi=node['mesh'];mesh=a.doc['meshes'][mi]
        name=node.get('name',mesh.get('name','')).lower()
        for pi,prim in enumerate(mesh['primitives']):
            n=a.doc['accessors'][prim['attributes']['POSITION']]['count']
            if n<180 or prim.get('mode',4)!=4:continue
            if any(word in name for word in ['lashes','eye ','hair','brow','teeth','lid detail']):continue
            v,axes=surface_points(a,ni,pi,d)
            x,y,z=v.T
            band=(abs(x-mx)<30)&(abs(y-my)<18)&(z>f['nose'][2]-37)
            hit=band.sum()
            if hit<6:continue
            score=hit
            if best is None or score>best[0]:best=(score,ni,mi,pi,v,axes)
    return best

def source_keys(a):
    found=defaultdict(dict)
    for mi,mesh in enumerate(a.doc['meshes']):
        names=mesh.get('extras',{}).get('targetNames',[])
        for j,label in enumerate(names):
            name=ALIASES.get(label.lower())
            if name is None:continue
            for pi,p in enumerate(mesh['primitives']):
                if j>=len(p.get('targets',[])):continue
                target=p['targets'][j]
                if 'POSITION' in target:
                    found[name][mi,pi]=dict(target)
    return found

def eye_curve(depth,f,side,pts,visibility):
    """Compress painted detail toward a curved lash line. Keep a positive residual aperture."""
    ex,ey,w,h,slope=f['eyes'][side]
    x,y,z=pts.T
    u=x-ex
    v=y-ey-slope*u
    size=np.clip(w,8.4,14.8)
    t=np.minimum(1.,np.abs(u)/size)
    # Keep the upper lid motion narrower than the lower falloff to avoid
    # dragging a thick eyebrow through the orbital fold.
    top=np.clip(h*.835,3.25,3.82)
    lower=np.clip(h*1.065,3.9,4.55)
    # Broad painted eyes can be marked by hand. The automatic detector caps
    # half-height at 4.65, so this range is reserved for explicit guide edits.
    if h>4.65:
        top=min(6.9,h*.99)
        lower=min(7.6,h*1.07)
    extent=np.where(v>0.,top,lower)*(1.-.39*t*t)
    center=-1.04+1.32*t*t
    weight=ramp(np.abs(u),size*1.22,size*.78)
    weight*=ramp(np.abs(v),extent+np.where(v>0.,3.22,5.32),extent)
    a,b=pixel(x,ey+slope*u+center)
    line_z=map_coordinates(depth,[b,a],order=1,mode='nearest')
    if h>4.65 or abs(slope)>.19:
        weight*=visibility*ramp(abs(z-line_z),17.,9.)
    else:weight*=visibility*ramp(abs(z-line_z),12.,5.)
    move=.962*weight*(center-v)
    dz=weight*(np.clip(line_z-z,-3.1,3.1)*.84+.29)
    return move,dz,weight

def generate(v,axes,d,f,plan,native,brow_only=False,part_kind='skin'):
    mx,my,half=f['mouth'];n=f['nose']
    ey=.5*(f['eyes']['L'][1]+f['eyes']['R'][1])
    x,y,z=v.T
    mask=(np.abs(x-mx)<51.)&(y>my-47.)&(y<ey+38.)&(z>n[2]-53.)
    ids=np.flatnonzero(mask)
    if not len(ids):return {}
    pts=v[ids];x,y,z=pts.T
    front=gaussian_filter(np.maximum(d['depth'],-60.),1.8)
    a,b=pixel(x,y)
    seen=map_coordinates(front,[b,a],order=1,mode='nearest')
    visible=ramp(seen-z,14.,4.)*ramp(z-n[2],-51.,-27.)
    clip=ramp(abs(x-mx),49.,38.)*ramp(y-my,-46.,-31.)*ramp(y-ey,37.,24.)
    support=clip*visible
    u=x-mx;t=y-my
    zeros=np.zeros(len(x))
    fields={}
    def setfield(k,dx=0.,dy=0.,dz=0.):
        if k in native:return
        value=np.column_stack([zeros+dx,zeros+dy,zeros+dz])
        # A misplaced falloff must be caught before serializing a shape.
        if np.max(length(value))>9.5:raise ValueError('Motion extent out of range for '+k)
        if k.startswith('Blink'):
            cx,cy,w,h,_=f['eyes'][k[-1]]
            if np.any((np.abs(value[:,1])>.1)&((abs(x-cx)>w*1.5)|(abs(y-cy)>15))):
                raise ValueError('Blink outside the measured eye region')
        delta=value@axes
        sparse=SparseField(len(v),ids,delta)
        if len(sparse.rows)>2:fields[k]=sparse
    if not brow_only:
        shape=f['scale']
        distance=abs(u)/half
        fade=gaussian(t,8.8)*gaussian(u,half*1.11)*support
        edges=gaussian(abs(u)-half*.93,7.6)*gaussian(t-1.,7.3)*support
        cheeks=gaussian(abs(u)-23.,11.)*gaussian(t-12.,10.)*support*ramp(y,ey+1.,ey-9.)
        smile=4.12*edges+1.72*cheeks
        setfield('Smile',np.tanh(u/6.)*2.62*edges,smile,-1.39*edges+1.14*cheeks)
        setfield('Frown',np.tanh(u/6.)*.74*edges,-3.42*edges-.45*cheeks,.41*edges)
        setfield('Puff',np.tanh(u/6.)*2.54*cheeks,.38*cheeks,3.5*cheeks)
        fill=gaussian(u,half*.85)*gaussian(t-.9,5.7)*support
        setfield('MBP',-.035*u*fill,-.32*t*fill,-.67*fill)
        if plan is not None:
            jaw=plan['jaw'][ids]
        else:
            jaw=ramp(t,2.8,-8.6)*support*gaussian(u,22.)*ramp(t,-45.,-20.)
        if plan is not None:
            setfield('JawAh',0.,-6.65*jaw,-1.27*jaw)
        elif 'JawAh' not in native:
            setfield('JawLower',0.,-3.25*jaw,-.62*jaw)
        lip=gaussian(u,half*1.17)*gaussian(t,8.1)*support
        setfield('EE',.203*u*lip,1.02*edges-1.52*jaw,-.43*lip)
        setfield('OO',-.307*u*lip,-3.92*jaw+.39*lip,3.44*lip-.8*jaw)
        side=ramp(u,-4.,11.)
        upper=gaussian(u-7.2,7.5)*gaussian(t-5.,7.5)*support
        setfield('Sneer',.7*upper,2.56*upper,.76*upper)
    crease=np.zeros(len(x))
    squint=np.zeros(len(x))
    for side,sign in [('L',1),('R',-1)]:
        ex,ey,w,h,m=f['eyes'][side]
        bx=x-ex;by=y-ey-m*bx
        rise=gaussian(bx,11.8)*gaussian(by-11.4,7.2)*ramp(sign*(x-mx),-5.,5.)
        rise*=ramp(by,2.,8.)*support
        if brow_only:rise=np.maximum(rise,.89*support*ramp(sign*(x-mx),-1.,4.))
        setfield('BrowUp'+side,-.37*sign*rise,4.36*rise,.46*rise)
        crease+=rise*ramp(sign*(x-mx),34.,13.)
        if not brow_only:
            if 'Blink'+side not in native and part_kind=='skin':
                move,dz,weight=eye_curve(front,f,side,pts,clip*visible)
                if np.count_nonzero(weight>.42)>24:
                    setfield('Blink'+side,0.,move,dz)
            squint+=gaussian(bx,9.7)*gaussian(by+4.4,4.4)*ramp(by,1.9,-2.9)*support
    setfield('BrowDown',-np.tanh((x-mx)/4.6)*.95*crease,-2.57*crease,1.04*crease)
    if not brow_only:setfield('Squint',0.,1.93*squint,.51*squint)
    return fields


def socket_gain(a,key,v,axes,fields):
    """Bound combined compression on a fused socket without movable eyelids."""
    keys=[k for k in ('BlinkL','BlinkR','Squint') if key in fields.get(k,{})]
    if not keys:return 1.
    prim=a.primitive(*key)
    tri=(a.array(prim['indices']) if 'indices' in prim else np.arange(len(v))).reshape(-1,3)
    moved=np.unique(np.concatenate([fields[k][key].rows for k in keys]))
    hit=tri[np.isin(tri,moved).any(1)]
    if not len(hit):return 1.
    ids,local=np.unique(hit,return_inverse=True)
    local=local.reshape(-1,3)
    q=v[ids]
    def area(p):
        a,b,c=p[local].transpose(1,0,2)
        return np.cross(b-a,c-a)
    initial=area(q)
    norm=(initial*initial).sum(1)
    usable=norm>1.e-12
    inv=np.linalg.inv(axes)
    def change(name):
        field=fields.get(name,{}).get(key)
        return field.at(ids)@inv if isinstance(field,SparseField) else np.zeros_like(q)
    blink=change('BlinkL')+change('BlinkR')
    squint=change('Squint')
    mix=change('Smile')+change('BrowDown')
    # Overlapping blink and squint can invert a coarse polygon. Keep 15% of
    # the original projected area under each tested full-dose combination.
    for gain in (1.,.85,.75,.65,.55,.45,.35,.25,.15,0.):
        poses=(q+gain*blink,q+gain*squint,q+gain*(blink+squint),q+gain*(blink+squint)+mix)
        if all(np.all((area(p)*initial).sum(1)[usable]>=.15*norm[usable]) for p in poses):break
    for name in keys:
        if gain==0.:fields.pop(name)
        else:
            for field in fields[name].values():field.values*=gain
    return gain

def creator_lids(a,fields,main_index):
    """Use the authored rim and lash displacements in a Studio snapshot."""
    if a.doc.get('asset',{}).get('generator')!='Mortal Works Genesis':return False
    pair={'BlinkL':{},'BlinkR':{}}
    for m,mesh in enumerate(a.doc.get('meshes',[])):
        if mesh.get('name') not in ('Skin','Lashes'):continue
        for j,primitive in enumerate(mesh['primitives']):
            attrs=primitive['attributes']
            if '_MW_LID' not in attrs:continue
            xyz=a.array(attrs['POSITION'])
            change=a.array(attrs.pop('_MW_LID'))
            if change.shape!=xyz.shape or not np.all(np.isfinite(change)) or np.max(length(change))>.036:
                raise ValueError('Invalid creator eyelid profile')
            for name,sign in [('BlinkL',1),('BlinkR',-1)]:
                ids=np.flatnonzero(sign*xyz[:,0]>0)
                eye=SparseField(len(xyz),ids,change[ids])
                if len(eye.rows)>12:pair[name][m,j]=eye
    if not all(main_index in v for v in pair.values()):return False
    fields.update(pair)
    return True

def build(a,out,marks=None):
    d,f=inspect(a,out,marks)
    base=main_surface(a,d,f)
    report=dict(status='Review',landmarks=f,source_keys=[],notes=[],controls=[])
    fields=defaultdict(dict)
    complete_markers={'nose','mouth','eyeL','eyeR'}<=set(marks or {})
    if not base or len(f['eyes'])!=2 or (f['warnings'] and not complete_markers):
        report['status']='Needs face markers'
        if base is None:report['notes'].append('No visible face surface.')
        return fields,report
    count,ni,mi,pi,v,axes=base
    native=source_keys(a)
    for name,refs in native.items():fields[name].update(refs)
    report['source_keys']=list(native)
    report['source_face']=dict(mesh=mi,primitive=pi,rows=len(v),mouth_samples=int(count))
    from partition04 import separate_head
    preserve=bool((marks or {}).get('preserve_topology',False))
    ni,mi,pi,v,partition=separate_head(a,ni,mi,pi,v,f,out,preserve)
    report['face_partition']=partition
    prim=a.primitive(mi,pi)
    plan=None
    if 'JawAh' in native:
        report['mouth']='Authored jaw shape'
    elif preserve or (prim.get('targets') and not (f.get('relief') and seam04.passive_shapes(a,prim))):
        report['mouth']='Original surface retained'
    else:
        tri=a.array(prim['indices']).reshape(-1,3) if 'indices' in prim else np.arange(len(v)).reshape(-1,3)
        try:plan=seam04.plan(v,tri,d,f)
        except ValueError as ex:
            report['notes'].append(str(ex))
            report['mouth']='Closed surface'
        if plan:
            new=seam04.install(a,mi,pi,plan,axes,out)
            report['mouth']=plan['meta']
            v=plan['v']
    generated=generate(v,axes,d,f,plan,native)
    for name,field in generated.items():
        fields[name][mi,pi]=field
        if plan:
            rail=np.r_[plan['up'],plan['below']]
            q=field.at(rail)
            n=len(plan['up'])
            delta=np.vstack((q,.5*(q[:n]+q[n:])))
            field=SparseField(len(delta),np.arange(len(delta)),delta)
            if len(field.rows):fields[name][mi,new]=field
    # A separate sculpted brow or tooth surface must follow the adjacent facial skin.
    for idx,node in enumerate(a.doc['nodes']):
        if 'mesh' not in node:continue
        m=node['mesh']
        for j,p in enumerate(a.doc['meshes'][m]['primitives']):
            if (m,j)==(mi,pi) or (plan and (m,j)==(mi,new)):continue
            label=node.get('name','').lower()
            brow='brow' in label
            secondary=(m==mi or 'teeth' in label or 'tooth' in label)
            if not brow and not secondary:continue
            v2,axes2=surface_points(a,idx,j,d)
            if not brow and not (v2[:,1].max()<f['mouth'][1]+20. and abs(v2[:,0].mean())<22.):continue
            aux=generate(v2,axes2,d,f,None,native,brow_only=brow,part_kind='aux')
            for name,field in aux.items():fields[name][m,j]=field
    if 'GazeL' in native and 'GazeR' not in native:
        # Reflect the source gaze field across the face midline to make a mate.
        from scipy.spatial import cKDTree
        for (m,j),target in native['GazeL'].items():
            owner=next(k for k,n in enumerate(a.doc['nodes']) if n.get('mesh')==m)
            q,frame=surface_points(a,owner,j,d)
            change=a.array(target['POSITION'])@np.linalg.inv(frame)
            if np.max(length(change))<.38:continue
            pt=q.copy()
            pt[:,0]=2*f['nose'][0]-pt[:,0]
            dist,ix=cKDTree(q).query(pt,k=3)
            mass=1./np.maximum(.025,dist)**2
            delta=(change[ix]*mass[:,:,None]).sum(1)/mass.sum(1,keepdims=True)
            delta[:,0]*=-1.
            field=SparseField(len(q),np.arange(len(q)),delta@frame)
            if len(field.rows):fields['GazeR'][m,j]=field
    from portrait_lids import fit as fit_lids
    lids=fit_lids(a,(mi,pi),v,axes,d,f,fields,native)
    authored_lids=creator_lids(a,fields,(mi,pi))
    if authored_lids:
        report['eyes']='Genesis eyelid margins and optical discs with matching lashes where present'
        report['lid_rows']={name:{str(k):len(v.rows) for k,v in fields[name].items()} for name in ('BlinkL','BlinkR')}
    elif lids:
        report['eyes']='Paired eyelid rims with separate optical surfaces'
    elif 'BlinkL' in native and 'BlinkR' in native:report['eyes']='Authored eyelids'
    elif 'BlinkL' in fields and 'BlinkR' in fields:
        if f.get('relief'):
            report['eyes']='Socket surface compression. Check the eye guides.'
            report['notes'].append('Depth guides fit the socket surface. No separate eyeballs or gaze.')
            if not native:
                report['socket_gain']=socket_gain(a,(mi,pi),v,axes,fields)
                if report['socket_gain']==0.:
                    report['eyes']='Socket movement withheld to protect the mesh.'
        else:
            report['eyes']='Painted eye compression. Inspect full closure from the side.'
            report['notes'].append('Painted eyes move with the skin. No separate eyeball or gaze rig.')
    else:report['eyes']='Sparse eye geometry. Blinks withheld when unsupported.'
    if lids:
        if lids['gaze']:report['eyes']+=' and horizontal disc gaze'
        if authored_lids:
            for side,details in lids['sides'].items():
                details['lash_rows']=sum(len(field.rows) for key,field in fields['Blink'+side].items() if key!=(mi,pi))
        report['eye_fit']=lids
    names=[k for k in ORDER if fields.get(k)]
    report['controls']=names
    full_lids=authored_lids or lids or {'BlinkL','BlinkR'}<=set(native)
    report['status']='Full motion review' if 'JawAh' in fields and full_lids else 'Limited facial motion'
    write_json(out/'face.json',report)
    return {k:fields[k] for k in names},report

def install(a,fields):
    # Original shape names and neutral values survive. Canonical aliases reuse original accessors.
    doc=a.doc
    affected=sorted({mi for ref in fields.values() for mi,pi in ref})
    active={}
    for mi in affected:
        mesh=doc['meshes'][mi]
        prims=mesh['primitives']
        count=len(prims[0].get('targets',[]))
        if any(len(p.get('targets',[]))!=count for p in prims):raise ValueError('Unequal shape count across material slots')
        old=list(mesh.setdefault('extras',{}).get('targetNames',[f'Original {i}' for i in range(count)]))
        if len(old)!=count:raise ValueError('Inconsistent source shape names')
        enabled=[k for k in fields if any(m==mi for m,p in fields[k])]
        add=[k for k in enabled if k not in old]
        for j,p in enumerate(prims):
            n=doc['accessors'][p['attributes']['POSITION']]['count']
            blank=None
            for name in add:
                f=fields[name].get((mi,j))
                if isinstance(f,dict):target=dict(f)
                elif f is not None:target={'POSITION':f.put(a,n)}
                else:
                    if blank is None:blank=zero(a,n)
                    target={'POSITION':blank}
                p.setdefault('targets',[]).append(target)
        mesh['extras']['targetNames']=old+add
        mesh['weights']=list(mesh.get('weights',[0.]*count))+[0.]*len(add)
        for ni,node in enumerate(doc['nodes']):
            if node.get('mesh')!=mi:continue
            if 'weights' in node:node['weights']=list(node['weights'])+[0.]*len(add)
            active[ni]=(old+add,enabled)
            for anim in doc.get('animations',[]):
                for ch in anim['channels']:
                    if ch['target'].get('node')!=ni or ch['target'].get('path')!='weights' or not add:continue
                    samp=dict(anim['samplers'][ch['sampler']])
                    if not count:raise ValueError('Unexpected weight animation on a mesh without targets')
                    prev=a.array(samp['output']).reshape(-1,count)
                    values=np.pad(prev,((0,0),(0,len(add))))
                    samp['output']=a.add_array(values.ravel().astype('f4'),'SCALAR')
                    ch['sampler']=len(anim['samplers']);anim['samplers'].append(samp)
    return active

def clips(a,active,fields):
    import copy
    doc=a.doc
    anim=doc.setdefault('animations',[])
    clips=[]
    names=set(fields)
    def animate(title,keys,duration=1.4,body=None):
        frames=len(keys)
        if body is not None:
            clip=copy.deepcopy(next(c for c in anim if c['name']==body))
            duration=float(a.array(clip['samplers'][0]['input']).max())
        else:clip=dict(channels=[],samplers=[])
        clip['name']='MW '+title
        controls=set(k for f in keys for k in f)
        if not controls&names:return
        inp=a.add_array(np.linspace(0.,duration,frames,dtype='f4'),'SCALAR',True)
        for ni,(labels,supported) in active.items():
            if not set(supported)&controls:continue
            node=doc['nodes'][ni];mesh=doc['meshes'][node['mesh']]
            vals=np.tile(node.get('weights',mesh['weights']),(frames,1)).astype('f4')
            for k,frame in enumerate(keys):
                for label,w in frame.items():
                    if label in supported:vals[k,labels.index(label)]=w
            target=a.add_array(vals.ravel(),'SCALAR')
            clip['channels'].append(dict(sampler=len(clip['samplers']),target=dict(node=ni,path='weights')))
            clip['samplers'].append(dict(input=inp,output=target,interpolation='LINEAR'))
        if clip['channels']:anim.append(clip);clips.append(clip['name'])
    for name in fields:
        animate(name,[{},{name:.55},{name:1.},{name:.55},{}],.58 if name.startswith('Blink') else 1.55)
    if {'BlinkL','BlinkR'}<=names:animate('Bilateral Blink',[{},{'BlinkL':.44,'BlinkR':.44},{'BlinkL':1.,'BlinkR':1.},{'BlinkL':.31,'BlinkR':.31},{}],.44)
    animate('Smile and raise brows',[{},{'BrowUpL':.7,'BrowUpR':.5,'Smile':.52},{'Smile':1.,'BrowUpL':.32,'Squint':.38},{'Smile':.61},{}],2.)
    if 'JawAh' in names:
        animate('Speech',[{},{'MBP':.86},{'EE':.81},{'JawAh':.85},{'OO':.9},{'JawAh':.51},{'MBP':1.},{'EE':.52},{}],1.88)
    if any(c['name']=='Body check' for c in anim):
        animate('Combined',[{},{'BrowUpL':.5},{'BlinkL':1.,'BlinkR':1.},{'Smile':.53,'GazeL':.38},{'Smile':.86,'JawAh':.41,'BrowUpL':.34},{'Smile':.64},{'Smile':.44,'BlinkL':1.,'BlinkR':1.},{'Smile':.23},{}],body='Body check')
    return clips

