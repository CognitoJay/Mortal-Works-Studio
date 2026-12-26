"""Editable posed glTF, including renderers that initialize all blend weights at zero."""
import base64, copy, hashlib, json, zlib
import numpy as np
from export_face import morph_accessor

BASIS='MW Return To Neutral'
SAVED='MW Saved Pose'
RESET='MW Reset'

def restore_authoring(asset):
    anchor=asset.doc.get('extras',{}).get('mortalWorksPoseBasis')
    if anchor is None:return
    packed=zlib.decompressobj()
    raw=packed.decompress(base64.b64decode(anchor['sourceDocument']),64*1024*1024)
    if not packed.eof:raise ValueError('Invalid or oversized pose metadata')
    source=json.loads(raw)
    prefix=asset.blob[:anchor['sourceBytes']]
    if len(prefix)!=anchor['sourceBytes'] or hashlib.sha256(prefix).hexdigest()!=anchor['sourceBufferSHA256']:
        raise ValueError('Original neutral buffer in this posed file has changed')
    asset.doc=source;asset.blob=prefix

def weight_track(asset,anim,node,inp,values):
    idx=len(anim['samplers'])
    anim['samplers'].append(dict(input=inp,output=asset.add_array(values.astype('f4').ravel(),'SCALAR'),interpolation='LINEAR'))
    anim['channels'].append(dict(sampler=idx,target=dict(node=node,path='weights')))

def portable_base(asset,requested):
    doc=asset.doc
    if not any(requested.values()):return
    # Retain the exact neutral document and binary prefix so the same standalone
    # file can be re-edited, reset, or saved repeatedly without accumulating error.
    original=json.dumps(doc,separators=(',',':'),allow_nan=False).encode()
    anchor=dict(sourceDocument=base64.b64encode(zlib.compress(original,9)).decode('ascii'),
                sourceBytes=len(asset.blob),sourceBufferSHA256=hashlib.sha256(asset.blob).hexdigest())
    by_node={}
    for mi,mesh in enumerate(doc['meshes']):
        names=mesh.get('extras',{}).get('targetNames',[])
        applied=[(names.index(n),w) for n,w in requested.items() if w and n in names]
        if not applied:continue
        if BASIS in names:raise ValueError('Neutral basis name is reserved')
        for p in mesh['primitives']:
            source=asset.array(p['attributes']['POSITION'])
            posed=source.astype('f8')
            for index,w in applied:
                accessor=p['targets'][index].get('POSITION')
                if accessor is not None:posed+=asset.array(accessor)*float(w)
            posed=posed.astype('f4')
            if not np.array_equal(posed,source):p['attributes']['POSITION']=asset.add_array(posed,'VEC3',True)
            basis={'POSITION':morph_accessor(asset,source-posed)}
            # The default expression is the new base, including its shading.
            # An inverse normal delta restores the authored surface for Reset
            # and for animation clips that already drive the expression.
            normals=[(p['targets'][index]['NORMAL'], w) for index,w in applied
                     if 'NORMAL' in p['targets'][index]]
            if normals and 'NORMAL' in p['attributes']:
                original_n=asset.array(p['attributes']['NORMAL'])
                current=original_n.astype('f8')
                for accessor,w in normals:
                    current+=asset.array(accessor)*float(w)
                length=np.linalg.norm(current,axis=1)
                changed=(length>1.e-8)&np.any(current!=original_n,axis=1)
                if changed.any():
                    baked=original_n.astype('f4')
                    baked[changed]=current[changed]/length[changed,None]
                    p['attributes']['NORMAL']=asset.add_array(baked,'VEC3')
                    basis['NORMAL']=morph_accessor(asset,original_n-baked)
            p['targets'].append(basis)
        old=len(names)
        mesh['extras']['targetNames']=names+[BASIS]
        mesh['weights']=list(mesh.get('weights',[0.]*old))+[0.]
        for ni,node in enumerate(doc['nodes']):
            if node.get('mesh')!=mi:continue
            if 'weights' in node:node['weights']=list(node['weights'])+[0.]
            by_node[ni]=(mesh,node,names)
    times=asset.add_array(np.array([0.,1.],'f4'),'SCALAR',True)
    for anim in doc.get('animations',[]):
        seen=set()
        for ch in anim['channels']:
            target=ch['target'];ni=target.get('node')
            if target.get('path')!='weights' or ni not in by_node:continue
            seen.add(ni)
            sampler=anim['samplers'][ch['sampler']].copy()
            vals=asset.array(sampler['output']).reshape(-1,len(by_node[ni][2]))
            compensate=np.ones((len(vals),1),dtype='f4')
            if sampler.get('interpolation')=='CUBICSPLINE':
                compensate[::3]=0;compensate[2::3]=0
            sampler['output']=asset.add_array(np.column_stack((vals,compensate)).ravel(),'SCALAR')
            ch['sampler']=len(anim['samplers']);anim['samplers'].append(sampler)
        if anim.get('name','').startswith('MW '):
            # A one-eye clip must neutralize any saved jaw/gaze on other nodes.
            for ni in sorted(by_node.keys()-seen):
                mesh,node,_=by_node[ni]
                row=np.array(node.get('weights',mesh['weights']),'f4');row[-1]=1.
                weight_track(asset,anim,ni,times,np.tile(row,(2,1)))
    all_nodes={}
    for ni,node in enumerate(doc['nodes']):
        if 'mesh' not in node:continue
        mesh=doc['meshes'][node['mesh']]
        names=mesh.get('extras',{}).get('targetNames',[])
        if set(names)&set(requested):all_nodes[ni]=(mesh,node,names)
    for title,values in ((SAVED,requested),(RESET,{})):
        anim=dict(name=title,channels=[],samplers=[])
        for ni,(mesh,node,names) in all_nodes.items():
            row=np.array(node.get('weights',mesh['weights']),'f4')
            for n,w in values.items():
                if n in names:row[names.index(n)]=w
            if BASIS in names:row[names.index(BASIS)]=1.
            weight_track(asset,anim,ni,times,np.tile(row,(2,1)))
        if anim['channels']:doc.setdefault('animations',[]).append(anim)
    doc.setdefault('extras',{})['mortalWorksPoseBasis']=anchor
