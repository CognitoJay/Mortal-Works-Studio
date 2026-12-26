"""Append sparse expression targets, transported normals and portable weight animation."""
from collections import defaultdict
import numpy as np
from surface import triangles
from solve import Field

def trim(a):
    """Collect stale attributes left by world-space baking and lip separation.
    Skip assets with unfamiliar buffer references. Image payloads are copied byte for byte.
    """
    doc=a.doc
    ex=set(doc.get('extensionsUsed',[]))
    permitted=('KHR_materials_','KHR_texture_transform','KHR_lights_punctual','KHR_mesh_quantization',
               'EXT_texture_webp','KHR_texture_basisu','KHR_animation_pointer','KHR_mesh_primitive_restart')
    if any(not name.startswith(permitted) for name in ex):return
    if any('sourceControlPointAccessor' in p.get('extras',{}) for m in doc['meshes'] for p in m['primitives']):return
    refs=[];views=[]
    def take(obj,key,dest=refs):
        if key in obj:dest.append((obj,key))
    for m in doc.get('meshes',[]):
        for p in m['primitives']:
            take(p,'indices')
            for attrs in [p['attributes'],*p.get('targets',[])]:
                for k in attrs:take(attrs,k)
    for anim in doc.get('animations',[]):
        for s in anim['samplers']:take(s,'input');take(s,'output')
    for s in doc.get('skins',[]):take(s,'inverseBindMatrices')
    def packed(name,refs):
        keep=sorted(set(row[k] for row,k in refs))
        remap={x:i for i,x in enumerate(keep)}
        entries=[doc[name][i] for i in keep]
        for row,key in refs:row[key]=remap[row[key]]
        doc[name]=entries
        return entries
    accessors=packed('accessors',refs)
    for x in accessors:
        take(x,'bufferView',views)
        if 'sparse' in x:
            for k in ['indices','values']:take(x['sparse'][k],'bufferView',views)
    for img in doc.get('images',[]):take(img,'bufferView',views)
    selected=packed('bufferViews',views)
    blob=bytearray()
    for view in selected:
        pos=view.get('byteOffset',0)
        blob.extend(b'\0'*(-len(blob)%4))
        view['byteOffset']=len(blob)
        blob.extend(memoryview(a.blob)[pos:pos+view['byteLength']])
    a.blob=blob


def _area(pos, triangles):
    a,b,c = pos[triangles].transpose(1,0,2)
    return np.cross(b-a,c-a)


def _sum_faces(n, tri, face):
    return np.stack([sum(np.bincount(ids, weights=values, minlength=n) for ids in tri.T)
                     for values in face.T],axis=1)


def _transport(normals, before, after):
    # Rotate the authored normal by the change in the area-weighted one-ring.
    # This preserves intentional shading offsets and leaves stationary rows exact.
    l0=np.linalg.norm(before,axis=1)
    l1=np.linalg.norm(after,axis=1)
    keep=(l0>1e-15)&(l1>l0*.08)
    a=before/np.maximum(l0[:,None],1e-18)
    b=after/np.maximum(l1[:,None],1e-18)
    cos=np.einsum('ij,ij->i',a,b)
    # Slivers that fold across the lid or lip margin have no reliable normal.
    keep&=(cos>.05)&(cos<1.-1.e-10)
    out=np.zeros_like(normals,dtype='f4')
    w=np.cross(a[keep],b[keep])
    v=np.cross(w,normals[keep])
    out[keep]=v+np.cross(w,v)/(1.+cos[keep,None])
    return out



def write_sparse(a,count,field,bounds=True):
    desc=dict(componentType=5126,count=int(count),type='VEC3')
    zero=[0.,0.,0.]
    if field is not None and len(field.rows):
        if field.n!=count:raise ValueError('Morph size differs from its source surface')
        def view(data):
            a.blob.extend(b'\0'*(-len(a.blob)%4))
            views=a.doc.setdefault('bufferViews',[])
            views.append(dict(buffer=0,byteOffset=len(a.blob),byteLength=int(data.nbytes)))
            a.blob.extend(np.ascontiguousarray(data).tobytes())
            return len(views)-1
        small=field.rows[-1]<65536
        typ=5123 if small else 5125
        index=view(field.rows.astype('u2' if small else 'u4'))
        desc['sparse']=dict(count=len(field.rows),indices=dict(bufferView=index,componentType=typ),
                            values=dict(bufferView=view(field.values)))
        if bounds:
            low=field.values.min(0);high=field.values.max(0)
            if len(field.rows)<count:
                low=np.minimum(0.,low);high=np.maximum(0.,high)
            desc.update(min=low.tolist(),max=high.tolist())
    elif bounds:desc.update(min=zero,max=zero.copy())
    a.doc['accessors'].append(desc)
    return len(a.doc['accessors'])-1

def morph_accessor(asset,delta):
    """Studio R11 representation for the reversible pose basis."""
    delta=np.asarray(delta,dtype='f4')
    if delta.ndim!=2 or delta.shape[1]!=3 or not len(delta) or not np.isfinite(delta).all():
        raise ValueError('Invalid displacement in a captured expression.')
    ids=np.flatnonzero(np.any(delta!=0,axis=1))
    if len(ids)>.55*len(delta):return asset.add_array(delta,'VEC3',True)
    idx=write_sparse(asset,len(delta),Field(len(delta),ids,delta[ids]),False)
    entry=asset.doc['accessors'][idx]
    sparse=entry.pop('sparse',None)
    entry.update(min=delta.min(0).tolist(),max=delta.max(0).tolist())
    if sparse:entry['sparse']=sparse
    return idx

def normal_fields(a,p,refs):
    """Transport only the one-rings affected by the union of generated fields."""
    if not refs or 'NORMAL' not in p['attributes']:return {}
    desc=a.doc['accessors'][p['attributes']['NORMAL']]
    if desc['componentType']!=5126:return {}
    v=a.array(p['attributes']['POSITION']).astype('f8')
    n=a.array(p['attributes']['NORMAL']).astype('f8')
    tri=triangles(a,p)
    active=np.zeros(len(v),bool)
    for field in refs.values():active[field.rows]=True
    region=tri[active[tri].any(1)]
    if not len(region):return {}
    active[region.ravel()]=True
    region=tri[active[tri].any(1)]
    ids,local=np.unique(region,return_inverse=True)
    t=local.reshape(-1,3)
    xyz=v[ids];base=_area(xyz,t);rest=_sum_faces(len(ids),t,base)
    found={}
    for name,field in refs.items():
        if field.normal_override is not None:
            override=np.asarray(field.normal_override)
            if override.shape!=n.shape or not np.isfinite(override).all():raise ValueError('Invalid mobile surface normals.')
            found[name]=Field(len(v),np.arange(len(n)),override-n)
            continue
        changes=field.at(ids)
        moved=np.any(changes!=0,axis=1)
        changing=moved[t].any(1)
        if not changing.any():continue
        touch=t[changing]
        diff=_area(xyz+changes,touch)-base[changing]
        after=rest+_sum_faces(len(ids),touch,diff)
        normals=_transport(n[ids],rest,after)
        normals[np.max(np.abs(normals),axis=1)<.00009]=0.
        if np.any(normals):found[name]=Field(len(v),ids,normals)
    return found

def target_names(mesh):
    arity=len(mesh['primitives'][0].get('targets',[]))
    names=list(mesh.get('extras',{}).get('targetNames',[f'Original {i+1}' for i in range(arity)]))
    if len(names)!=arity or any(len(p.get('targets',[]))!=arity for p in mesh['primitives']):
        raise ValueError("Existing blend shapes must have consistent names and counts across material slots.")
    return names

def control_names(mesh,bindings=None):
    """Get logical control names in physical index order, hiding superseded slots."""
    if bindings is None:bindings=mesh.get('extras',{}).get('mortalWorksBindings',{})
    labels=target_names(mesh)
    if not bindings:return labels
    remap={v:k for k,v in bindings.items()}
    return [None if n in bindings else remap.get(n,n) for n in labels]

def install(a,fields,bindings=None):
    bindings=bindings or {}
    fields={bindings.get(name,name):refs for name,refs in fields.items()}
    reverse={v:k for k,v in bindings.items()}
    doc=a.doc
    affected=sorted({mi for refs in fields.values() for mi,pi in refs})
    active={}
    totals=defaultdict(int)
    for mi in affected:
        m=doc['meshes'][mi]
        old=target_names(m)
        enabled=[name for name in fields if any(k[0]==mi for k in fields[name])]
        new=[name for name in enabled if name not in old]
        labels=old+new
        for pi,p in enumerate(m['primitives']):
            key=mi,pi
            count=doc['accessors'][p['attributes']['POSITION']]['count']
            refs={name:fields[name][key] for name in new if key in fields[name] and isinstance(fields[name][key],Field)}
            normals=normal_fields(a,p,refs)
            empty=None
            for name in new:
                value=fields[name].get(key)
                if isinstance(value,dict):target=dict(value)
                elif value is not None:
                    target={'POSITION':write_sparse(a,count,value)}
                    if name in normals:
                        target['NORMAL']=write_sparse(a,count,normals[name],False)
                        totals[name]+=len(normals[name].rows)
                else:
                    if empty is None:empty=write_sparse(a,count,None)
                    target={'POSITION':empty}
                p.setdefault('targets',[]).append(target)
        m.setdefault('extras',{})['targetNames']=labels
        if bindings:m['extras']['mortalWorksBindings']=bindings
        m['weights']=list(m.get('weights',[0.]*len(old)))+[0.]*len(new)
        if len(m['weights'])!=len(labels):raise ValueError('Invalid source morph defaults.')
        for ni,node in enumerate(doc['nodes']):
            if node.get('mesh')!=mi:continue
            if 'weights' in node:node['weights']=list(node['weights'])+[0.]*len(new)
            active[ni]=(control_names(m,bindings),[reverse.get(k,k) for k in enabled])
            if not new:continue
            for clip in doc.get('animations',[]):
                for ch in clip['channels']:
                    if ch['target'].get('node')!=ni or ch['target'].get('path')!='weights':continue
                    if not old:raise ValueError("Source animates a surface that has no blend shapes.")
                    sampler=dict(clip['samplers'][ch['sampler']])
                    original=a.array(sampler['output']).reshape(-1,len(old))
                    values=np.pad(original,((0,0),(0,len(new))))
                    sampler['output']=a.add_array(values.ravel().astype('f4'),'SCALAR')
                    if sum(c['sampler']==ch['sampler'] for c in clip['channels'])==1:
                        clip['samplers'][ch['sampler']]=sampler
                    else:
                        ch['sampler']=len(clip['samplers'])
                        clip['samplers'].append(sampler)
    return active,dict(totals)

def add_clip(a,active,title,frames):
    """One weight channel per affected node, including explicit neutral on unused surfaces."""
    if not frames or not active:return
    clips=a.doc.setdefault('animations',[])
    existing={x.get('name') for x in clips}
    prefix=title;i=2
    while title in existing:
        title=prefix+' '+str(i);i+=1
    supported={n for _,names in active.values() for n in names}
    if not any(any(k in supported and v for k,v in f.items()) for _,f in frames):return
    times=np.array([t for t,_ in frames],dtype='f4')
    if times[0]<0 or not (np.diff(times)>0).all():raise ValueError('Invalid animation sample times.')
    clip=dict(name=title,channels=[],samplers=[])
    inp=a.add_array(times,'SCALAR',True)
    for ni,(labels,enabled) in active.items():
        node=a.doc['nodes'][ni];m=a.doc['meshes'][node['mesh']]
        neutral=node.get('weights',m['weights'])
        values=np.tile(neutral,(len(times),1)).astype('f4')
        for k,(_,pose) in enumerate(frames):
            for name,value in pose.items():
                if name in enabled:values[k,labels.index(name)]=value
        idx=len(clip['samplers'])
        clip['samplers'].append(dict(input=inp,output=a.add_array(values.ravel(),'SCALAR'),interpolation='LINEAR'))
        clip['channels'].append(dict(sampler=idx,target=dict(node=int(ni),path='weights')))
    clips.append(clip)
    return title
