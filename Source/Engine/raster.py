"""Local CPU surface inspection. Exact projected triangles, no external rendering service."""
from pathlib import Path
import sys,io,math
import numpy as np
from PIL import Image,ImageDraw
from scipy.spatial.transform import Rotation
try:
 from numba import njit
except ImportError:
 njit=lambda **kw:lambda f:f
sys.path.insert(0,str(Path(__file__).parent/'face'))
from face_sdk import Asset
from motion import BASIS

@njit(cache=True)
def raster(p,tri,z,im,uv,tex,light):
 h,w=z.shape
 th,tw=tex.shape[:2]
 for ii in range(tri.shape[0]):
  a,b,c=tri[ii,0],tri[ii,1],tri[ii,2]
  x0,y0,d0=p[a];x1,y1,d1=p[b];x2,y2,d2=p[c]
  xmin=max(0,math.ceil(min(x0,x1,x2)));xmax=min(w-1,math.floor(max(x0,x1,x2)))
  if xmin>xmax:continue
  ymin=max(0,math.ceil(min(y0,y1,y2)));ymax=min(h-1,math.floor(max(y0,y1,y2)))
  if ymin>ymax:continue
  det=(x1-x0)*(y2-y0)-(x2-x0)*(y1-y0)
  if abs(det)<1e-8:continue
  for yy in range(ymin,ymax+1):
   for xx in range(xmin,xmax+1):
    B=((xx-x0)*(y2-y0)-(yy-y0)*(x2-x0))/det
    if B<-.00001 or B>1.00001:continue
    C=((x1-x0)*(yy-y0)-(y1-y0)*(xx-x0))/det
    A=1-B-C
    if C<-.00001 or A<-.00001:continue
    depth=A*d0+B*d1+C*d2
    if depth<=z[yy,xx]:continue
    z[yy,xx]=depth
    if tw==1 and th==1:u=v=0
    else:
     u=int(math.floor(tw*(A*uv[a,0]+B*uv[b,0]+C*uv[c,0])))%tw
     v=int(math.floor(th*(A*uv[a,1]+B*uv[b,1]+C*uv[c,1])))%th
    s=(A*light[a]+B*light[b]+C*light[c])
    for ch in range(3):im[yy,xx,ch]=min(255.,max(0.,s*tex[v,u,ch]))

def extract(asset,texture=True,chosen=None):
 cache={}
 parts=[]
 for ni,node in enumerate(asset.doc.get('nodes',[])):
  if 'mesh' not in node:continue
  mi=node['mesh'];mesh=asset.doc['meshes'][mi]
  m=asset.world_matrix(ni)
  for pi,prim in enumerate(mesh['primitives']):
   if chosen and (mi,pi) not in chosen:continue
   attr=prim['attributes']
   xyz=asset.array(attr['POSITION'])
   p=(xyz@m[:3,:3].T+m[:3,3])@BASIS
   tri=(asset.array(prim['indices']).ravel() if 'indices' in prim else np.arange(len(p))).reshape(-1,3).astype('i4')
   normal=asset.array(attr['NORMAL'])@np.linalg.inv(m[:3,:3])@BASIS if 'NORMAL' in attr else None
   if normal is not None:normal/=np.maximum(np.linalg.norm(normal,axis=1,keepdims=True),1.e-10)
   mat=asset.doc['materials'][prim['material']].get('pbrMetallicRoughness',{}) if 'material' in prim else {}
   uv=asset.array(attr['TEXCOORD_0']).astype('f4') if 'TEXCOORD_0' in attr else np.zeros((1,2),'f4')
   tex=np.full((1,1,3),198,dtype='u1')
   if texture:
    if 'baseColorTexture' in mat and len(uv)>1:
     k=asset.doc['textures'][mat['baseColorTexture']['index']]['source']
     if k not in cache:
      view=asset.doc['bufferViews'][asset.doc['images'][k]['bufferView']]
      off=view.get('byteOffset',0)
      from texture04 import decode
      # A cold Numba compile may retain the decoder frame. Never leave a
      # memoryview on the mutable GLB buffer that receives new morph accessors.
      payload=memoryview(asset.blob)[off:off+view['byteLength']]
      if isinstance(asset.blob,bytearray):
       owned=payload.tobytes()
       payload.release()
       payload=owned
      cache[k]=decode(payload)
     tex=cache[k]
    elif 'baseColorFactor' in mat:
     tex=np.uint8(255*np.power(np.array(mat['baseColorFactor'][:3]),.45)).reshape(1,1,3)
   parts.append(dict(p=p,t=tri,n=normal,uv=uv,tex=tex,mi=mi,pi=pi,ni=ni,name=node.get('name','')))
 return parts

def bounds(parts):
 return np.array([np.min([s['p'].min(0) for s in parts],0),np.max([s['p'].max(0) for s in parts],0)])
def camera(center,span,size,angle=0,pitch=0):
 w,h=size;scale=h/span
 rot=Rotation.from_euler('zx',[-angle,pitch],degrees=True).as_matrix().T
 basis=rot@np.array([[1,0,0],[0,0,-1],[0,-1,0]])
 return lambda xyz:(xyz-center)@basis*scale+[w*.5,h*.5,0],basis
def render(parts,center,span,size,angle=0,pitch=0,clay=False,background=(23,32,44),depth=False):
 w,h=size;to,basis=camera(center,span,size,angle,pitch)
 z=np.full((h,w),-1e8,'f4');im=np.empty((h,w,3),dtype='u1');im[:]=background
 for part in parts:
  pt=to(part['p']).astype('f4')
  if pt[:,0].min()>w or pt[:,0].max()<0 or pt[:,1].min()>h or pt[:,1].max()<0:continue
  n=part.get('n')
  if n is None:
   light=np.ones(len(pt),'f4')
  else:
   key=n@(basis@np.array([-.43,-.55,.71]))
   light=(.57+.56*np.maximum(key,0.)+.13*np.minimum(key,0.)).astype('f4')
  tex=part['tex'] if not clay else np.array([[[185,195,203]]],dtype='u1')
  raster(pt,part['t'],z,im,part['uv'],tex,light)
 if depth:return im,z
 return Image.fromarray(im)

