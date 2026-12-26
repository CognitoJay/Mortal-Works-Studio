"""Scene geometry and orthographic surveys in glTF world coordinates (+Y up, +Z toward camera)."""
from dataclasses import dataclass
from pathlib import Path
import io
import numpy as np
from scipy.ndimage import map_coordinates
from scipy.spatial.transform import Rotation
from PIL import Image
from face_sdk import Asset

def length(x):
    return np.linalg.norm(x,axis=-1)

def unit(x):
    return x/np.maximum(length(x)[...,None],1e-15)

def smooth(x):
    t=np.clip(x,0,1)
    return t*t*(3.-2.*t)

def ramp(x,lo,hi):
    return smooth((x-lo)/(hi-lo))

def gauss(t,s):
    return np.exp(-.5*(t/s)**2)

def edges(t):
    return np.unique(np.sort(t[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)

def triangles(a,p):
    n=a.doc['accessors'][p['attributes']['POSITION']]['count']
    if p.get('mode',4)!=4:
        raise ValueError("Face surfaces must be triangles.")
    tri=a.array(p['indices']).ravel() if 'indices' in p else np.arange(n)
    if len(tri)%3 or not len(tri) or tri.max()>=n or tri.min()<0:
        raise ValueError("A surface contains invalid triangle indices.")
    return tri.reshape(-1,3).astype('i4')

def welded(x,tol=1.e-6):
    keys=np.rint(x/tol).astype(np.int64)
    _,first,weld=np.unique(keys,axis=0,return_index=True,return_inverse=True)
    return first,weld.reshape(-1)

def area_vectors(xyz,t):
    a,b,c=xyz[t].transpose(1,0,2)
    return np.cross(b-a,c-a)

def normals(xyz,t,merge=False):
    # Area-weighting filters triangulation noise without erasing authored normals on export.
    f=area_vectors(xyz,t)
    if merge:
        _,ids=welded(xyz,max(np.ptp(xyz,axis=0).max()*1.e-7,1.e-12))
        t=ids[t]
    n=np.stack([sum(np.bincount(j,weights=d,minlength=len(xyz)) for j in t.T) for d in f.T],axis=1)
    return unit(n[ids] if merge else n)

def column(a,ref):
    d=a.doc['accessors'][ref]; x=a.array(ref)
    if d.get('normalized') and x.dtype.kind in 'iu':
        return np.maximum(-1.,x.astype('f4')/np.iinfo(x.dtype).max)
    return x

def weighted_position(a,node,mesh,prim):
    pos=column(a,prim['attributes']['POSITION']).astype(float)
    weights=node.get('weights',mesh.get('weights',[]))
    for w,t in zip(weights,prim.get('targets',[])):
        if w and 'POSITION' in t:pos+=float(w)*column(a,t['POSITION'])
    if not np.isfinite(pos).all():
        raise ValueError('The rest mesh contains invalid coordinates.')
    return pos

def scene_nodes(doc):
    if not doc.get('scenes'):return list(range(len(doc['nodes'])))
    todo=list(doc['scenes'][doc.get('scene',0)].get('nodes',[]))
    seen=set()
    while todo:
        i=todo.pop()
        if i in seen:raise ValueError("A scene node has more than one parent or forms a loop.")
        seen.add(i)
        todo.extend(doc['nodes'][i].get('children',[]))
    return sorted(seen)

def mesh_matrix(a,i,node):
    world=a.world_matrix(i)
    if 'skin' not in node:return world
    skin=a.doc['skins'][node['skin']]
    if 'inverseBindMatrices' not in skin:return world
    bind=a.array(skin['inverseBindMatrices']).reshape(-1,4,4).transpose(0,2,1)
    rest=np.array([a.world_matrix(j) for j in skin['joints']])@bind
    # Infer the actual bind space of exported armatures. Some FBXs bake a scale
    # into the mesh transform which the glTF skin effectively cancels.
    mid=np.median(rest,axis=0)
    deviation=np.abs(rest-mid).max()
    if deviation<2.e-4*max(1.,np.abs(mid).max()):return mid
    # A posed skeleton can have per-vertex transforms. Work on the bind surface,
    # using its mesh node as the coordinate frame instead of baking the pose.
    return world

def base_map(a,prim,cache):
    mat=a.doc.get('materials',[])[prim['material']] if 'material' in prim else {}
    pbr=mat.get('pbrMetallicRoughness',{})
    rgba=np.array(pbr.get('baseColorFactor',[1.,1.,1.,1.]))
    factor=np.clip(rgba[:3],0,1)**(1/2.2)
    ref=pbr.get('baseColorTexture',{})
    transform=ref.get('extensions',{}).get('KHR_texture_transform',{})
    uvref=prim['attributes'].get('TEXCOORD_'+str(transform.get('texCoord',ref.get('texCoord',0))))
    plain=np.uint8(factor*255).reshape(1,1,3)
    if 'index' not in ref or uvref is None:return np.zeros((1,2),'f4'),plain
    tx=a.doc['textures'][ref['index']]
    source=tx.get('source',tx.get('extensions',{}).get('EXT_texture_webp',{}).get('source'))
    if source is None:return np.zeros((1,2),'f4'),plain
    if source not in cache:
        image=a.doc['images'][source]
        if 'bufferView' not in image:
            raise ValueError('This GLB uses external image links. Embed its textures first.')
        v=a.doc['bufferViews'][image['bufferView']];start=v.get('byteOffset',0)
        raw=bytes(a.blob[start:start+v['byteLength']])
        try:
            from texture04 import decode
            cache[source]=decode(raw)
        except (OSError,ValueError,Image.DecompressionBombError):
            cache[source]=None
    if cache[source] is None:return np.zeros((1,2),'f4'),plain
    uv=column(a,uvref).astype('f4')
    if transform:
        angle=transform.get('rotation',0.)
        c,s=np.cos(angle),np.sin(angle)
        uv=(uv*transform.get('scale',[1,1]))@np.array([[c,s],[-s,c]])+transform.get('offset',[0,0])
    if np.all(factor>.9999):texture=cache[source]
    else:
        key=(source,*factor)
        if key not in cache:
            table=np.clip(np.rint(np.arange(256)[:,None]*factor),0.,255.).astype('u1')
            cache[key]=table[cache[source][:,:,:3],np.arange(3)]
        texture=cache[key]
    return np.ascontiguousarray(uv,dtype='f4'),texture

@dataclass
class Part:
    ni:int
    mi:int
    pi:int
    label:str
    xyz:np.ndarray
    tri:np.ndarray
    matrix:np.ndarray
    n:np.ndarray
    uv:np.ndarray
    tex:np.ndarray
    colors:np.ndarray|None=None
    @property
    def key(self):
        return self.mi,self.pi
    def local_axes(self,frame):
        return frame.axes.T@np.linalg.inv(self.matrix[:3,:3].T)*frame.scale

def extract(a,texture=True):
    doc=a.doc
    cache={};parts=[]
    for i in scene_nodes(doc):
        node=doc['nodes'][i]
        if 'mesh' not in node:continue
        mi=node['mesh'];m=doc['meshes'][mi]
        tr=mesh_matrix(a,i,node)
        for j,p in enumerate(m['primitives']):
            if p.get('mode',4)!=4:continue
            if 'KHR_draco_mesh_compression' in p.get('extensions',{}):
                raise ValueError("This file uses Draco compression. Export uncompressed geometry for fitting.")
            if 'POSITION' not in p['attributes']:continue
            pos=weighted_position(a,node,m,p)
            xyz=pos@tr[:3,:3].T+tr[:3,3]
            tri=triangles(a,p)
            if 'NORMAL' in p['attributes']:
                n=unit(column(a,p['attributes']['NORMAL'])@np.linalg.inv(tr[:3,:3]))
            else:n=normals(xyz,tri)
            uv,tex=base_map(a,p,cache) if texture else (np.zeros((1,2),'f4'),np.array([[[180]*3]],'u1'))
            label=' '.join(q.get('name','') for q in (node,m,doc['materials'][p['material']] if 'material' in p else {})).lower()
            tint=None
            if 'COLOR_0' in p['attributes']:
                tint=np.clip(column(a,p['attributes']['COLOR_0'])[:,:3],0.,1.)**(1/2.2)
            parts.append(Part(i,mi,j,label,xyz,tri,tr,n.astype('f4'),uv,tex,tint))
    if not parts:raise ValueError('No visible polygon surfaces in the active scene.')
    return parts

@dataclass
class Frame:
    origin:np.ndarray
    axes:np.ndarray
    scale:float
    def local(self,xyz):
        return ((xyz-self.origin)@self.axes)/self.scale
    def world(self,v):
        return (np.asarray(v)*self.scale)@self.axes.T+self.origin
    def record(self):
        return dict(origin=self.origin,axes=self.axes,scale=float(self.scale))
    @classmethod
    def load(cls,d):
        f=cls(np.array(d['origin'],float),np.array(d['axes'],float),float(d['scale']))
        if (f.origin.shape!=(3,) or f.axes.shape!=(3,3) or not np.isfinite(f.origin).all()
            or not np.allclose(f.axes.T@f.axes,np.eye(3),atol=1e-5) or not 1e-12<f.scale<1.e10
            or np.linalg.det(f.axes)<.99):raise ValueError('Invalid guide coordinate frame.')
        return f

@dataclass
class Survey:
    frame:Frame
    rgb:np.ndarray
    depth:np.ndarray
    pitch:float
    owners:np.ndarray|None=None
    def pixels(self,x,y):
        h,w=self.depth.shape
        return np.asarray(x)/self.pitch+w*.5,h*.5-np.asarray(y)/self.pitch
    def local(self,u,v):
        h,w=self.depth.shape
        return (np.asarray(u)-w*.5)*self.pitch,(h*.5-np.asarray(v))*self.pitch
    def sample(self,x,y,data=None):
        u,v=self.pixels(x,y); shape=np.broadcast(u,v).shape
        return map_coordinates(self.depth if data is None else data,[np.broadcast_to(v,shape).ravel(),np.broadcast_to(u,shape).ravel()],order=1,mode='nearest').reshape(shape)
    def points(self,uv):
        x,y=self.local(*uv.T)
        return np.column_stack((x,y,self.sample(x,y)))

def bounds(parts,axes=np.eye(3)):
    span=[]
    for p in parts:
        q=p.xyz@axes
        span.append([q.min(0),q.max(0)])
    return np.min(np.array(span)[:,0],0),np.max(np.array(span)[:,1],0)
