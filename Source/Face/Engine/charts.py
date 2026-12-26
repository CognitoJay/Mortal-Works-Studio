"""Close microscopic cracks between matching texture-chart boundaries on a copy.

A scan can contain two almost coincident positions on opposite sides of a UV
edge. Diffusing jaw weights across just one side makes the crack much larger
during articulation. Match directed boundary edges, retain all separate
attribute rows and put their endpoints at the same bind-space position.
"""
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from surface import welded,length,area_vectors,unit

def pairs(points,tri,epsilon):
    edges=tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2)
    _,i,count=np.unique(np.sort(edges,axis=1),axis=0,return_counts=True,return_index=True)
    first=i[count==1]
    if len(first)<2 or len(first)>75000:return None
    open_edges=edges[first]
    lengths=length(points[open_edges[:,0]]-points[open_edges[:,1]])
    candidates=cKDTree(points[open_edges].mean(1)).query_pairs(epsilon,output_type='ndarray')
    if not len(candidates):return None
    i,j=candidates.T
    a,b=open_edges[i],open_edges[j,::-1]
    d=length(points[a]-points[b])
    shortest=np.minimum(lengths[i],lengths[j])
    keep=(d.max(1)<=epsilon)&(d.max(1)<.14*shortest)&(shortest>.06)
    # Exclude opposing sheets, eyelid margins, overlapping duplicates and
    # the outer boundary of a genuinely open mouth.
    norms=unit(area_vectors(points,tri[first//3]))
    cosine=(norms[i]*norms[j]).sum(1)
    shared=np.any(a==b,axis=1)
    keep&=(cosine>.22)&(shared|(cosine>.67))
    opportunities=np.bincount(candidates[keep].ravel(),minlength=len(open_edges))
    keep&=(opportunities[i]==1)&(opportunities[j]==1)
    a,b=a[keep].ravel(),b[keep].ravel()
    unequal=a!=b
    if not unequal.any():return None
    links=np.unique(np.sort(np.stack((a[unequal],b[unequal]),axis=1),axis=1),axis=0)
    graph=coo_matrix((np.ones(len(links)),links.T),shape=(len(points),)*2)
    n,component=connected_components(graph,directed=False)
    size=np.bincount(component)
    centers=np.stack([np.bincount(component,weights=x)/size for x in points.T],axis=1)
    # Skip a whole group if a skinny triangle would collapse, or if a
    # chain of short edges would transfer the correction across the face.
    reject=(size>4)
    reject[component[length(centers[component]-points)>.62*epsilon]]=True
    before=area_vectors(points,tri)
    mapped=component[tri]
    after=area_vectors(centers,mapped)
    changed=(size[mapped]>1).any(1)
    bad=((before*after).sum(1)<.62*(before*before).sum(1))|np.any(np.diff(np.sort(mapped,axis=1),axis=1)==0,axis=1)
    reject[mapped[bad&changed].ravel()]=True
    # Only a two-sided join is permitted. An existing nonmanifold edge
    # elsewhere in a scan must not widen the scope of the repair.
    equivalent=component[edges]
    u,c=np.unique(np.sort(equivalent,axis=1),axis=0,return_counts=True)
    reject[u[c>2].ravel()]=True
    update=(size[component]>1)&~reject[component]
    if not update.any():return None
    return update,component

def close(a,key,v,tri,f,epsilon=.028):
    p=a.primitive(*key)
    attr=p['attributes']
    if p.get('targets') or a.doc['accessors'][attr['POSITION']]['componentType']!=5126:return v,None
    mx,my,w=f['mouth']
    x,y,z=v.T
    roi=(abs(x-mx)<max(47.,2.18*w))&(y>my-43.)&(y<34.)&(z>f['nose'][2]-53.)
    t=tri[roi[tri].all(1)]
    if len(t)<680 or len(t)>350000:return v,None
    rows,inv=np.unique(t,return_inverse=True)
    first,index=welded(v[rows],1.e-6)
    points=v[rows[first]]
    result=pairs(points,index[inv].reshape(-1,3),epsilon)
    if result is None:return v,None
    fixed,comp=result
    select=fixed[index]
    ids=rows[select]
    group,links=np.unique(comp[index[select]],return_inverse=True)
    links=links.ravel()
    def mean(data):
        count=np.bincount(links)
        return np.column_stack([np.bincount(links,weights=d)/count for d in data[ids].T])[links]
    # Round in mesh-local float32, identically across texture and hard-edge rows.
    raw=a.array(attr['POSITION']).copy()
    after=mean(raw)
    work=v.copy()
    work[ids]=mean(v)
    shift=length(work[ids]-v[ids])
    if shift.max()>.72*epsilon:return v,None
    raw[ids]=after
    attr['POSITION']=a.add_array(raw,'VEC3',True)
    stats=dict(groups=len(group),rows=len(ids),max_shift=round(float(shift.max()),7),
               mean_shift=round(float(shift.mean()),7),preserved_rows=True)
    return work,stats
