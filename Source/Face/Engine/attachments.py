"""Attach face-local helper surfaces in the original mesh and skin coordinate system."""
import numpy as np
from surface import normals,unit,length,column
from scipy.spatial import cKDTree
from solve import Field,add

def attach(a,key,ref,axes,name,xyz,tri,rgb,roughness=.74,inherit=None,shading=None):
    mi,pi=key;prim=a.primitive(mi,pi)
    attr=prim['attributes']
    xyz=np.asarray(xyz,'f8')
    t=np.asarray(tri,'i4')
    if not np.isfinite(xyz).all() or t.min()<0 or t.max()>=len(xyz):
        raise ValueError('Invalid support geometry on '+name)
    raw=column(a,attr['POSITION'])
    # Evaluate relative to a local anchor to avoid precision loss with remote origins.
    anchor=int(np.argmin(length(ref-xyz.mean(0))))
    pos=raw[anchor]+(xyz-ref[anchor])@axes
    mesh=a.doc['meshes'][mi]
    node=next((n for n in a.doc['nodes'] if n.get('mesh')==mi),{})
    prior=prim.get('targets',[])
    if inherit is None and ('JOINTS_0' in attr or prior):
        lo,hi=xyz.min(0),xyz.max(0)
        near=np.flatnonzero(((ref>lo-20)&(ref<hi+20)).all(1))
        if not len(near):near=np.arange(len(ref))
        inherit=near[cKDTree(ref[near]).query(xyz)[1]]
    targets=[]
    if prior:
        from export_face import target_names,write_sparse
        from inheritance import is_opening
        weights=node.get('weights',mesh.get('weights',[0.]*len(prior)))
        blank=None
        for label,old,w in zip(target_names(mesh),prior,weights):
            displacement=None
            if 'POSITION' in old:
                values=column(a,old['POSITION'])
                if w:pos+=float(w)*values[anchor]
                # Keep identity, placement and scale changes on the helper.
                # Mouth and optic controls get their own local articulation,
                # without transferring a smile rigidly to the whole dental arch.
                if not is_opening(label) and not label.lower().startswith(('blink','eye','jaw','mouth','lip','tongue','gaze','puff','mbp','ee','oo','brow','smile','frown','sneer','squint','dimple smile','viseme')):
                    motion=values[inherit]
                    if w:pos-=float(w)*motion
                    rows=np.flatnonzero(np.any(motion!=0.,axis=1))
                    if len(rows):displacement=write_sparse(a,len(pos),Field(len(pos),rows,motion[rows]))
            if displacement is None:
                if blank is None:blank=write_sparse(a,len(pos),None)
                displacement=blank
            targets.append({'POSITION':displacement})
    pos=pos.astype('f4')
    if np.linalg.det(axes)<0:t=t[:,::-1].copy()
    if shading is None:n=normals(pos.astype('f8'),t)
    else:n=unit(np.asarray(shading)@np.linalg.inv(axes).T)
    n[length(n)<.9]=unit(axes[2])
    at=dict(POSITION=a.add_array(pos,'VEC3',True),NORMAL=a.add_array(n.astype('f4'),'VEC3'))
    if np.asarray(rgb).ndim==2:
        from pigment import helper_palette
        at['TEXCOORD_0'],pbr=helper_palette(a,rgb,roughness,name)
    else:pbr=dict(baseColorFactor=[*rgb,1.],metallicFactor=0.,roughnessFactor=roughness)
    if 'JOINTS_0' in attr:
        for label,idx in attr.items():
            if label.startswith(('JOINTS_','WEIGHTS_')):
                raw=a.array(idx)
                at[label]=a.add_array(raw[inherit],'VEC4')
                if a.doc['accessors'][idx].get('normalized'):a.doc['accessors'][at[label]]['normalized']=True
    mat=a.doc.setdefault('materials',[])
    mat.append(dict(name='MW • '+name,doubleSided=True,pbrMetallicRoughness=pbr))
    new=dict(attributes=at,indices=a.add_array(t.ravel().astype('u4'),'SCALAR'),material=len(mat)-1,
             extras={'mortalWorksAttachment':name})
    if targets:new['targets']=targets
    primitives=a.doc['meshes'][mi]['primitives']
    index=len(primitives);primitives.append(new)
    return mi,index
