"""Neutral-space geometry for generic fitting. All calculations use world metres, +Y up."""
from dataclasses import dataclass
import re
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

def tokens(name):
    return set(re.findall(r'[a-z]+|[0-9]+', re.sub(r'(?<=[a-z])(?=[A-Z])',' ',name).lower()))

def transform_points(points,matrix):
    return np.asarray(points,float)@matrix[:3,:3].T+matrix[:3,3]

@dataclass
class Surface:
    mesh:int
    primitive:int
    names:set
    mesh_names:set
    points:np.ndarray
    tri:np.ndarray
    inverse_linear:np.ndarray
    local:np.ndarray

    @property
    def key(self):return (self.mesh,self.primitive)

    def local_delta(self,world):
        if self.inverse_linear.ndim==2:
            local=world@self.inverse_linear.T
        else:
            local=np.einsum('nij,nj->ni',self.inverse_linear,world)
        return np.asarray(local,dtype='f4')

def skin_frame(asset,node,attributes,v,matrix):
    if 'skin' not in node:
        return transform_points(v,matrix),np.linalg.inv(matrix[:3,:3])
    skin=asset.doc['skins'][node['skin']]
    inverse=(asset.array(skin['inverseBindMatrices']).reshape(-1,4,4).transpose(0,2,1)
             if 'inverseBindMatrices' in skin else np.tile(np.eye(4),(len(skin['joints']),1,1)))
    transforms=np.array([asset.world_matrix(i) for i in skin['joints']])@inverse
    if np.allclose(transforms,transforms[0],rtol=0,atol=1e-7):
        return transform_points(v,transforms[0]),np.linalg.inv(transforms[0,:3,:3])
    accum=np.zeros((len(v),3,4));total=np.zeros(len(v))
    for key in attributes:
        if not key.startswith('JOINTS_'):continue
        joints=asset.array(attributes[key]).astype(int)
        weights=asset.array(attributes['WEIGHTS_'+key.split('_')[1]])
        if weights.dtype.kind in 'iu':weights=weights/np.iinfo(weights.dtype).max
        total+=weights.sum(1)
        for col in range(joints.shape[1]):
            accum+=weights[:,col,None,None]*transforms[joints[:,col],:3,:]
    good=total>1e-7
    accum[good]/=total[good,None,None]
    accum[~good]=matrix[:3,:]
    return np.einsum('nij,nj->ni',accum[:,:,:3],v)+accum[:,:,3],np.linalg.inv(accum[:,:,:3])

def surfaces(asset):
    doc=asset.doc
    result=[]
    for mi,m in enumerate(doc.get('meshes',[])):
        instances=[i for i,n in enumerate(doc.get('nodes',[])) if n.get('mesh')==mi]
        if len(instances)!=1:continue
        ni=instances[0];node=doc['nodes'][ni]
        matrix=np.asarray(asset.world_matrix(ni),float)
        for pi,p in enumerate(m['primitives']):
            if p.get('mode',4)!=4 or 'POSITION' not in p.get('attributes',{}):continue
            v=asset.array(p['attributes']['POSITION'])
            t=(asset.array(p['indices']).ravel() if 'indices' in p else np.arange(len(v))).reshape(-1,3)
            mesh_names=tokens(m.get('name','')+' '+node.get('name',''))
            material=doc['materials'][p['material']].get('name','') if 'material' in p else ''
            names=mesh_names|tokens(material)
            world,inv=skin_frame(asset,node,p['attributes'],v,matrix)
            result.append(Surface(mi,pi,names,mesh_names,world,t,inv,v))
    return result

def rigid_delta(points,center,axis,angle):
    axis=np.asarray(axis,float);axis=axis/np.linalg.norm(axis)
    off=points-center
    return (np.cos(angle)-1)*off+np.sin(angle)*np.cross(axis,off)+(1-np.cos(angle))*(off@axis)[:,None]*axis

def sphere(points):
    cloud=np.unique(points.round(9),axis=0)
    origin=(cloud.min(0)+cloud.max(0))*.5
    q=cloud-origin
    design=np.c_[2*q,np.ones(len(q))]
    coeff,_,rank,_=np.linalg.lstsq(design,np.einsum('ij,ij->i',q,q),rcond=None)
    center=origin+coeff[:3];radius=np.median(np.linalg.norm(cloud-center,axis=1))
    residual=np.abs(np.linalg.norm(cloud-center,axis=1)-radius)
    if rank<4 or radius<=0:raise ValueError('Globe has no usable three-dimensional fit')
    return center,float(radius),float(np.quantile(residual,.8)/radius)

class Topology:
    def __init__(self,s):
        self.surface=s
        # Seam reconciliation only for adjacency. Keep source rows and render UV splits intact.
        _,idx,rev=np.unique(np.round(s.points*1e7).astype('int64'),axis=0,return_index=True,return_inverse=True)
        self.points=s.points[idx];self.orig=idx;self.map=rev.ravel()
        tri=self.map[s.tri]
        edges=np.vstack([tri[:,[0,1]],tri[:,[1,2]],tri[:,[2,0]]])
        e,ct=np.unique(np.sort(edges,axis=1),axis=0,return_counts=True)
        keep=e[:,0]!=e[:,1];e=e[keep];ct=ct[keep]
        lengths=np.linalg.norm(self.points[e[:,0]]-self.points[e[:,1]],axis=1)
        n=len(self.points)
        self.graph=coo_matrix((np.r_[lengths,lengths],(np.r_[e[:,0],e[:,1]],np.r_[e[:,1],e[:,0]])),shape=(n,n)).tocsr()
        self.loops=[]
        boundary=e[ct==1]
        if not len(boundary):return
        u,local=np.unique(boundary,return_inverse=True);b=local.reshape(-1,2)
        adjacency=coo_matrix((np.ones(len(b)),b.T),shape=(len(u),len(u)))
        count,group=connected_components(adjacency,directed=False)
        for k in range(count):
            subset=group[b[:,0]]==k
            pairs=b[subset]
            if len(pairs)<8:continue
            neighbors={}
            for a,c in pairs:
                neighbors.setdefault(a,[]).append(c);neighbors.setdefault(c,[]).append(a)
            if any(len(n)!=2 for n in neighbors.values()):continue
            first=min(neighbors);order=[first];prev=-1;now=first
            while True:
                nxt=next(v for v in neighbors[now] if v!=prev)
                if nxt==first:break
                order.append(nxt);prev,now=now,nxt
            self.loops.append(u[order])

    def routes(self,anchors):
        # Four anatomically distinct markers per aperture. Each ordered path is
        # geodesic on the actual skin and must retain a separate interior.
        m=np.asarray(anchors,int)
        if m.shape!=(4,) or (m<0).any() or m.max()>=len(self.map):raise ValueError('four valid source row IDs required')
        left,upper,right,lower=self.map[m]
        def path(a,b):
            dist,pred=dijkstra(self.graph,indices=a,return_predecessors=True)
            if not np.isfinite(dist[b]):raise ValueError('Disconnected aperture markers')
            trail=[b]
            while trail[-1]!=a:trail.append(pred[trail[-1]])
            return trail[::-1]
        top=np.array(path(left,upper)+path(upper,right)[1:])
        bot=np.array(path(left,lower)+path(lower,right)[1:])
        if set(top[1:-1])&set(bot[1:-1]):raise ValueError('Upper and lower aperture routes overlap; pick separate lip/lid surfaces')
        return top,bot

    def split_loop(self,loop):
        pts=self.points[loop];a=int(np.argmin(pts[:,0]));b=int(np.argmax(pts[:,0]))
        order=np.roll(loop,-a);k=int(np.where(order==loop[b])[0][0])
        x=order[:k+1];y=np.r_[order[0],order[:k:-1],order[k]]
        if min(len(x),len(y))<4:raise ValueError('Aperture has too few independent rim samples')
        if np.mean(self.points[x,1])<np.mean(self.points[y,1]):x,y=y,x
        return x,y

def interpolate(rail,xx):
    order=np.argsort(rail[:,0],kind='stable')
    x,i=np.unique(rail[order,0],return_index=True);ord2=order[i]
    return np.stack([xx,np.interp(xx,x,rail[ord2,1]),np.interp(xx,x,rail[ord2,2])],axis=-1)

def depth_raster(points,faces,xs,ys,cull_back=False):
    """Frontmost triangle depth on an orthographic rectangular grid."""
    depth=np.full((len(ys),len(xs)),-np.inf)
    tri=points[faces]
    low=tri.min(1);high=tri.max(1)
    use=(low[:,0]<=xs[-1])&(high[:,0]>=xs[0])&(low[:,1]<=ys[-1])&(high[:,1]>=ys[0])
    for p,lo,hi in zip(tri[use],low[use],high[use]):
        x0,x1=np.searchsorted(xs,[lo[0],hi[0]],side='left')
        y0,y1=np.searchsorted(ys,[lo[1],hi[1]],side='left')
        x1=min(x1+1,len(xs));y1=min(y1+1,len(ys))
        if x0>=x1 or y0>=y1:continue
        a,b,c=p
        bx,by=b[:2]-a[:2];cx,cy=c[:2]-a[:2];det=bx*cy-by*cx
        if abs(det)<1e-15 or (cull_back and det<=0):continue
        dx=xs[x0:x1][None,:]-a[0];dy=ys[y0:y1,None]-a[1]
        u=(dx*cy-dy*cx)/det;v=(bx*dy-by*dx)/det
        z=a[2]+u*(b[2]-a[2])+v*(c[2]-a[2]);visible=(u>=-1e-6)&(v>=-1e-6)&(u+v<=1.000001)
        old=depth[y0:y1,x0:x1];np.maximum(old,np.where(visible,z,-np.inf),out=old)
    return depth

def visible_eye_rims(top,eye_parts,center,radius,one_sided=False,extra_occluders=()):
    """Independently identify the visible globe between actual upper/lower skin silhouettes."""
    xs=center[0]+radius*np.linspace(-1.25,1.25,67)
    ys=center[1]+radius*np.linspace(-1.,1.,83)
    z=depth_raster(top.surface.points,top.surface.tri,xs,ys)
    for s in extra_occluders:
        z=np.maximum(z,depth_raster(s.points,s.tri,xs,ys))
    globe=np.maximum.reduce([depth_raster(s.points,s.tri,xs,ys,cull_back=one_sided) for s in eye_parts])
    visible=np.isfinite(globe)&(globe>=z-1e-6)
    candidates=[]
    for ix in range(1,len(xs)-1):
        picks=np.flatnonzero(visible[:,ix])
        if len(picks)<3 or picks[0]==0 or picks[-1]==len(ys)-1:continue
        # Adjacent skin samples are required on both boundaries. Ignore exposed
        # eye silhouettes lacking an attached covering sheet.
        segments=np.split(picks,np.where(np.diff(picks)>1)[0]+1)
        band=max(segments,key=len);lo,hi=band[0]-1,band[-1]+1
        if np.isfinite(z[[hi,lo],ix]).all() and len(band)>2:
            candidates.append((ix,[xs[ix],(ys[hi]+ys[hi-1])/2,z[hi,ix]],[xs[ix],(ys[lo]+ys[lo+1])/2,z[lo,ix]]))
    if len(candidates)<14:return None
    tracks=np.split(np.arange(len(candidates)),np.where(np.diff([r[0] for r in candidates])>2)[0]+1)
    take=max(tracks,key=len)
    if len(take)<14:return None
    upper=np.array([candidates[i][1] for i in take]);lower=np.array([candidates[i][2] for i in take])
    if np.ptp(upper[:,0])<.75*radius:return None
    return upper,lower

def rail_distances(top,upper,lower,width):
    tree=cKDTree(top.points)
    dist1,ids1=tree.query(upper);dist2,ids2=tree.query(lower)
    if max(np.median(dist1),np.median(dist2))>.12*width:raise ValueError('Rim support too sparse at this resolution')
    g1=dijkstra(top.graph,directed=False,indices=np.unique(ids1),min_only=True)
    g2=dijkstra(top.graph,directed=False,indices=np.unique(ids2),min_only=True)
    return g1,g2

