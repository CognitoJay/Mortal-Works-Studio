"""Write a skinned glTF 2 binary with a source control-point remap."""
import json
import struct
import numpy as np
from scipy.spatial.transform import Rotation
from motion import BASIS

class GLB:
    def __init__(self):
        self.blob=bytearray()
        self.doc=dict(asset={'version':'2.0','generator':'Mortal Works Body Fitter R02'},scene=0,
                      scenes=[{'nodes':[0,1]}],nodes=[],buffers=[],bufferViews=[],accessors=[],
                      meshes=[],skins=[],animations=[])
    def array(self,data,kind,bounds=False):
        a=np.ascontiguousarray(data)
        types={np.dtype('float32'):5126,np.dtype('uint16'):5123,np.dtype('uint32'):5125}
        self.blob.extend(b'\0'*(-len(self.blob)%4))
        views=self.doc['bufferViews']
        view=dict(buffer=0,byteOffset=len(self.blob),byteLength=a.nbytes)
        self.blob.extend(a.tobytes())
        k=dict(bufferView=len(views),componentType=types[a.dtype],count=len(a),type=kind)
        views.append(view)
        if bounds:
            m=a.reshape(len(a),-1)
            k.update(min=m.min(0).tolist(),max=m.max(0).tolist())
        arr=self.doc['accessors']; arr.append(k)
        return len(arr)-1
    def save(self,path):
        self.blob.extend(b'\0'*(-len(self.blob)%4))
        self.doc['buffers']=[{'byteLength':len(self.blob)}]
        raw=json.dumps(self.doc,separators=(',',':'),allow_nan=False).encode()
        raw+=b' '*(-len(raw)%4)
        with path.open('wb') as f:
            f.write(struct.pack('<4sIIII',b'glTF',2,28+len(raw)+len(self.blob),len(raw),0x4e4f534a))
            f.write(raw); f.write(struct.pack('<II',len(self.blob),0x004e4942)); f.write(self.blob)

def pack(path,geo,fit,material,animations):
    b=GLB(); doc=b.doc; put=b.array
    v=geo['vertices_cm']; t=geo['triangles']; c=geo['triangle_corners'].ravel()
    norms=geo['corner_normal'][c]@BASIS.T
    uv=geo['uv'][geo['uv_index'][c]].copy()
    uv[:,1]=1-uv[:,1]
    # Only split vertices when exported corner attributes differ.
    key=np.column_stack([t.ravel(),norms.astype('f4'),uv.astype('f4')])
    unique,inverse=np.unique(key,axis=0,return_inverse=True)
    ids=unique[:,0].astype('u4')
    xyz=(v[ids]@BASIS.T*.01).astype('f4')
    normals=unique[:,1:4]
    normals/=np.maximum(np.linalg.norm(normals,axis=1,keepdims=True),1e-20)
    attrs=dict(POSITION=put(xyz,'VEC3',True),NORMAL=put(normals.astype('f4'),'VEC3'),
               TEXCOORD_0=put(unique[:,4:].astype('f4'),'VEC2'),JOINTS_0=put(fit['joints'][ids],'VEC4'),
               WEIGHTS_0=put(fit['weights'][ids],'VEC4'))
    prim=dict(attributes=attrs,indices=put(inverse.astype('u4'),'SCALAR'),material=0)
    # Standard readers may ignore extras. They can recover original vertex ownership when needed.
    prim['extras']={'sourceControlPointAccessor':put(ids,'SCALAR')}
    doc['meshes']=[dict(name=material['name'],primitives=[prim])]
    color=material['material_properties']['DiffuseColor']+[material['material_properties']['Opacity'][0]]
    doc['materials']=[dict(name=material['material'],pbrMetallicRoughness=dict(baseColorFactor=color,metallicFactor=0,roughnessFactor=.75))]
    pts=fit['world_cm']@BASIS.T*.01
    parents=fit['parent']
    names=fit['roles'].tolist()
    local=pts.copy()
    local[1:]-=pts[parents[1:]]
    doc['nodes']=[{'name':'Body','mesh':0,'skin':0}]+[dict(name=n,translation=p.tolist()) for n,p in zip(names,local)]
    for i,p in enumerate(parents):
        if p>=0: doc['nodes'][p+1].setdefault('children',[]).append(i+1)
    matrices=np.tile(np.eye(4),(len(pts),1,1)); matrices[:,:3,3]=-pts
    doc['skins']=[dict(name='Mortal Works body',skeleton=1,joints=list(range(1,len(pts)+1)),
                       inverseBindMatrices=put(matrices.transpose(0,2,1).astype('f4'),'MAT4'))]
    for name,(times,local_rot,root_delta) in animations.items():
        times=np.array(times,'f4')
        assert np.all(np.diff(times)>0),name
        inp=put(times,'SCALAR',True)
        a=dict(name=name,channels=[],samplers=[])
        def channel(index,prop,data,kind):
            a['channels'].append(dict(sampler=len(a['samplers']),target=dict(node=index+1,path=prop)))
            a['samplers'].append(dict(input=inp,output=put(data.astype('f4'),kind),interpolation='LINEAR'))
        for i,rot in enumerate(np.swapaxes(local_rot,0,1)):
            if np.max(np.abs(rot-np.eye(3)))<1e-8:continue
            q=Rotation.from_matrix(BASIS@rot@BASIS.T).as_quat()
            for k in range(1,len(q)):
                if q[k-1]@q[k]<0: q[k]*=-1
            channel(i,'rotation',q,'VEC4')
        if np.max(np.abs(root_delta))>1e-6:
            channel(0,'translation',pts[0]+root_delta@BASIS.T*.01,'VEC3')
        if a['channels']: doc['animations'].append(a)
    b.save(path)

