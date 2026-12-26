"""Isolate expression targets on a high-resolution single mesh.
Preserve every triangle, material, shading row, UV and weight. The shared collar
vertices have identical bind and shading attributes and no expression deltas.
"""
from copy import deepcopy
from pathlib import Path
import numpy as np

def separate_head(a,ni,mi,pi,v,f,out,preserve=False):
    doc=a.doc;mesh=doc['meshes'][mi]
    node=doc['nodes'][ni];p=mesh['primitives'][pi]
    skip=(ni,mi,pi,v,None)
    if preserve or len(v)<78000 or p.get('targets') or 'weights' in node or 'weights' in mesh or len(mesh['primitives'])!=1 or 'extensions' in p:return skip
    if sum(n.get('mesh')==mi for n in doc['nodes'])!=1:return skip
    if any(c['target'].get('node')==ni for anim in doc.get('animations',[]) for c in anim.get('channels',[])):return skip
    if 'extensions' in node:return skip
    faces=(a.array(p['indices']).ravel() if 'indices' in p else np.arange(len(v))).reshape(-1,3)
    level=float(f['mouth'][1])-55.
    mask=np.max(v[faces,1],axis=1)>level
    if mask.mean()>.45 or mask.mean()<.012:return skip
    def subset(rows):
        used=np.zeros(len(v),bool)
        used[rows]=True
        keep=np.flatnonzero(used)
        inv=np.full(len(v),-1,'i4');inv[keep]=np.arange(len(keep))
        result=deepcopy(p)
        idx=inv[rows].astype('u4')
        result['indices']=a.add_array(idx.ravel(),'SCALAR')
        for k,ref in p['attributes'].items():
            old=doc['accessors'][ref]
            data=a.array(ref)[keep]
            new=a.add_array(data,old['type'],k=='POSITION')
            if old.get('normalized'):doc['accessors'][new]['normalized']=True
            result['attributes'][k]=new
        return result,keep
    body,bids=subset(faces[~mask])
    head,hids=subset(faces[mask])
    shared,ib,ih=np.intersect1d(bids,hids,assume_unique=True,return_indices=True)
    if len(shared) and np.max(v[shared,1])>f['mouth'][1]-47.:return skip
    # Duplicate the transform and the skin link, without reparenting any source node.
    face_mesh=dict(name='MW • Face surface',primitives=[head])
    head_mi=len(doc['meshes']);head_ni=len(doc['nodes'])
    sibling={k:deepcopy(val) for k,val in node.items() if k in ('skin','translation','matrix','scale','rotation')}
    sibling.update(mesh=head_mi,name='MW • Face')
    roots=[sc['nodes'] for sc in doc.get('scenes',[]) if ni in sc.get('nodes',[])]
    roots.extend(n['children'] for n in doc['nodes'] if ni in n.get('children',[]))
    if not roots:return skip
    for refs in roots:refs.append(head_ni)
    mesh['primitives']=[body]
    doc['meshes'].append(face_mesh);doc['nodes'].append(sibling)
    # Keep an exact map for verifying regressions on user meshes. No skin data
    # or pose is inferred from a filename or a supplied rigged sample.
    np.savez(out/'collar-check.npz',body=mi,face=head_mi,body_rows=ib,face_rows=ih,original_rows=shared)
    report=dict(rows_before=len(v),body_rows=len(bids),face_rows=len(hids),shared_boundary_rows=len(shared),
                triangle_count=len(faces),morph_row_reduction=round(1.-len(hids)/len(v),5),collar_height=level)
    return head_ni,head_mi,0,v[hids],report
