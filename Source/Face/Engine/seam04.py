"""Conservative extension of the R03 mouth splitter. No topology change on an uncertain route."""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra,connected_components
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter1d,gaussian_filter,map_coordinates
from surface import edges,length,smooth

def pixel(x,y):return (np.asarray(x)*4.+352.,352.-np.asarray(y)*4.)

def separate(t,v,r):
    # Partition each vertex fan across the seam, preserving original UV splits.
    hit=np.isin(t,r[1:-1]).any(1)
    ids=np.flatnonzero(hit)
    cut={tuple(sorted(pair)) for pair in zip(r,r[1:])}
    neighbors={}
    for k,row in enumerate(t[ids]):
        for i,j in [(0,1),(1,2),(0,2)]:
            key=tuple(sorted((row[i],row[j])))
            neighbors.setdefault(key,[]).append(k)
    links=np.asarray([q for pair,q in neighbors.items() if len(q)==2 and pair not in cut])
    count,g=connected_components(coo_matrix((np.ones(len(links)),links.T),shape=(len(ids),len(ids))),directed=False)
    if count!=2 or any(len(neighbors.get(k,[]))!=2 for k in cut):raise ValueError('Non-manifold lip fan')
    mean=v[t[ids],1].mean(1)
    lower=np.argmin([mean[g==i].mean() for i in range(2)])
    return ids[g==lower]



def edge_counts(tri):
    pairs=tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2)
    _,first,count=np.unique(np.sort(pairs,axis=1),axis=0,return_index=True,return_counts=True)
    return pairs[first],count

def join_split_rows(points,tri):
    """Recover tiny UV splits for tracing only, without welding the actual mesh.

    Require opposite halfedges with one exact shared endpoint, and reject
    chains of near matches, collapsed faces or a new non-manifold edge.
    """
    pairs,count=edge_counts(tri)
    rim=pairs[count==1]
    # At 1.8 m this is a maximum separation of 0.045 mm.
    eps=.025
    close=cKDTree(points[rim].mean(1)).query_pairs(.5*eps,output_type='ndarray')
    a,b=rim[close[:,0]],rim[close[:,1],::-1]
    shared=(a==b).sum(1)==1
    a,b=a[shared],b[shared]
    u,w=a[a!=b],b[a!=b]
    if not len(u):return
    graph=coo_matrix((np.ones(len(u)),(u,w)),shape=(len(points),)*2)
    _,labels=connected_components(graph,directed=False)
    # Leave ambiguous junctions untouched, including chains of nearby splits.
    large=np.bincount(labels)[labels]>2
    labels[large]=len(points)+np.flatnonzero(large)
    _,first,ids=np.unique(labels,return_index=True,return_inverse=True)
    joined=ids[tri]
    if np.any(np.diff(np.sort(joined),axis=1)==0):return
    if np.sum(edge_counts(joined)[1]>2)>np.sum(count>2):return
    return first,ids

def trace(points,tri,d,f,manifold=False):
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
    if manifold:
        # An authored mouth lining can share four triangles at the apparent
        # crease. Follow a nearby two-sided skin chain, never cut those fans.
        pairs,count=edge_counts(tri)
        invalid=np.unique(pairs[count!=2])
        penalty[invalid]=np.inf
        cost[np.isin(arc,invalid).any(1)]=np.inf
        if not np.isfinite(penalty).any():raise ValueError('No two-sided lip boundary')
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
    if len(r)<15 or np.max(np.abs(dy[r]))>2.15 or np.quantile(abs(z[r]-surface[r]),.94)>2.85:
        raise ValueError('Too little geometry for a reliable lip boundary')
    if np.max(-np.diff(x[r]))>.78 or (x[r[-1]]-x[r[0]])<1.45*half:
        raise ValueError('Folded or incomplete lip boundary')
    # A prominent tusk or folded cheek may interrupt the crease. Stop at
    # its innermost turn if the chain doubles back toward the camera. An
    # extrusion at the projecting edge would peek out through the cheek.
    original=len(r)
    for sign in (1,-1):
        path=r[::sign]
        start=path[0]
        indices=np.flatnonzero((x[path]-x[start])*sign<half*.36)
        k=int(indices[np.argmin(z[path[indices]])])
        if k<2 or k>len(path)-15:continue
        back=path[k]
        if z[start]-z[back]<max(1.56,.113*half):continue
        if z[path[:k]].max()-z[back]<max(2.05,.138*half):continue
        if abs(x[back])<.68*half or abs(x[path[-1]]-x[back])<1.45*half:continue
        r=path[k:][::sign].copy()
    record=dict(surface_relief=contour,crease_score=val,mean_error=float(np.mean(abs(dy[r]))),stations=len(r),
                route='Two-sided skin detour' if manifold else 'Direct crease')
    if original!=len(r):record['corner_return']=original-len(r)
    return r,record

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
    try:
        low=separate(t,p,r)
    except ValueError:
        # A valid crease was measured, but the shortest edge route was unsafe.
        # Recheck the entire alternate path and fan before modifying any buffer.
        remap=join_split_rows(p,t)
        if remap is not None:
            keep,ids=remap
            first,weld,p,t=first[keep],ids[weld],p[keep],ids[t]
        r,meta=trace(p,t,d,f,manifold=True)
        low=separate(t,p,r)
        if remap is not None:meta['analysis_row_pairs']=len(ids)-len(keep)
        # If an inner mouth already touches the lip, a deep generated lining
        # would intersect that geometry when rounding or smiling.
        pairs,count=edge_counts(t)
        multi=np.unique(pairs[count>2])
        if len(multi) and np.sum(cKDTree(p[multi]).query(p[r])[0]<2.)>len(r)/3:
            meta['lining_depth']=.85
    lower=t[low].copy()
    mark=np.isin(lower,r[1:-1])
    q=tri[faces[low]].astype('i4',copy=True)
    dup,slot=np.unique(q[mark],return_inverse=True)
    q[mark]=len(v)+slot.ravel()
    if len(dup)>12*len(r):raise ValueError('Too many coincident lip boundaries')
    # Flag unsupported fans before touching any asset buffers.
    bottom=np.sort(weld[np.searchsorted(rows,dup)])
    if not np.array_equal(np.unique(bottom),np.sort(r[1:-1])):raise ValueError('Lower lip is discontinuous')
    newtri=tri.astype('i4',copy=True)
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
    available=np.unique(newtri[faces].ravel())
    available=available[available<len(v)]
    keep={int(k):int(i) for k,i in zip(weld[np.searchsorted(rows,available)],available)}
    if any(int(k) not in keep for k in r):raise ValueError('Missing upper seam')
    up=np.asarray([keep[int(k)] for k in r])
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
