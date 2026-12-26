"""Transport authored shading normals with the fitted facial expression fields."""
import numpy as np
from controls import morph_accessor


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


def install_normals(asset, fields, original_counts):
    """Supply only missing NORMAL deltas on *new* position targets.

    Limit calculations to faces touched by the control. The rest sum includes
    the entire one-ring so the falloff region does not acquire a shading seam.
    """
    receipt={}
    for mi,mesh in enumerate(asset.doc['meshes']):
        names=mesh.get('extras',{}).get('targetNames',[])
        for pi,p in enumerate(mesh['primitives']):
            attr=p['attributes']
            if 'NORMAL' not in attr:continue
            work=[(name,target) for i,(name,target) in enumerate(zip(names,p.get('targets',[])))
                  if i>=original_counts.get((mi,pi),0) and name in fields
                  and (mi,pi) in fields[name] and 'NORMAL' not in target and 'POSITION' in target]
            if not work:continue
            points=asset.array(attr['POSITION']).astype(float)
            normals=asset.array(attr['NORMAL']).astype(float)
            if asset.doc['accessors'][attr['NORMAL']]['componentType']!=5126:continue
            tri=(asset.array(p['indices']) if 'indices' in p else np.arange(len(points))).reshape(-1,3)
            area=_area(points,tri)
            rest=_sum_faces(len(points),tri,area)
            for name,target in work:
                offset=asset.array(target['POSITION'])
                moved=np.any(offset!=0,axis=1)
                touched=moved[tri].any(1)
                if not touched.any():continue
                ids,local=np.unique(tri[touched].ravel(),return_inverse=True)
                local=local.reshape(-1,3)
                change=_area(points[ids]+offset[ids],local)-area[touched]
                posed=rest[ids]+_sum_faces(len(ids),local,change)
                delta=_transport(normals[ids],rest[ids],posed)
                count=int(np.any(delta!=0,axis=1).sum())
                if not count:continue
                values=np.zeros(points.shape,dtype='f4')
                values[ids]=delta
                target['NORMAL']=morph_accessor(asset,values)
                receipt[name]=receipt.get(name,0)+count
    return receipt
