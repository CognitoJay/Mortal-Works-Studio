"""Offline native preview launcher, including a headless motion readback."""
from pathlib import Path
import os,sys,json,subprocess,struct,tempfile
import numpy as np
from face_sdk import ROOT,write_json,Asset

def metadata(model):
    with Path(model).open('rb') as f:
        magic,version,size,n,typ=struct.unpack('<4sIIII',f.read(20))
        if magic!=b'glTF' or version!=2 or typ!=0x4E4F534A or n>128*1024*1024:
            raise ValueError('Expected the fitted binary GLB')
        return json.loads(f.read(n))

def frame(doc):
    a=Asset.__new__(Asset);a.doc=doc
    corners=[]
    for ni,node in enumerate(doc['nodes']):
        if 'mesh' not in node:continue
        mat=a.world_matrix(ni)
        for p in doc['meshes'][node['mesh']]['primitives']:
            ref=doc['accessors'][p['attributes']['POSITION']]
            if not ('min' in ref and 'max' in ref):continue
            pts=np.stack(np.meshgrid(*zip(ref['min'],ref['max'])),axis=-1).reshape(-1,3)
            corners.append(pts@mat[:3,:3].T+mat[:3,3])
    if not corners:return None
    p=np.vstack(corners)
    lo,hi=p.min(0),p.max(0)
    h=hi[1]-lo[1]
    if h<=1e-7:return None
    mid=.5*(lo+hi)
    face=mid+np.array([0.,.425*h,.043*h])
    return dict(center=mid.tolist(),face=face.tolist(),height=h)
def make_config(model,folder,start='',values=None,captures=None,verify_pictures=False):
    model=Path(model).resolve();folder=Path(folder).resolve();folder.mkdir(parents=True,exist_ok=True)
    doc=metadata(model)
    meta=doc.get('extras',{}).get('mortalWorksFace',{})
    actor=meta.get('actor',doc.get('extras',{}).get('mortalWorksBody',{}).get('actor',model.stem))
    pose=values if values is not None else meta.get('savedPose',{}).get('requested',{})
    data=dict(file=str(model),actor=actor,controls=meta.get('controls',[]),values=pose,start=start)
    # Honor authored non-zero neutral morphs when a player zeroes blend shapes on import.
    static_shapes={}
    for node in doc.get('nodes',[]):
        if 'mesh' not in node:continue
        m=doc['meshes'][node['mesh']]
        names=m.get('extras',{}).get('targetNames',[])
        for key,value in zip(names,node.get('weights',m.get('weights',[]))):
            if value!=0 and key not in data['controls']:static_shapes.setdefault(key,[]).append(float(value))
    data['authoredRest']={key:values[0] for key,values in static_shapes.items() if len(set(values))==1}
    view=frame(doc)
    if view:data['frame']=view
    if captures:data['captures']=captures
    if verify_pictures and any(a.get('extras',{}).get('mortalWorksPictures') for a in doc.get('animations',[])):
        from picture_expect import reference_frames
        data['picture_checks']=reference_frames(model)
    config=folder/'preview.json';write_json(config,data)
    return config
