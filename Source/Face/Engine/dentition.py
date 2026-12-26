"""Recover small existing dental islands even when merged into the skin material."""
from copy import deepcopy
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from surface import welded,length

def enamel(a,extra,v,rows,groups,f):
    """Subtle occlusion on recovered crowns. Respect the artist's tooth shapes.

    The surface may be one solid atlas without a tooth texture. Shade the roots
    and the edges between neighbouring crowns more than the visible enamel.
    Bake a portable colour ramp for viewers without intra-oral shadows.
    """
    from pigment import helper_palette
    mx,my,half=f['mouth']
    rgb=np.zeros((len(rows),3))
    for center,ids in groups:
        q=v[ids]
        radii=np.maximum(np.ptp(q,axis=0)*.5,.02)
        nx,ny,nz=((q-center)/radii).T
        distance=abs(center[0]-mx)/half
        y=((ny+1.)*.5).clip(0.,1.)
        z=((nz+1.)*.5).clip(0.,1.)
        cavity=.29+.71*np.clip(1.-distance**1.43,0.,1.)
        # Downweight the bright rim on the shaded underside. The enamel
        # still receives view-dependent diffuse and specular light.
        tone=(.51+.46*z**.87)*(.94-.53*y**1.12)*(.96-.15*abs(nx)**3)
        cream=np.array([.435,.371,.315])
        rgb[np.searchsorted(rows,ids)]=cream*cavity*tone[:,None]
    uv,pbr=helper_palette(a,rgb,.56,'Recovered enamel')
    # Retain the original atlas coordinates on a spare UV channel.
    attr=extra['attributes']
    if 'TEXCOORD_0' in attr:
        slot=1
        while 'TEXCOORD_'+str(slot) in attr:slot+=1
        attr['TEXCOORD_'+str(slot)]=attr['TEXCOORD_0']
    attr['TEXCOORD_0']=uv
    return pbr

def islands(v,t,f):
    mx,my,half=f['mouth']
    x,y,z=v.T
    mask=(abs(x-mx)<max(29,half*1.76))&(abs(y-my)<18.)&(z>f['nose'][2]-48.)
    inside=mask[t].all(1)
    ids,sub=np.unique(t[inside],return_inverse=True)
    if len(ids)<100:return []
    first,w=welded(v[ids],.0001)
    mesh=w[sub.reshape(-1,3)]
    net=coo_matrix((np.ones(mesh.size,'u1'),(mesh.ravel(),mesh[:,[1,2,0]].ravel())),shape=(len(first),)*2)
    labels=connected_components(net,directed=False)[1][w]
    crossing=t[~inside&mask[t].any(1)].ravel()
    excluded=set(labels[np.isin(ids,crossing)])
    groups=[]
    for k,count in zip(*np.unique(labels,return_counts=True)):
        if k in excluded or count<12:continue
        group=ids[labels==k]
        q=v[group]
        mid=.5*(q.min(0)+q.max(0))
        w0,h,d=np.ptp(q,0)
        if (1.1<w0<8.5 and 1.7<h<9. and .45<d<9. and abs(mid[1]-my)<6. and abs(mid[0]-mx)<half*1.36
            and f['nose'][2]-36.<mid[2]<f['nose'][2]-5.):
            groups.append((mid,group))
    if len(groups)<4 or len(groups)>20:return []
    groups.sort(key=lambda u:u[0][0])
    centers=np.array([q[0] for q in groups])
    left=centers[:,0]<mx
    if min(left.sum(),(~left).sum())<2 or np.ptp(centers[:,0])<.79*half:return []
    if np.ptp(centers[:,1])>5.8 or np.max(np.diff(centers[:,0]))>8.5:return []
    return groups

def isolate(a,key,v,t,f):
    found=islands(v,t,f)
    if not found:return None
    mi,pi=key
    main=a.primitive(mi,pi)
    rows=np.sort(np.concatenate([q[1] for q in found]))
    faces=np.isin(t,rows)
    if not np.array_equal(faces.all(1),faces.any(1)):return None
    used=faces.all(1)
    if not used.any() or used.all():return None
    # Keep original attribute correspondence, source UVs and per-key deltas.
    extra=deepcopy(main)
    for src in [extra['attributes']]+extra.get('targets',[]):
        for k,ref in list(src.items()):
            old=a.doc['accessors'][ref]
            src[k]=a.add_array(a.array(ref)[rows],old['type'],k=='POSITION')
            if old.get('normalized'):a.doc['accessors'][src[k]]['normalized']=True
    extra['indices']=a.add_array(np.searchsorted(rows,t[used]).ravel().astype('u4'),'SCALAR')
    main['indices']=a.add_array(t[~used].ravel().astype('u4'),'SCALAR')
    # Teeth baked into an undifferentiated skin/mouth atlas often inherit
    # lip colours. Give the recovered dental surface its own enamel shader.
    mat=a.doc.setdefault('materials',[])
    mat.append(dict(name='MW • Recovered enamel',doubleSided=True,
                    pbrMetallicRoughness=enamel(a,extra,v,rows,found,f)))
    extra['material']=len(mat)-1
    # The skin atlas and its vertex tint are unrelated to recovered enamel.
    for label in list(extra['attributes']):
        if label.startswith('COLOR_'):del extra['attributes'][label]
    new=a.doc['meshes'][mi]['primitives']
    new.append(extra)
    return dict(mesh=mi,primitive=len(new)-1,rows=rows,triangles=t[~used],count=len(found))
