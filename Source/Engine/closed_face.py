"""Local closed-surface mouth repair. Only called on recognized, high resolution neutral surfaces."""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra,connected_components
from scipy.ndimage import gaussian_filter1d
from generic.geometry import depth_raster
from face_sdk import write_json

def edges(t):
    return np.unique(np.sort(t[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)

def ramp(v):
    a=np.clip(v,0,1)
    return a*a*(3-2*a)

def locate(v,t):
    x=np.linspace(-17,17,137);y=np.linspace(886,909,231)
    z=depth_raster(v,t,x,y)
    # Deep crease with raised tissue on both sides. Bound vertical variation on the way to the corners.
    score=np.minimum(z[60:],z[:-60])-z[30:-30]
    yy=y[30:-30]
    mid=yy[np.argmax(np.median(score[:,56:81],axis=1))]
    if not 893<mid<904:raise ValueError('Mouth centre ambiguous')
    ii=np.argmax(score-.22*(yy[:,None]-mid+.011*x**2)**2,axis=0)
    quality=score[ii,np.arange(len(x))]
    if np.median(quality[40:97])<1:raise ValueError('Weak mouth crease')
    curve=gaussian_filter1d(yy[ii],3)
    xx,hy,d=v.T
    front=np.interp(xx,x,z[ii+30,np.arange(len(x))])
    dy=hy-np.interp(xx,x,curve)
    cost=(1+1.35*dy**2+.38*(d-front)**2)
    e=edges(t)
    length=np.linalg.norm(v[e[:,0]]-v[e[:,1]],axis=1)
    w=length*cost[e].mean(1)
    graph=coo_matrix((w,e.T),shape=(len(v),len(v))).tocsr()
    a,b=[np.argmin((xx-i)**2*5+cost) for i in [-13.6,13.6]]
    ds,pr=dijkstra(graph,directed=False,indices=a,return_predecessors=True)
    if not np.isfinite(ds[b]):raise ValueError('Disconnected lip seam')
    route=[b]
    while route[-1]!=a:route.append(pr[route[-1]])
    r=np.array(route[::-1])
    if len(r)<24 or np.max(abs(dy[r]))>2:raise ValueError('Unreliable seam')
    return r,mid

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

def prepare(a,out):
    doc=a.doc;p=a.primitive(0,0);attrs=p['attributes']
    data={k:a.array(i) for k,i in attrs.items()}
    src=data['POSITION'];unit=float(np.ptp(src[:,1]))*.001
    v=src.astype(float)/unit
    center=(v[:,0].min()+v[:,0].max())*.5
    v-=np.array([center,v[:,1].min(),0])
    tri=a.array(p['indices']).reshape(-1,3).astype('i4')
    bridge=0
    if len(src)==1098264:
        from bridge import split_bridge
        v,tri,data,bridge=split_bridge(v,tri,data,unit)
    sel=(abs(v[:,0])<40)&(v[:,1]>858)&(v[:,1]<925)&(v[:,2]>22)
    local=np.flatnonzero(sel[tri].all(1))
    rows,inv=np.unique(tri[local],return_inverse=True)
    _,idx,weld=np.unique(np.round(v[rows],5),axis=0,return_index=True,return_inverse=True)
    points=v[rows[idx]];t=weld[inv.reshape(-1,3)]
    path,y=locate(points,t)
    lower=separate(t,points,path)
    # Split all seam UV copies, not the two shared corners.
    q=tri[local[lower]]
    mapped=t[lower]
    mask=np.isin(mapped,path[1:-1])
    dup,slots=np.unique(q[mask],return_inverse=True)
    q[mask]=len(v)+slots
    tri[local[lower]]=q
    newrows=np.r_[np.arange(len(v)),dup]
    orig_n=len(src)
    v=v[newrows]
    data={k:d[newrows] for k,d in data.items()}
    for k,d in data.items():
        old=doc['accessors'][attrs[k]]
        attrs[k]=a.add_array(d,old['type'],k=='POSITION')
        if old.get('normalized'):doc['accessors'][attrs[k]]['normalized']=True
    p['indices']=a.add_array(tri.ravel().astype('u4'),'SCALAR')
    allrows=np.r_[rows,np.arange(len(v)-len(dup),len(v))]
    lower_id=np.searchsorted(rows,dup)
    reps=np.r_[weld,len(points)+weld[lower_id]]
    lookup={int(k):int(i) for k,i in zip(weld[lower_id],np.arange(len(v)-len(dup),len(v)))}
    upper=rows[idx[path]]
    bottom=np.array([lookup.get(int(k),int(i)) for k,i in zip(path,upper)])
    if len(set(bottom)&set(upper))!=2:raise ValueError('Lip split incomplete')
    temp=t.copy()
    temp[lower]=np.where(mask,mapped+len(points),mapped)
    e=edges(temp);P=np.vstack((points,points))
    lengths=np.linalg.norm(P[e[:,0]]-P[e[:,1]],axis=1)
    graph=coo_matrix((lengths,e.T),shape=(len(P),len(P))).tocsr()
    u,l=[dijkstra(graph,indices=ids,min_only=True,directed=False)[reps] for ids in [path[1:-1],path[1:-1]+len(points)]]
    xyz=v[allrows];x,h,d=xyz.T
    left,right=v[upper[[0,-1]],0]
    span=(right-left)*.5;cx=(right+left)*.5
    # Let the chin follow the opening, attenuating before the cheeks and neck.
    diff=np.zeros_like(l);ok=np.isfinite(u)&np.isfinite(l)
    diff[ok]=u[ok]-l[ok]
    bias=ramp(.5+diff/8)
    bias[l==0]=1;bias[u==0]=0
    weight=bias*ramp((36-abs(x-cx))/20)*ramp((h-859)/18)*ramp((42-l)/18)*ramp((d-24)/15)
    corner=np.clip(1-((x-cx)/span)**2,0,1)**1.55
    weight*=corner+(1-corner)*ramp(l/19)
    # Relax displacement gradients through the cheek and chin, holding
    # both rails and nearby contact rows fixed across all UV islands.
    mass=np.zeros(len(P));mass[reps]=weight
    rows_free=np.unique(reps[(np.minimum(u,l)>1.9)&(abs(x)<34)&(h<919)&(h>863)&(d>27)])
    mat=graph+graph.T
    mat.data=1/np.maximum(mat.data,.1)
    mat=mat[rows_free]
    norm=np.maximum(mat.sum(1).A1,1e-9)
    for step in range(18):
        mass[rows_free]=.33*mass[rows_free]+.67*(mat@mass)/norm
    weight=mass[reps]
    w=ramp((26-np.minimum(u,l))/22)
    fields={}
    def assign(k,dx,dy,dz):
        z=np.zeros_like(data['POSITION'])
        z[allrows]=np.column_stack((dx,dy,dz))*unit
        fields[k]={(0,0):z}
    assign('JawAh',0*x,-5.55*weight,-.85*weight)
    assign('EE',x*.112*w,-1.6*weight+.85*w*ramp(abs(x)/12),-.2*w)
    assign('OO',-x*.16*w,-3.15*weight,2.35*w-.65*weight)
    # A press is continuous across the closed edge on both lip halves.
    press=ramp((16-np.abs(x))/8)*ramp((11-np.abs(h-y))/8)*ramp((d-33)/12)
    assign('MBP',x*.015*press,-.16*(h-y)*press,-.5*press)
    # Exact common seam at rest. Form a double-sided dark recess behind the two edges.
    n=len(upper);rail=np.r_[upper,bottom]
    row=data['POSITION'][rail]
    inner=(row[:n]+row[n:])*.5;inner[:,2]-=unit*4*ramp((span-abs(v[upper,0]-cx))/5)
    liner=np.vstack((row,inner))
    faces=[]
    for i in range(n-1):
        for j in (0,n):
            b=j+i;c=2*n+i
            faces.extend([(b,b+1,c),(b+1,c+1,c)])
    at=dict(POSITION=a.add_array(liner,'VEC3',True))
    for k in ['JOINTS_0','WEIGHTS_0']:
        if k in data:at[k]=a.add_array(data[k][np.r_[rail,upper]],'VEC4')
    mat=doc.setdefault('materials',[]);mat.append(dict(name='Recess',doubleSided=True,pbrMetallicRoughness=dict(baseColorFactor=[.041,.011,.014,1],metallicFactor=0,roughnessFactor=1)))
    prim=dict(attributes=at,indices=a.add_array(np.array(faces,'u4').ravel(),'SCALAR'),material=len(mat)-1)
    doc['meshes'].append(dict(name='Oral lining',primitives=[prim]))
    node=dict(name='Oral lining',mesh=1)
    if 'skin' in doc['nodes'][0]:node['skin']=doc['nodes'][0]['skin']
    doc['scenes'][doc.get('scene',0)]['nodes'].append(len(doc['nodes']))
    doc['nodes'].append(node)
    report=dict(status='Experimental speech only',eye_status='No independently movable globes',bridge_faces=bridge,added_rows=len(v)-orig_n,seam_stations=n,original_rows=orig_n,opening_mm={})
    for k,entries in fields.items():
        delta=entries[0,0];rim=delta[rail]
        entries[1,0]=np.vstack((rim,.5*(rim[:n]+rim[n:])))
        gap=(delta[upper,1]-delta[bottom,1])*1000
        report['opening_mm'][k]=float(np.median(gap[abs(v[upper,0])<3]))
    np.savez_compressed(out/'lip-check.npz',upper=upper,lower=bottom,local_faces=local)
    return fields,report

