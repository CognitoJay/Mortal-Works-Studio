"""Mortal Works CPU surface inspection, adapted from Studio R10."""
import math
import numpy as np
from numba import njit
from surface import Survey

@njit(cache=True)
def raster(p,tri,z,im,uv,tex,light,owner,key):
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
    owner[yy,xx]=key
    if tw==1 and th==1:u=v=0
    else:
     u=int(math.floor(tw*(A*uv[a,0]+B*uv[b,0]+C*uv[c,0])))%tw
     v=int(math.floor(th*(A*uv[a,1]+B*uv[b,1]+C*uv[c,1])))%th
    for ch in range(3):
     s=A*light[a,ch]+B*light[b,ch]+C*light[c,ch]
     im[yy,xx,ch]=min(255.,max(0.,s*tex[v,u,ch]))


def render(parts,frame,span=176.,size=(704,704),style='lit',background=(27,34,44),only=None):
    w,h=size
    pitch=span/h
    z=np.full((h,w),-1.e7,'f4')
    image=np.full((h,w,3),background,'u1')
    owner=np.full((h,w),-1,'i4')
    lightdir=frame.axes@np.array([-.44,.52,.72])
    sky=frame.axes@np.array([.8,-.4,.34])
    for index,part in enumerate(parts):
        if only is not None and part.key not in only:continue
        xyz=frame.local(part.xyz)
        xyz[:,:2]=xyz[:,:2]*[1./pitch,-1./pitch]+[w*.5,h*.5]
        if xyz[:,0].min()>=w or xyz[:,0].max()<0 or xyz[:,1].min()>=h or xyz[:,1].max()<0:continue
        tex=part.tex
        if style=='albedo':
            light=np.ones(len(xyz),dtype='f4')
        else:
            key=part.n@lightdir
            if style=='clay' or (tex.shape[0]==1 and np.max(tex)>238 and part.colors is None) or ('mw • lid ' in part.label and np.median(tex)>239):
                if style!='clay' and tex.shape[0]>1:tex=np.rint(tex*np.array([.77,.71,.64])).astype('u1')
                else:tex=np.array([[[196,181,162]]],dtype='u1')
                light=(.49+.61*np.maximum(key,0)+.23*np.minimum(0,key)+.14*np.maximum(part.n@sky,0)).astype('f4')
            else:
                light=(.62+.46*np.maximum(key,0)+.16*np.minimum(0,key)+.09*np.maximum(part.n@sky,0)).astype('f4')
        rgb=np.broadcast_to(light[:,None],(len(xyz),3))
        if part.colors is not None and style!='clay':rgb=rgb*part.colors
        raster(np.ascontiguousarray(xyz,'f4'),part.tri,z,image,part.uv,np.ascontiguousarray(tex),np.ascontiguousarray(rgb,'f4'),owner,index)
    return Survey(frame,image,z,pitch,owner)
