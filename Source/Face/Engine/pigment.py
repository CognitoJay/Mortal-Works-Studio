"""Portable helper shading for DCC applications with inconsistent color-layer support."""
import io
import numpy as np
from PIL import Image

def palette(a,table,uv,roughness,name):
    table=np.clip(np.asarray(table),0.,1.)
    tint=np.maximum(.0005,table.max(axis=(0,1)))
    linear=table/tint
    srgb=np.where(linear<.0031308,12.92*linear,1.055*linear**(1/2.4)-.055)
    data=io.BytesIO()
    Image.fromarray(np.rint(srgb*255.).astype('u1')).save(data,format='PNG')
    buf=data.getvalue()
    a.blob.extend(b'\0'*(-len(a.blob)%4))
    views=a.doc.setdefault('bufferViews',[])
    views.append(dict(buffer=0,byteOffset=len(a.blob),byteLength=len(buf)))
    a.blob.extend(buf)
    images=a.doc.setdefault('images',[])
    images.append(dict(bufferView=len(views)-1,mimeType='image/png',name='MW '+name))
    samplers=a.doc.setdefault('samplers',[])
    spec=dict(magFilter=9729,minFilter=9729,wrapS=33071,wrapT=33071)
    if spec not in samplers:samplers.append(spec)
    textures=a.doc.setdefault('textures',[])
    textures.append(dict(source=len(images)-1,sampler=samplers.index(spec)))
    return a.add_array(uv.astype('f4'),'VEC2'),dict(baseColorTexture=dict(index=len(textures)-1),
        baseColorFactor=tint.tolist()+[1.],metallicFactor=0.,roughnessFactor=roughness)

def lining_palette(a,layers,colors):
    table=np.asarray([row[-1] for row in layers])
    ix=np.argmin(abs(np.asarray(colors)[:,None,:]-table[None,:,:]).sum(2),axis=1)
    width=max(8,1<<(len(table)-1).bit_length())
    uv=np.column_stack(((ix+.5)/width,np.full(len(ix),.5)))
    pixels=np.pad(table,((0,width-len(table)),(0,0)),mode='edge')
    return palette(a,np.repeat(pixels[None,:,:],4,axis=0),uv,1.,'Cavity')

def helper_palette(a,rgb,roughness,name):
    # A linear two-dimensional color plane preserves interpolation on deforming
    # surfaces. Warm enamel and a rose tongue need independent tint and value.
    c=np.clip(np.asarray(rgb,'f8')[:,:3],0.,1.)
    center=c.mean(0)
    _,s,axes=np.linalg.svd(c-center,full_matrices=False)
    basis=axes[:2]
    point=(c-center)@basis.T
    xy=np.maximum(np.ptp(point,0),.00001)
    offset=point.min(0)
    w,h=64,32 if s[1]>.0001 else 4
    uv=((point-offset)/xy*[w-1,h-1]+.5)/[w,h]
    sample=np.mgrid[0:1:complex(h),0:1:complex(w)].transpose(1,2,0)[:,:,::-1]
    table=center+(sample*xy+offset)@basis
    return palette(a,table,uv,roughness,name)
