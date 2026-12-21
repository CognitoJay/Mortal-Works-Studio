"""Standalone GLB reader for one neutral mesh. Preserve the source material and corner layout."""
import json,struct
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from glb import GLB
from motion import BASIS

def load_glb(path):
    import mmap
    with Path(path).open('rb') as stream:
        b=mmap.mmap(stream.fileno(),length=0,access=mmap.ACCESS_READ)
        magic,version,total,n,tag=struct.unpack_from('<4sIIII',b)
        if magic!=b'glTF' or version!=2 or total!=len(b) or tag!=0x4e4f534a:raise ValueError('Invalid GLB header')
        doc=json.loads(b[20:20+n])
        size,kind=struct.unpack_from('<II',b,20+n)
        if kind!=0x004e4942 or size+28+n!=total:raise ValueError('Embedded geometry required')
        return doc,memoryview(b)[28+n:28+n+size]

def accessor(doc,blob,index):
    a=doc['accessors'][index]
    if 'sparse' in a:raise ValueError('Sparse geometry needs preparation')
    v=doc['bufferViews'][a['bufferView']]
    dt=np.dtype({5126:'<f4',5125:'<u4',5123:'<u2',5121:'u1'}[a['componentType']])
    dim={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}[a['type']]
    p=v.get('byteOffset',0)+a.get('byteOffset',0)
    return np.ndarray((a['count'],dim),dtype=dt,buffer=blob,offset=p,strides=(v.get('byteStride',dim*dt.itemsize),dt.itemsize)).copy()

def body(path):
    d,b=load_glb(path)
    if d.get('skins') or d.get('animations'): raise ValueError('This GLB intake expects a neutral unskinned mesh')
    if len(d['nodes'])!=1 or len(d['meshes'])!=1 or len(d['meshes'][0]['primitives'])!=1:raise ValueError('Needs Prep: separate static mesh ownership')
    node=d['nodes'][0]
    if node.get('matrix') or node.get('scale',[1,1,1])!=[1,1,1] or node.get('rotation',[0,0,0,1])!=[0,0,0,1] or node.get('translation',[0,0,0])!=[0,0,0]:
        raise ValueError('Needs Prep: apply static node transforms')
    prim=d['meshes'][0]['primitives'][0]
    if prim.get('mode',4)!=4:raise ValueError('Triangle primitives required')
    attr=prim['attributes']
    v=accessor(d,b,attr['POSITION']).astype('f8')@BASIS*100
    t=accessor(d,b,prim['indices']).reshape(-1,3)
    return v,t

def attach_glb(source,shell,target,fit):
    # Retain the entire original render mesh, attributes, materials and embedded images.
    # Import only the newly produced skeleton and animations from the shell.
    src,raw=load_glb(source)
    rig,skeleton_raw=load_glb(shell)
    src_attrs=src['meshes'][0]['primitives'][0]['attributes']
    if any('uri' in im and not im['uri'].startswith('data:') for im in src.get('images',[])):
        raise ValueError('External image paths require an explicit copy contract')
    b=GLB(); b.doc=src;b.blob=bytearray(raw)
    src_attrs['JOINTS_0']=b.array(fit['joints'],'VEC4')
    src_attrs['WEIGHTS_0']=b.array(fit['weights'],'VEC4')
    def get(index):
        a=rig['accessors'][index]
        return b.array(accessor(rig,skeleton_raw,index),a['type'],bool('min' in a))
    src['nodes'][0]['skin']=0;src['nodes'].extend(rig['nodes'][1:])
    scene=src['scenes'][src.get('scene',0)];scene['nodes'].append(1)
    src['skins']=rig['skins']
    src['skins'][0]['inverseBindMatrices']=get(src['skins'][0]['inverseBindMatrices'])
    src['animations']=rig['animations']
    cache={}
    for animation in src['animations']:
        for samp in animation['samplers']:
            for key in ('input','output'):
                i=samp[key]
                if i not in cache: cache[i]=get(i)
                samp[key]=cache[i]
    b.save(target)

