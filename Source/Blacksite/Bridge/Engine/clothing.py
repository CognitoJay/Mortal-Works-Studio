"""Attach a separate, aligned garment. Never change the input body's mesh or skin.

Geometry and materials are carried into the body GLB. Surface projection and
four-way weight transfer are the original R12 operations in garment_fit.
"""
from copy import deepcopy
from pathlib import Path
import numpy as np
from face_sdk import Asset, sha
from garment_fit import garment_kind, Surface, _transfer


def parts(asset):
    for index, node in enumerate(asset.doc['nodes']):
        if 'mesh' not in node:
            continue
        mesh = asset.doc['meshes'][node['mesh']]
        yield index, node, mesh


def columns(asset, i):
    a = asset.array(i)
    if asset.doc['accessors'][i].get('normalized') and a.dtype.kind in 'ui':
        return np.maximum(-1., a.astype(float)/np.iinfo(a.dtype).max)
    return a


def faces(asset, prim):
    if prim.get('mode',4) != 4 or 'extensions' in prim:
        raise ValueError('Use uncompressed triangulated meshes.')
    pos = columns(asset, prim['attributes']['POSITION']).astype(float)
    indices = asset.array(prim['indices']) if 'indices' in prim else np.arange(len(pos))
    tri = indices.reshape(-1,3).astype('i4')
    if not len(pos) or not len(tri) or tri.min()<0 or tri.max()>=len(pos) or not np.isfinite(pos).all():
        raise ValueError('Invalid garment or body surface.')
    return pos, tri


def donor(body):
    d = body.doc
    garments = d.get('extras',{}).get('mortalWorksBody',{}).get('garments',{}).get('surfaces',[])
    names = {r['name'] for r in garments}
    candidates = []
    for _,node,mesh in parts(body):
        if 'skin' not in node:continue
        if any(obj.get('name') in names for obj in [mesh,node]):continue
        label = node.get('name','')+' '+mesh.get('name','')
        if garment_kind({'name':label}):continue
        if any(s in label.lower() for s in ['eyelash','lashes','brow','beard','hair','groom','teeth','tongue','iris']):continue
        for primitive in mesh['primitives']:
            if primitive.get('extras',{}).get('mortalWorksAttachment'):continue
            if 'JOINTS_0' in primitive['attributes']:
                candidates.append((node['skin'],primitive))
    if not candidates or len(set(s for s,_ in candidates))!=1:
        raise ValueError('Choose one character with a shared body skeleton for the garment.')
    index = candidates[0][0]
    skin = d['skins'][index]
    count = len(skin['joints'])
    if not 1<=count<=2048:raise ValueError('Unsupported joint count for this outfit.')
    binds = body.array(skin['inverseBindMatrices']).reshape(-1,4,4).transpose(0,2,1) if 'inverseBindMatrices' in skin else np.tile(np.eye(4),(count,1,1))
    basis = np.stack([body.world_matrix(k) for k in skin['joints']])@binds
    if np.max(np.abs(basis-basis[0]))>2.e-4:
        raise ValueError('Return the character to the bind pose before adding a separate garment.')
    vertices=[]; triangles=[]; joints=[]; weights=[]
    offset=0
    for _,prim in candidates:
        pos,tri=faces(body,prim)
        attrs=prim['attributes']
        slots=sorted(k[-1] for k in attrs if k.startswith('JOINTS_'))
        j=np.hstack([columns(body,attrs['JOINTS_'+k]) for k in slots])
        w=np.hstack([columns(body,attrs['WEIGHTS_'+k]) for k in slots])
        if not np.isfinite(w).all() or j.max()>=count or np.max(np.abs(w.sum(1)-1.))>.012:
            raise ValueError('The character has invalid skin weights.')
        vertices.append(pos);triangles.append(tri+offset)
        joints.append(j);weights.append(w)
        offset+=len(pos)
    width=max(x.shape[1] for x in joints)
    pad=lambda rows:np.vstack([np.pad(row,((0,0),(0,width-row.shape[1]))) for row in rows])
    pos=np.vstack(vertices)
    return index, Surface(pos,np.vstack(triangles)),pad(joints),pad(weights),count,np.linalg.inv(basis[0]),float(np.ptp(pos,axis=0).max())


def resources(a, garment):
    """Merge embedded resources by index. Material extensions can also refer to textures."""
    d=a.doc
    src=garment.doc
    if any('uri' in x for x in src.get('images',[])) or any('uri' in x for x in src.get('buffers',[])):
        raise ValueError('Embed the fabric textures and buffers in the garment GLB.')
    if set(src.get('extensionsUsed',[])) & {'EXT_meshopt_compression','KHR_draco_mesh_compression','KHR_materials_variants'}:
        raise ValueError('Use an uncompressed outfit without material variants.')
    for field in ['extensionsUsed','extensionsRequired']:
        for ext in src.get(field,[]):
            if ext not in d.setdefault(field,[]):d[field].append(ext)
    offsets={key:len(d.get(key,[])) for key in ('bufferViews','accessors','images','samplers','textures','materials')}
    def add(items,key,kind):
        if key in items:items[key]+=offsets[kind]
    def rebase(item):
        if isinstance(item,dict):
            for key,value in item.items():
                if key.lower().endswith('texture') and isinstance(value,dict):
                    add(value,'index','textures')
                rebase(value)
        elif isinstance(item,list):
            for value in item:rebase(value)
    a.blob.extend(bytes(-len(a.blob)%4))
    base=len(a.blob)
    a.blob.extend(garment.blob)
    for key in offsets:
        for item in deepcopy(src.get(key,[])):
            if key=='bufferViews':item['byteOffset']=item.get('byteOffset',0)+base
            if key=='accessors':
                add(item,'bufferView','bufferViews')
                for sub in item.get('sparse',{}).values():
                    if isinstance(sub,dict):add(sub,'bufferView','bufferViews')
            if key=='images':add(item,'bufferView','bufferViews')
            if key=='textures':
                add(item,'source','images')
                add(item,'sampler','samplers')
                for sub in item.get('extensions',{}).values():add(sub,'source','images')
            if key=='materials':rebase(item)
            d.setdefault(key,[]).append(item)
    return offsets

def transform(garment, model, refs, offset, matrix, delta=False):
    linear=matrix[:3,:3]
    normal=np.linalg.inv(linear).T
    for name,accessor in list(refs.items()):
        if name.startswith(('WEIGHTS_','JOINTS_')):
            raise ValueError('The garment is already bound. Provide an unskinned garment GLB.')
        if name not in ('POSITION','NORMAL','TANGENT') or np.allclose(matrix,np.eye(4),atol=1.e-8,rtol=0):
            refs[name]=accessor+offset
            continue
        v=columns(garment,accessor)
        xyz=v[:,:3]@(normal if name=='NORMAL' else linear).T
        if name=='POSITION' and not delta:xyz+=matrix[:3,3]
        if name!='POSITION' and not delta:xyz/=np.maximum(1.e-12,np.linalg.norm(xyz,axis=1,keepdims=True))
        if v.shape[1]==4:xyz=np.column_stack((xyz,v[:,3]))
        refs[name]=model.add_array(xyz.astype('f4'),'VEC'+str(xyz.shape[1]),name=='POSITION')


def attach(body_path, cloth_path, out):
    source=Path(cloth_path).resolve()
    if source.suffix.lower()!='.glb' or not source.is_file():raise ValueError('Choose an aligned GLB garment.')
    model=Asset(body_path)
    garment=Asset(source,readonly=True)
    if garment.doc.get('skins') or garment.doc.get('animations'):
        raise ValueError('Use a separate unskinned garment with no existing motion tracks.')
    index, surface, joints, weights, count, inv, height=donor(model)
    offsets=resources(model,garment)
    d=model.doc
    scene=d['scenes'][d.get('scene',0)]
    summary=[]
    original=len(d['meshes'])
    for idx,node,mesh in parts(garment):
        matrix=inv@garment.world_matrix(idx)
        if np.linalg.det(matrix[:3,:3])<=1.e-10:raise ValueError('Apply mirrored or degenerate transforms before binding this garment.')
        result=deepcopy(mesh)
        label=node.get('name') or mesh.get('name') or source.stem
        result['name']=label
        for prim,new in zip(mesh['primitives'],result['primitives']):
            pos,_=faces(garment,prim)
            points=pos@matrix[:3,:3].T+matrix[:3,3]
            tri,bary,anchor,_,_=surface.project(points)
            distances=np.linalg.norm(points-anchor,axis=1)
            gap=float(np.percentile(distances,95)/height)
            if not np.isfinite(gap) or gap>.24:
                raise ValueError('The garment is too far from the body. Check its position and scale.')
            j,w=_transfer(joints,weights,tri,bary,count)
            if np.max(abs(w.sum(1)-1.))>.0001 or not np.isfinite(w).all() or w.min()<0:
                raise ValueError('Could not resolve weights for every garment vertex.')
            attr=new['attributes']
            transform(garment,model,attr,offsets['accessors'],matrix)
            for entry in new.get('targets',[]):transform(garment,model,entry,offsets['accessors'],matrix,True)
            if 'indices' in new:new['indices']+=offsets['accessors']
            if 'material' in new:new['material']+=offsets['materials']
            attr['JOINTS_0']=model.add_array(j,'VEC4')
            attr['WEIGHTS_0']=model.add_array(w,'VEC4')
            summary.append(dict(name=label,rows=len(w),status='Bound to existing skeleton',p95_fraction=gap,
                                method='R12 nearest surface and four-way transfer'))
        scene.setdefault('nodes',[]).append(len(d['nodes']))
        fresh={'name':label,'mesh':len(d['meshes']),'skin':index}
        if node.get('weights'):fresh['weights']=node['weights']
        d['nodes'].append(fresh)
        d['meshes'].append(result)
    if not summary:raise ValueError('No garment surfaces found.')
    extras=d.setdefault('extras',{})
    extras.setdefault('mortalWorksClothing',[]).append(dict(first_mesh=original,source=garment.source_sha,surfaces=summary))
    if 'mortalWorksBody' in extras:
        extras['mortalWorksBody'].setdefault('garments',{}).setdefault('surfaces',[]).extend(summary)
    if sha(body_path)!=model.source_sha or sha(source)!=garment.source_sha:
        raise ValueError('The model or outfit changed while binding. Reopen it first.')
    if out.exists():raise ValueError('Use a new clothing job folder.')
    out.parent.mkdir(exist_ok=True,parents=True)
    model.save(out)
    return summary
