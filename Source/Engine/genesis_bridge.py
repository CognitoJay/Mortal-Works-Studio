"""Fit R04 to a private, freshly exported R19 assembly.

The creator has a purpose-built deformation rig. Keep its bind transforms,
24 original joints and three motion clips. Extend the hands with R04 finger
weights. With clearance enabled, eligible tops can transfer up to 40% per
row between four influences. Preserve the original lower garment weights.
"""
from pathlib import Path
import numpy as np
import rig, bind04, intake04
from motion import BASIS
from face_sdk import Asset, write_json
DIGITS=('thumb','index','middle','ring','pinky')

def role(name):
    stem,sep,side=name.partition('.')
    return (stem.lower() if stem not in ('Root','HipShape','WaistShape') else stem)+sep+side

def read_body(a):
    d=a.doc
    if d.get('asset',{}).get('generator')!='Mortal Works Genesis' or len(d.get('skins',[]))!=1 or len(d['skins'][0]['joints'])!=24:
        raise ValueError('Choose the figure currently open in Create.')
    if d.get('extras',{}).get('mortalWorksBody'):
        raise ValueError('Use the original saved character to refit.')
    pieces=[]
    for label in ('WeldedForm','Skin'):
        ni=next((i for i,n in enumerate(d['nodes']) if n.get('name')==label and 'mesh' in n),None)
        if ni is None:raise ValueError('Missing creator surface '+label)
        mi=d['nodes'][ni]['mesh']
        p=a.primitive(mi,0)
        v=a.array(p['attributes']['POSITION']).astype(float)
        parts=dict(position=v@BASIS,triangles=a.array(p['indices']).reshape(-1,3).astype('i4'),name=label,mesh=mi,primitive=0,node=ni)
        pieces.append(parts)
    return pieces

def extend(source,out,label='',locks=None,clearance=False):
    a=Asset(source)
    pieces=read_body(a)
    if clearance:
        from garment_fit import clear_creator_garments
        wardrobe=clear_creator_garments(a,pieces)
    else:
        wardrobe=dict(status='Keep original garment geometry',surfaces=[])
    d=a.doc
    print('Fitting the bare body and hands under the outfit',flush=True)
    v,t,rows=bind04.geometry(pieces)
    g=bind04.Guides(v,t,locks or {})
    g.fit()
    fit=bind04.bind(g)
    roles=fit['roles'].tolist()
    skin=d['skins'][0]
    ordered=skin['joints']
    points=[a.world_matrix(n)[:3,3] for n in ordered]
    names=[role(d['nodes'][n]['name']) for n in ordered]
    orig_names={str(n):d['nodes'][n]['name'] for n in ordered}
    # Standardize capitalization so the Blender posing rig can locate its chains.
    for n,r in zip(ordered,names):d['nodes'][n]['name']=r
    new_matrices=[]
    into=np.zeros(len(roles),dtype='u2')
    digit=np.zeros(len(roles),bool)
    for k,r in enumerate(roles):
        if not r.startswith(DIGITS):continue
        digit[k]=True
        parent=names.index(roles[fit['parent'][k]])
        dst=len(d['nodes'])
        origin=fit['world_cm'][k]@BASIS.T*.01
        into[k]=len(ordered)
        names.append(r)
        points.append(origin)
        d['nodes'][ordered[parent]].setdefault('children',[]).append(dst)
        d['nodes'].append(dict(name=r,translation=(origin-points[parent]).tolist()))
        ordered.append(dst)
        inv=np.eye(4)
        inv[:3,3]=-origin
        new_matrices.append(inv.T.reshape(-1))
    old_count=24
    changed=0
    if len(ordered)>old_count:
        attr=a.primitive(pieces[0]['mesh'],0)['attributes']
        joints=a.array(attr['JOINTS_0']).astype('u2')
        weights=a.array(attr['WEIGHTS_0']).astype('f4')
        idx=rows[0]
        fitted_j=fit['joints'][idx]
        fitted_w=fit['weights'][idx]
        contribution=fitted_w*digit[fitted_j]
        fraction=np.clip(contribution.sum(axis=1),0.,1.)
        affected=fraction>0.00001
        # Preserve the original wrist-to-arm transition by sharing remaining weight.
        # Only transfer on points actually belonging to the same authored hand.
        sides=np.array([0 if r=='hand.L' else 1 if r=='hand.R' else -1 for r in names])
        for si,side in enumerate(('L','R')):
            src=np.array([r.endswith('.'+side) for r in roles])
            dest=affected&((contribution*src[fitted_j]).sum(axis=1)>0.)
            side_mass=(weights*(sides[joints]==si)).sum(axis=1)
            dest&=side_mass>.4
            if not dest.any():continue
            ids=np.column_stack((joints[dest],into[fitted_j[dest]]))
            mass=np.column_stack((weights[dest]*(1.-fraction[dest,None]),contribution[dest]))
            top=np.argsort(-mass,axis=1,kind='stable')[:,:4]
            take=np.take_along_axis(mass,top,axis=1)
            weights[dest]=take/np.maximum(1.e-8,take.sum(1,keepdims=True))
            joints[dest]=np.where(take>0,np.take_along_axis(ids,top,axis=1),0)
            changed+=int(dest.sum())
        if np.max(np.abs(weights.sum(1)-1.))>1.e-5 or not np.all(np.isfinite(weights)):raise ValueError('Vertex weight check failed')
        totals=np.bincount(joints.ravel(),weights=weights.ravel(),minlength=len(ordered))[24:]
        if np.any(totals<.01):raise ValueError('Incomplete hand correspondence. Try open hands and Portrait quality.')
        attr['JOINTS_0']=a.add_array(joints,'VEC4')
        attr['WEIGHTS_0']=a.add_array(weights,'VEC4')
        matrices=a.array(skin['inverseBindMatrices'])
        skin['inverseBindMatrices']=a.add_array(np.vstack([matrices,new_matrices]).astype('f4'),'MAT4')
    native=dict(roles=np.array(names),world_cm=np.array(points)@BASIS*100.)
    # R04 animation code uses an explicit node map, so the Genesis clip targets
    # never change when new phalanges live after the mesh nodes.
    rig.append_motion(d,a.add_array,native,ordered)
    keep=dict(retained_joints=old_count,artist_node_names=orig_names,animated_fingers=len(new_matrices)//3,
              modified_hand_vertices=changed,retained_clips=[c['name'] for c in d['animations'][:3]],
              measured_surfaces=['WeldedForm','Skin'])
    meta=dict(version=4,source=a.source_sha,actor=label or Path(source).stem,issues=g.issues,
              review=g.notes,genesis=keep,garments=wardrobe)
    d.setdefault('extras',{})['mortalWorksBody']=meta
    intake04.heal_normals(a)
    intake04.trim(a)
    path=out/'Body.glb'
    a.save(path)
    write_json(out/'landmarks.json',dict(height=g.height,origin=g.origin,roles=g.guides,hands=g.hand_notes,issues=g.issues,review=g.notes))
    report=dict(actor=meta['actor'],version=4,mode='body',glb=path.name,source=str(source),source_sha256=a.source_sha,
                joints=len(ordered),body_clips=[r['name'] for r in d['animations']],status='Review hands' if g.issues else 'Motion ready',
                issues=g.issues,review=g.notes,genesis=keep,garments=wardrobe)
    write_json(out/'body.json',report)
    write_json(out/'fit.json',report)
    print('Kept the original binding and fitted',len(new_matrices)//3,'fingers',flush=True)
    return report
