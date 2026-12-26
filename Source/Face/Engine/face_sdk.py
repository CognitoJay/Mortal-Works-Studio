"""Local glTF 2 binary access for face fitting and append-only morph exports."""
from pathlib import Path
import hashlib
import json
import struct
import numpy as np
from scipy.spatial.transform import Rotation

ROOT=Path(__file__).resolve().parent
MW=ROOT.parent
PRESETS={}
DIM={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT2':4,'MAT3':9,'MAT4':16}
DT={5120:'i1',5121:'u1',5122:'<i2',5123:'<u2',5125:'<u4',5126:'<f4'}

def sha(path):
    with Path(path).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def write_json(path,obj):
    def convert(v):
        if isinstance(v,np.ndarray):return v.tolist()
        if isinstance(v,np.generic):return v.item()
        if isinstance(v,Path):return str(v)
        raise TypeError(type(v).__name__)
    Path(path).write_text(json.dumps(obj,indent=2,allow_nan=False,default=convert),encoding='utf-8')

class Asset:
    def __init__(self,path,readonly=False):
        self.path=Path(path)
        with self.path.open('rb') as f:
            magic,ver,total,n,tag=struct.unpack('<4sIIII',f.read(20))
            if (magic,ver,tag)!=(b'glTF',2,0x4e4f534a) or total!=self.path.stat().st_size:
                raise ValueError('Expected a complete glTF 2 binary')
            self.doc=json.loads(f.read(n))
            size,tag=struct.unpack('<II',f.read(8))
            if tag!=0x004e4942:raise ValueError('Embedded binary data required')
            if size+f.tell()!=total:raise ValueError('Invalid binary length')
            if readonly:
                import mmap
                offset=f.tell()
                self.blob=memoryview(mmap.mmap(f.fileno(),length=0,access=mmap.ACCESS_READ))[offset:offset+size]
            else:
                self.blob=bytearray(size)
                if f.readinto(self.blob)!=size:raise ValueError('Incomplete GLB payload')
        if len(self.doc['buffers'])!=1 or 'uri' in self.doc['buffers'][0]:raise ValueError('Embedded buffers required')
        if any('uri' in image and not image['uri'].startswith('data:image/') for image in self.doc.get('images',[])):
            raise ValueError('Embed image textures in the GLB, or import a local .gltf with Blender.')
        expected=self.doc['buffers'][0]['byteLength']
        if not 0<=size-expected<=3:raise ValueError('The declared data length does not match the GLB payload.')
        for view in self.doc.get('bufferViews',[]):
            start=view.get('byteOffset',0)
            length=view['byteLength']
            if start<0 or length<=0 or start+length>expected or view.get('buffer',0)!=0:
                raise ValueError('A buffer view is outside the embedded GLB payload.')
        self.source_sha=sha(self.path)
    def primitive(self,mi,pi):
        return self.doc['meshes'][mi]['primitives'][pi]
    def _view(self,vi,offset,count,dim,dtype):
        if not 0<=vi<len(self.doc['bufferViews']) or offset<0:raise ValueError('Invalid buffer view index or offset.')
        view=self.doc['bufferViews'][vi]
        dt=np.dtype(dtype); row=dt.itemsize*dim
        stride=view.get('byteStride',row)
        if stride<row or (count and offset+(count-1)*stride+row>view['byteLength']):
            raise ValueError('Accessor exceeds its buffer view')
        return np.ndarray((count,dim),dt,self.blob,view.get('byteOffset',0)+offset,strides=(stride,dt.itemsize)).copy()
    def array(self,index):
        if not 0<=int(index)<len(self.doc['accessors']):raise ValueError('Invalid glTF accessor reference.')
        a=self.doc['accessors'][int(index)]
        d=DT[a['componentType']];dim=DIM[a['type']];count=a['count']
        if not 0<count or count*dim*np.dtype(d).itemsize>2**30:
            raise ValueError('Invalid or oversized GLB attribute array.')
        if 'bufferView' in a:
            out=self._view(a['bufferView'],a.get('byteOffset',0),count,dim,d)
        else:out=np.zeros((count,dim),dtype=d)
        if 'sparse' in a:
            s=a['sparse'];ix=s['indices'];vals=s['values'];n=s['count']
            if not 0<n<=count or ix['componentType'] not in (5121,5123,5125):raise ValueError('Invalid sparse attribute indices.')
            ids=self._view(ix['bufferView'],ix.get('byteOffset',0),n,1,DT[ix['componentType']]).ravel()
            if ids[-1]>=count or (ids[1:]<=ids[:-1]).any():raise ValueError('Sparse indices must be sorted, unique and in range.')
            out[ids]=self._view(vals['bufferView'],vals.get('byteOffset',0),n,dim,d)
        return out
    def world_matrix(self,ni):
        parents={c:i for i,n in enumerate(self.doc['nodes']) for c in n.get('children',[])}
        result=np.eye(4);seen=set()
        while ni is not None:
            if ni in seen:raise ValueError('Cyclic node hierarchy')
            seen.add(ni)
            n=self.doc['nodes'][ni]
            if 'matrix' in n:mat=np.array(n['matrix']).reshape(4,4).T
            else:
                mat=np.eye(4);mat[:3,3]=n.get('translation',[0,0,0])
                mat[:3,:3]=Rotation.from_quat(n.get('rotation',[0,0,0,1])).as_matrix()*n.get('scale',[1,1,1])
            result=mat@result;ni=parents.get(ni)
        return result
    def add_array(self,data,gltf_type,bounds=False):
        data=np.asarray(data)
        value={np.dtype(v):k for k,v in DT.items()}.get(data.dtype)
        if value is None:
            data=data.astype('<f4') if data.dtype.kind=='f' else data.astype('<u4')
            value=5126 if data.dtype.kind=='f' else 5125
        arr=np.ascontiguousarray(data.reshape(-1,DIM[gltf_type]))
        if not len(arr) or not np.isfinite(arr).all():raise ValueError('Empty or non-finite glTF data')
        self.blob.extend(b'\0'*(-len(self.blob)%4))
        views=self.doc.setdefault('bufferViews',[]);vid=len(views)
        views.append(dict(buffer=0,byteOffset=len(self.blob),byteLength=arr.nbytes))
        self.blob.extend(arr.tobytes())
        obj=dict(bufferView=vid,componentType=value,count=len(arr),type=gltf_type)
        if bounds:obj.update(min=arr.min(0).tolist(),max=arr.max(0).tolist())
        axs=self.doc.setdefault('accessors',[]);axs.append(obj)
        return len(axs)-1
    def save(self,path):
        self.blob.extend(b'\0'*(-len(self.blob)%4))
        self.doc['buffers'][0]['byteLength']=len(self.blob)
        packed=json.dumps(self.doc,separators=(',',':'),allow_nan=False).encode('utf-8')
        packed+=b' '*(-len(packed)%4)
        with Path(path).open('wb') as f:
            f.write(struct.pack('<4sIIII',b'glTF',2,28+len(packed)+len(self.blob),len(packed),0x4e4f534a));f.write(packed)
            f.write(struct.pack('<II',len(self.blob),0x004e4942));f.write(self.blob)
