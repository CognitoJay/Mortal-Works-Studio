"""Conservative extension of the R03 mouth splitter. No topology change on an uncertain route."""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.ndimage import gaussian_filter1d,gaussian_filter,map_coordinates
from closed_face import separate,edges
from anatomy04 import length,smooth
from markers04 import pixel,SCALE

def trace(points,tri,d,f):
    mx,my,half=f['mouth']
    x,y,z=points.T
    x=x-mx
    raw=d['rgb'].astype('f4')
    rgb=(raw[:,:,1]*.48+raw[:,:,0]*.34+raw[:,:,2]*.18)/255.
    zmap=gaussian_filter(np.maximum(-30.,d['depth']),1.26)
    shade=gaussian_filter(rgb,1.25)
    # Trace the dark relief valley, suppressing the lower lip shadow and philtrum.
    xx=np.linspace(-half-2,half+2,161)
    yy=np.arange(my-7,my+7.001,.2)
    X,Y=np.meshgrid(xx+mx,yy)
    def sample(img,delta):
        u,v=pixel(X,Y+delta)
        return map_coordinates(img,[v,u],order=1)
    heightrange=2.9*f['scale']
    def local(img,dy):
        return np.minimum(sample(img,dy),sample(img,-dy))-sample(img,0)
    valley=local(zmap,heightrange)
    shadow=local(shade,heightrange)
    score=.74*np.clip(valley,-1.,2.5)+3.5*np.clip(shadow,-.32,.45)
    loc=np.argmax(score-.072*(Y-my)**2,axis=0)
    yref=gaussian_filter1d(yy[loc],4.)
    proximity=np.abs(Y-yref)
    pick=np.argmax(score-.16*proximity**2-.005*(Y-my)**2,axis=0)
    curve=gaussian_filter1d(yy[pick],2.8)
    quality=score[pick,np.arange(len(xx))]
    relief=valley[pick,np.arange(len(xx))]
    val=float(np.median(quality[45:116]))
    contour=float(np.median(relief[45:116]))
    if val<.245 or contour<.088:raise ValueError('Closed or painted mouth without a measurable inner crease')
    surface=np.interp(x,xx,sample(zmap,0)[pick,np.arange(len(xx))])
    dy=y-np.interp(x,xx,curve)
    penalty=1.+1.1*dy**2+.33*(z-surface)**2
    arc=edges(tri)
    widths=length(points[arc[:,0]]-points[arc[:,1]])
    cost=np.maximum(widths,.00002)*penalty[arc].mean(1)
    net=coo_matrix((cost,arc.T),shape=(len(points),)*2).tocsr()
    ids=[]
    # End the opening slightly medial to the visible lip corners.
    for sign in [-1,1]:
        i=np.argmin(penalty+7.*(x-sign*half*.89)**2)
        ids.append(i)
    left,right=ids
    dist,pr=dijkstra(net,directed=False,indices=left,return_predecessors=True)
    if not np.isfinite(dist[right]):raise ValueError('Lip crease has no continuous edge path')
    r=[right]
    while r[-1]!=left:
        if len(r)>480 or pr[r[-1]]<0:raise ValueError('Invalid seam predecessors')
        r.append(pr[r[-1]])
    r=np.array(r[::-1])
    if len(r)<20 or np.max(np.abs(dy[r]))>2.15 or np.quantile(abs(z[r]-surface[r]),.94)>2.85:
        raise ValueError('Too little geometry for a reliable lip boundary')
    if np.max(-np.diff(x[r]))>.78 or (x[r[-1]]-x[r[0]])<1.45*half:
        raise ValueError('Folded or incomplete lip boundary')
    return r,dict(surface_relief=contour,crease_score=val,mean_error=float(np.mean(abs(dy[r]))),stations=len(r))

def plan(v,tri,d,f):
    x,y,z=v.T
    mx,my,half=f['mouth']
    pick=(abs(x-mx)<45.)&(y>my-44)&(y<my+26)&(z>f['nose'][2]-53.)
    faces=np.flatnonzero(pick[tri].all(1))
    if len(faces)<1450:raise ValueError('Too few triangles around the mouth. Preserved closed lips.')
    rows,inv=np.unique(tri[faces],return_inverse=True)
    _,first,weld=np.unique(np.round(v[rows],4),axis=0,return_index=True,return_inverse=True)
    weld=weld.ravel()
    p=v[rows[first]];t=weld[inv.reshape(-1,3)]
    r,meta=trace(p,t,d,f)
    low=separate(t,p,r)
    lower=t[low].copy()
    mark=np.isin(lower,r[1:-1])
    q=tri[faces[low]].copy()
    dup,slot=np.unique(q[mark],return_inverse=True)
    q[mark]=len(v)+slot.ravel()
    if len(dup)>2*len(r):raise ValueError('Too many coincident lip boundaries')
    # Flag unsupported fans before touching any asset buffers.
    bottom=np.sort(weld[np.searchsorted(rows,dup)])
    if not np.array_equal(np.unique(bottom),np.sort(r[1:-1])):raise ValueError('Lower lip is discontinuous')
    newtri=tri.copy()
    newtri[faces[low]]=q
    temp=t.copy()
    temp[low]=np.where(mark,lower+len(p),lower)
    e=edges(temp)
    pair=np.vstack((p,p))
    elen=np.maximum(length(pair[e[:,0]]-pair[e[:,1]]),.0001)
    graph=coo_matrix((elen,e.T),shape=(len(pair),len(pair))).tocsr()
    allrows=np.r_[rows,np.arange(len(v),len(v)+len(dup))]
    ids=weld[np.searchsorted(rows,dup)]
    reps=np.r_[weld,len(p)+ids]
    lookup={int(k):i+len(v) for i,k in enumerate(ids)}
    up=rows[first[r]]
    below=np.array([lookup.get(int(k),int(i)) for k,i in zip(r,up)])
    if len(set(below)&set(up))!=2:raise ValueError('Incomplete lip split')
    u,l=[dijkstra(graph,indices=zone,min_only=True,directed=False)[reps] for zone in [r[1:-1],r[1:-1]+len(p)]]
    v=np.vstack((v,v[dup]))
    a,b=v[up[[0,-1]],0];cx=.5*(a+b);width=.5*(b-a)
    x,y,z=v[allrows].T
    ok=np.isfinite(u)&np.isfinite(l)
    diff=np.zeros_like(l);diff[ok]=u[ok]-l[ok]
    bias=smooth(.5+diff/7.6)
    bias[l<1.e-5]=1.;bias[u<1.e-5]=0.
    weight=bias*smooth((40.-abs(x-cx))/21.)*smooth((y-my+42.)/20.)*smooth((43.-l)/25.)*smooth((z-f['nose'][2]+50.)/20.)
    corner=np.clip(1.-((x-cx)/width)**2,0.,1.)**1.45
    weight*=corner+(1.-corner)*smooth(l/17.)
    mass=np.zeros(len(pair));mass[reps]=weight
    free=np.unique(reps[(np.minimum(u,l)>1.32)&(abs(x-cx)<37.)&(y<my+19)&(y>my-42)&(z>f['nose'][2]-45.)])
    mat=graph+graph.T
    mat.data=1./np.maximum(mat.data,.14)
    mat=mat[free]
    norm=np.maximum(mat.sum(1).A1,1.e-9)
    for _ in range(24):mass[free]=.32*mass[free]+.68*(mat@mass)/norm
    # The geodesic patch ends under the eyes. Fade the lower-jaw field to
    # zero well BEFORE that edge, leaving the cheekbone and nose undisturbed
    # even when a painted face has very little physical mouth relief.
    jaw=np.zeros(len(v),'f4');jaw[allrows]=mass[reps]*smooth((my+18.-y)/13.)
    if np.median(jaw[below[np.abs(v[below,0]-cx)<3]])<.75:raise ValueError('Insufficient jaw motion on planned seam')
    meta.update(original_rows=len(v)-len(dup),added_rows=len(dup),opening='Split along existing edge chain with a recessed inner surface')
    return dict(meta=meta,tri=newtri,dup=dup,up=up,below=below,v=v,jaw=jaw,face_ids=faces,width=width,cx=cx)

def install(a,mi,pi,plan,delta_axes,out):
    """Copy all attributes at each seam, including normals, UVs and skin rows."""
    doc=a.doc
    p=a.primitive(mi,pi);attrs=p['attributes']
    if p.get('targets'):raise ValueError('Cannot split a pre-keyed mouth')
    data={};dup=plan['dup']
    for k,ref in list(attrs.items()):
        src=a.array(ref);v=np.vstack((src,src[dup]))
        old=doc['accessors'][ref]
        attrs[k]=a.add_array(v,old['type'],k=='POSITION')
        if old.get('normalized'):doc['accessors'][attrs[k]]['normalized']=True
        data[k]=v
    p['indices']=a.add_array(plan['tri'].ravel().astype('u4'),'SCALAR')
    up=plan['up'];below=plan['below'];n=len(up)
    rail=np.r_[up,below]
    row=data['POSITION'][rail]
    xx=plan['v'][up,0]
    depth=4.9*smooth((plan['width']-abs(xx-plan['cx']))/4.5)
    offset=np.column_stack((0.*depth,0.*depth,-depth))@delta_axes
    inner=(row[:n]+row[n:])*.5+offset
    liner=np.vstack((row,inner)).astype('f4')
    tri=[]
    for i in range(n-1):
        for j in (0,n):
            r=i+j;b=2*n+i
            tri.extend([(r,r+1,b),(r+1,b+1,b)])
    at=dict(POSITION=a.add_array(liner,'VEC3',True))
    for k in ['JOINTS_0','WEIGHTS_0']:
        if k in data:
            at[k]=a.add_array(data[k][np.r_[rail,up]],'VEC4')
            if doc['accessors'][attrs[k]].get('normalized'):doc['accessors'][at[k]]['normalized']=True
    mat=doc.setdefault('materials',[]);mat.append(dict(name='Inner mouth',doubleSided=True,pbrMetallicRoughness=dict(
            baseColorFactor=[.031,.004,.007,1],metallicFactor=0.,roughnessFactor=.91)))
    newp=dict(attributes=at,indices=a.add_array(np.array(tri,'u4').ravel(),'SCALAR'),material=len(mat)-1)
    parts=doc['meshes'][mi]['primitives'];idx=len(parts);parts.append(newp)
    np.savez_compressed(out/'lip-check.npz',upper=up,lower=below,source_duplicates=dup,local_faces=plan['face_ids'],mesh=mi,prim=pi,lining=idx)
    return idx

