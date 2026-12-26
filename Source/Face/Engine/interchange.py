"""Repair incomplete renderer metadata on an output copy. Never touch source files."""
import numpy as np
from surface import unit, length, column, triangles, normals

def signals(node,depth=0):
    if not isinstance(node,dict) or depth>6:return
    for k,v in node.items():
        if not isinstance(v,dict):continue
        if k.endswith('Texture') and 'index' in v:
            yield v
        elif k not in ('extras','pbrSpecularGlossiness'):
            yield from signals(v,depth+1)

def fallback_uv(x):
    """Project a missing coordinate set without duplicating any vertex rows.

    This is only used for a referenced slot that has no texture coordinates,
    e.g. a Blender material using generated coordinates on an unwrapped mesh.
    """
    size=np.ptp(x,axis=0)
    ids=np.argsort(-size,kind='stable')[:2]
    u=x[:,ids].astype(float)
    return ((u-u.min(0))/max(float(size[ids[0]]),1.e-9)).astype('f4')

def tangents(x,n,uv,t):
    # Accumulate UV derivatives, weighted by geometric area. Project onto
    # the stored normal and preserve handedness at mirrored chart boundaries.
    a,b,c=x[t].transpose(1,0,2);u,w=b-a,c-a
    p,q,r=uv[t].transpose(1,0,2)
    s=q-p;d=r-p
    det=s[:,0]*d[:,1]-s[:,1]*d[:,0]
    weight=length(np.cross(u,w))
    coef=np.divide(weight,det,out=np.zeros_like(weight),where=abs(det)>1e-15)
    tangent=(u*d[:,1,None]-w*s[:,1,None])*coef[:,None]
    bitan=(w*s[:,0,None]-u*d[:,0,None])*coef[:,None]
    def total(data):
        return np.stack([sum(np.bincount(k,weights=j,minlength=len(x)) for k in t.T) for j in data.T],axis=1)
    a=total(tangent)
    a-=(a*n).sum(1,keepdims=True)*n
    fill=length(a)<1e-14
    if fill.any():
        dirs=np.eye(3)[abs(n[fill]).argmin(1)]
        a[fill]=np.cross(n[fill],dirs)
    a=unit(a)
    a[length(a)<.95]=[1.,0.,0.]
    sign=np.where((np.cross(n,a)*total(bitan)).sum(1)<0,-1.,1.)
    return np.column_stack((a,sign)).astype('f4')

def complete(a):
    totals=dict(unused_joint_slots=0,material_references=0,generated_uv_sets=0,tangent_rows=0)
    materials=a.doc.get('materials',[])
    for mat in materials:
        for tex in signals(mat):
            if tex.get('texCoord',0)<0:
                tex.pop('texCoord')
                totals['material_references']+=1
    for mesh in a.doc['meshes']:
        for p in mesh['primitives']:
            attrs=p.get('attributes',{})
            if 'POSITION' not in attrs:continue
            for name in tuple(attrs):
                if not name.startswith('JOINTS_'):continue
                weight='WEIGHTS_'+name.split('_')[-1]
                if weight not in attrs:continue
                jj=a.array(attrs[name])
                ww=a.array(attrs[weight])
                bad=(ww==0)&(jj!=0)
                if bad.any():
                    jj[bad]=0
                    attrs[name]=a.add_array(jj,'VEC4')
                    totals['unused_joint_slots']+=int(bad.sum())
            if 'material' not in p:continue
            mat=materials[p['material']]
            needed={tex.get('extensions',{}).get('KHR_texture_transform',{}).get('texCoord',tex.get('texCoord',0))
                    for tex in signals(mat)}
            for slot in sorted(needed):
                key='TEXCOORD_'+str(slot)
                if key in attrs:continue
                if slot>8:raise ValueError('A material requests an unavailable UV channel.')
                if 'TEXCOORD_0' in attrs:attrs[key]=attrs['TEXCOORD_0']
                else:attrs[key]=a.add_array(fallback_uv(column(a,attrs['POSITION'])),'VEC2')
                totals['generated_uv_sets']+=1
            ref=mat.get('normalTexture')
            if not ref or 'TANGENT' in attrs or p.get('mode',4)!=4:continue
            tex_coord=ref.get('extensions',{}).get('KHR_texture_transform',{}).get('texCoord',ref.get('texCoord',0))
            uv=column(a,attrs['TEXCOORD_'+str(tex_coord)]).astype(float)
            x=column(a,attrs['POSITION']).astype(float)
            t=triangles(a,p)
            if 'NORMAL' not in attrs:
                n=normals(x,t)
                n[length(n)<.5]=[0.,0.,1.]
                attrs['NORMAL']=a.add_array(n.astype('f4'),'VEC3')
            n=unit(column(a,attrs['NORMAL']).astype(float))
            attrs['TANGENT']=a.add_array(tangents(x,n,uv,t),'VEC4')
            totals['tangent_rows']+=int(len(x))
    return totals
