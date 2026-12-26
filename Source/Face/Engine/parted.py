"""Fit an existing aperture on a face that was modelled with parted lips.

Work in face coordinates. The original open mouth stays in the base mesh.
Only speech and active lip controls bring the jaw to its articulatory rest.
"""
import numpy as np
from surface import length,edges,welded,ramp

def loops(border):
    """Independent closed paths, also when a small hole touches a UV seam."""
    adjacent={}
    for a,b in border:
        if a==b:continue
        adjacent.setdefault(a,[]).append(b)
        adjacent.setdefault(b,[]).append(a)
    stack=[];seen=set()
    for root in adjacent:
        if root in seen:continue
        stack.append((root,None))
        parent={}
        while stack:
            here,prev=stack.pop()
            if here in seen:
                if prev==parent.get(here):continue
                run=[prev]
                while run[-1] not in (here,None) and len(run)<900:
                    run.append(parent.get(run[-1]))
                if run[-1]==here and len(run)>=12:yield np.array(run)
                continue
            parent[here]=prev;seen.add(here)
            for j in adjacent[here]:
                if j!=prev:stack.append((j,here))

def perimeter(v,t,f):
    x,y,z=v.T
    cx,cy,h=f['mouth'];nose=f['nose'][2]
    region=(abs(x-cx)<max(26.,1.84*h))&(abs(y-cy)<20.)&(z>nose-41.)
    if region.sum()<14:return
    active=t[region[t].sum(1)>=2]
    pairs=active[:,[[0,1],[1,2],[2,0]]].reshape(-1,2)
    pairs=pairs[region[pairs].all(1)]
    row=np.unique(pairs)
    first,w=welded(v[row],1.e-5)
    eq=row[first[w[np.searchsorted(row,pairs)]]]
    e,c=np.unique(np.sort(eq,axis=1),axis=0,return_counts=True)
    border=e[c==1]
    if len(border)<12:return
    candidates=[]
    for path in loops(border):
        q=v[path]
        width=np.ptp(q[:,0])
        if not 1.03*h<width<3.03*h or width<11.:continue
        x0=np.mean([q[:,0].min(),q[:,0].max()])
        mid=q[abs(q[:,0]-x0)<.24*width]
        if len(mid)<5 or abs(x0-cx)>.63*h:continue
        y0=np.mean(np.percentile(mid[:,1],[6.,94.]))
        if abs(y0-cy)>max(10.5,h*.67) or np.ptp(q[:,1])>.86*width:continue
        if np.median(mid[:,2])<nose-28.:continue
        run=np.roll(path,-np.argmin(q[:,0]))
        end=np.argmax(x[run])
        a,b=run[:end+1],np.r_[run[0],run[:end-1:-1]]
        if min(len(a),len(b))<6 or abs(len(a)-len(b))>.8*len(path):continue
        if max(np.sum(abs(np.diff(x[r]))) for r in (a,b))>1.48*width:continue
        xq=np.linspace(x0-.31*width,x0+.31*width,35)
        ua,ub=[r[x[r].argsort()] for r in (a,b)]
        delta=np.interp(xq,x[ua],y[ua])-np.interp(xq,x[ub],y[ub])
        if np.median(delta)<0:a,b=b,a;delta=-delta
        gap=float(np.median(delta))
        if gap<.26 or gap>width*.61 or np.percentile(delta,10)<.12*gap:continue
        depth=np.interp(xq,x[ua],z[ua])-np.interp(xq,x[ub],z[ub])
        if np.percentile(abs(depth),90)>max(4.9,gap*1.24):continue
        error=abs(x0-cx)+.55*abs(y0-cy)+.31*abs(width-1.85*h)+.32*np.median(abs(depth))
        candidates.append((error,a,b))
    if candidates:return min(candidates,key=lambda p:p[0])[1:]
def distances(v,t,f,top,bottom):
    from mouth import patch
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    _,rows,local,first,w=patch(v,t,f)
    record=np.full(len(v),-1,'i4');record[rows]=w
    p=v[rows[first]]
    e=edges(w[local])
    d=length(p[e[:,0]]-p[e[:,1]])
    graph=coo_matrix((np.maximum(.00001,d),e.T),shape=(len(p),)*2).tocsr()
    a,b=record[top[1:-1]],record[bottom[1:-1]]
    if min(a.min(),b.min())<0:raise ValueError('Mouth perimeter extends beyond the face.')
    du,dd=[dijkstra(graph,indices=r,directed=False,min_only=True) for r in (a,b)]
    return rows,first,w,p,graph,du,dd

def folded(v,t,f,top,bottom):
    """Locate the outward rolls when a rim sits deep behind the lips."""
    rows,first,w,p,graph,du,dd=distances(v,t,f,top,bottom)
    x,y,z=p.T
    left,right=v[top[[0,-1]],0]
    mid,h=.5*(left+right),.5*(right-left)
    inner=[]
    for arc in (top,bottom):
        a=arc[abs(v[arc,0]-mid)<h*.33]
        if not len(a):return
        inner.append(np.median(v[a],axis=0))
    closest=np.minimum(du,dd)
    select=(abs(x-mid)<h*.42)&(closest<12.)
    if not np.any(select):return
    reach=np.percentile(z[select],96.)-.5*(inner[0][2]+inner[1][2])
    if reach<4.85:return
    brim=min(1.45,h/12.)
    candidates=[]
    for sign,arc,d0,d1 in [(1,top,du,dd),(-1,bottom,dd,du)]:
        order=arc[np.argsort(v[arc,0])]
        back=np.interp(x,v[order,0],v[order,2])
        band=np.interp(x,v[order,0],v[order,1])
        ids=np.flatnonzero((d0<d1)&(d0<13.)&(abs(x-mid)<.96*h)&(z>back+.73*brim)&(abs(y-band)<8.))
        if len(ids)<15:return
        candidates.append(ids)
    up,dn=candidates
    measurements=[]
    step=np.clip(h/41.,.29,.55)
    for u in np.arange(-int(.89*h/step),int(.89*h/step)+1)*step+mid:
        i=up[abs(x[up]-u)<1.71*step]
        j=dn[abs(x[dn]-u)<1.71*step]
        if not len(i) or not len(j):continue
        dx=(x[i,None]-x[j])
        dy=(y[i,None]-y[j])
        dz=(z[i,None]-z[j])
        offset=(x[i,None]+x[j])*.5-u
        # Prefer tangent points on the facing surfaces. A weak outward
        # term distinguishes inner folds at nearly equal heights.
        slope=np.clip((.175*(12.-.5*(inner[0][1]+inner[1][1]))-2.9)/max(4.,.175*(inner[0][2]-f['nose'][2]+57.)),.04,.32)
        score=dy+7.62*(dx**2)+.86*offset**2+.46*(dz-dy*slope)**2-.026*(z[i,None]+z[j])
        a,b=np.unravel_index(np.argmin(score),score.shape)
        if abs(dx[a,b])>.48 or abs(dz[a,b])>6.:continue
        if measurements:
            ti,tj=measurements[-1]
            if x[i[a]]<=x[ti]+.045 or x[j[b]]<=x[tj]+.045:continue
        measurements.append((i[a],j[b]))
    if len(measurements)<9:return
    a,b=np.array(measurements).T
    central=abs(x[a]-mid)<h*.41
    gap=y[a]-y[b]
    if central.sum()<4 or np.ptp(x[a])<1.23*h or np.max(np.diff(x[a]))>.35*h:return
    if np.median(gap[central])<.22 or np.quantile(gap[central],.2)<.10:return False
    l=np.interp(x[a]-.75,x[a],gap)
    r=np.interp(x[a]+.75,x[a],gap)
    spikes=(gap-.5*(l+r)>.36+abs(l-r)*.28)&(gap>l)&(gap>r)
    if np.median(gap[central])>inner[0][1]-inner[1][1]-.32:return
    keep=(gap>=-.12)&~spikes
    if np.count_nonzero(abs(x[a]-x[b])<.19)>len(a)*.69:keep&=abs(x[a]-x[b])<.208
    if np.any(gap[central]<-.31) or keep[central].sum()<4 or np.ptp(x[a[keep]])<h*1.14:return
    a,b=a[keep],b[keep]
    # Refine in 3D after the fast horizontal scan. The first sample in a
    # window can be the return behind a rolled lip. Use the observed jaw
    # direction to match the *outward* contact, retaining monotone order.
    chosen=abs(x[a]-x[b])<.15
    height=y[a]-y[b]
    stable=chosen&(height>max(.3,np.median(height)*.53))
    if stable.sum()>=6 and np.std(np.diff(x[a]))>.22*np.median(np.diff(x[a])):
        tangent=np.clip(np.median((z[a[stable]]-z[b[stable]])/height[stable]),-.45,.5)
        for k in range(len(a)):
            ra,rb=a[k],b[k]
            def band(ids,seq,ref):
                mask=(abs(x[ids]-x[ref])<.26)&(abs(y[ids]-y[ref])<.24)&(abs(z[ids]-z[ref])<1.45)
                if k>0:mask&=x[ids]>x[seq[k-1]]+.016
                if k+1<len(seq):mask&=x[ids]<x[seq[k+1]]-.016
                return ids[mask]
            i,j=band(up,a,ra),band(dn,b,rb)
            if not len(i) or not len(j):continue
            dx=x[i,None]-x[j];dy=y[i,None]-y[j];dz=z[i,None]-z[j]
            cost=dx**2+1.46*(dz-dy*tangent)**2+.105*dy-.032*(z[i,None]+z[j])
            cost+=.085*((x[i,None]-x[ra])**2+(x[j]-x[rb])**2)
            cost[(dy<-.12)|(abs(dx)>.21)]=np.inf
            if not np.isfinite(cost).any():continue
            ii,jj=np.unravel_index(np.argmin(cost),cost.shape)
            # At an almost coincident pair of folds, keep the visible
            # surface instead of closing only the inside of the roll.
            ties=(cost<=cost[ii,jj]+.012)&(abs(dx)<=abs(dx[ii,jj])+.018)&(abs(x[i,None]-x[i[ii]])<.105)&(abs(x[j]-x[j[jj]])<.105)
            visible=np.where(ties,z[i,None]+z[j],-np.inf)
            ii,jj=np.unravel_index(np.argmax(visible),cost.shape)
            a[k],b[k]=i[ii],j[jj]
    # Use a common commissure at each extremity, retaining the original
    # opposing vertices and all its charts in the working set.
    a=rows[first[a]];b=rows[first[b]]
    if v[top[0],0]<v[a[0],0] and v[top[-1],0]>v[a[-1],0]:
        a=np.r_[top[0],a,top[-1]]
        b=np.r_[top[0],b,top[-1]]
    else:b[[0,-1]]=a[[0,-1]]
    return a,b
def fold_constraint(tri,pos,normal,area):
    from surface import area_vectors
    return np.any((area_vectors(pos,tri)*normal).sum(1)<.112*area)

def transport(v,t,f,plan):
    """Recover an articulatory rest by inverting a jaw swing then extending
    measured labial residuals over neighboring skin by intrinsic distance."""
    from organic import hinge
    from stability import project
    from surface import area_vectors
    top,bottom=plan['up'],plan['below']
    rows,first,w,p,graph,du,dd=distances(v,t,f,top,bottom)
    rec=np.full(len(v),-1,'i4');rec[rows]=w
    a,b=rec[top],rec[bottom]
    i=np.arange(1,len(a)-1)
    if min(a.min(),b.min())<0 or np.intersect1d(a[i],b[i]).size:
        raise ValueError('Lips have a shared inner edge.')
    plan['lower_new']=rows[np.isin(w,b[i])]
    mid=abs(p[a,0]-plan['cx'])<plan['width']*.42
    if mid.sum()<3:raise ValueError('No central mouth samples.')
    support=plan['jaw'][rows[first],None]
    pivot=np.array([0.,-12.,np.clip(f['nose'][2]-57.,-51.,-23.)])
    swing=hinge(p,pivot,.175)+[0.,0.,2.9]
    gap=p[a]-p[b]
    opening=np.median(gap[mid,1])
    amount=opening/np.maximum(2.,-np.median(swing[b[mid],1]))
    amount=float(np.clip(amount,.012,1.55))
    active=(np.minimum(du,dd)<22.)
    # A mouth already open when scanned will usually also have its chin
    # and jaw line lowered. Rotate around the condyle before fitting tissue.
    back=hinge(p-[0.,0.,2.9*amount],pivot,-.175*amount)-[0.,0.,2.9*amount]
    baseline=support*back
    share=np.array([.5,.039,.18])
    correction=np.zeros_like(p)
    correction[a[i]]=-gap[i]*share-baseline[a[i]]
    correction[b[i]]=gap[i]*(1.-share)-baseline[b[i]]
    # Lock the corners. The field should have no jump across a UV boundary.
    correction[a[[0,-1]]]=-baseline[a[[0,-1]]]
    free=np.setdiff1d(np.flatnonzero(active),np.r_[a,b])
    mat=(graph+graph.T)[free].tocsr()
    mat.data=1./np.maximum(mat.data,.087)**1.32
    scale=1./np.maximum(mat.sum(1).A1,.012)
    for _ in range(88):
        correction[free]=.24*correction[free]+.743*(mat@correction)*scale[:,None]
    # Preserve signed area around both lips, the nostrils and the chin.
    triangles=rec[t]
    triangles=triangles[(triangles>=0).all(1)]
    triangles=triangles[active[triangles].any(1)]
    normals=area_vectors(p,triangles)
    mag=length(normals)
    valid=mag>1.e-7
    move=(baseline+correction)
    mobile=active.astype(float);mobile[np.r_[a,b]]=0.
    closed=p+move
    tri=triangles[valid]
    signed=normals[valid]/mag[valid,None]
    area=mag[valid]
    flipped=project(closed,tri,signed,area,mobile,70)
    if flipped or fold_constraint(tri,closed,signed,area):
        # At a sculpted return three adjacent samples may pin a whole
        # triangle. Give each *pair* one shared degree of freedom, so any
        # area correction preserves contact on both sides of the mouth.
        twin=np.arange(len(p),dtype='i4')
        twin[b[i]]=a[i]
        mass=mobile.copy()
        mass[a[i]]=.34
        project(closed,twin[tri],signed,area,mass,80)
        closed[b[i]]=closed[a[i]]
    change=closed-p
    if not np.isfinite(change).all() or length(change).max()>29.:
        raise ValueError('The mouth perimeter is too far apart for a safe closure.')
    delta=np.zeros_like(v);delta[rows]=change[w]
    plan['rest_delta']=delta
    plan['source_view']=v
    plan['rest_dose']=amount
    plan['meta'].update(initial_gap=float(opening),jaw_at_rest=amount,closure_projection=int(flipped),
                        maximum_contact_error=float(length(closed[a]-closed[b]).max()))
    return plan

def fit(v,t,s,f):
    from mouth import jaw_support
    pair=perimeter(v,t,f)
    if pair is None:return
    top,bottom=pair
    try:fold=folded(v,t,f,top,bottom)
    except ValueError:return
    if fold is False:return
    if fold:top,bottom=fold
    elif s is not None:
        # The end of a mouth bag may itself be open several units
        # behind an entirely closed lip. Test projected skin coverage
        # over the proposed aperture before accepting its perimeter.
        x0,x1=v[top[[0,-1]],0]
        sx=.5*(x0+x1)+np.linspace(-.29,.29,41)*(x1-x0)
        def sample_arc(arc):
            r=arc[np.argsort(v[arc,0])]
            return np.array([np.interp(sx,v[r,0],v[r,k]) for k in [1,2]])
        y,z=.5*(sample_arc(top)+sample_arc(bottom))
        if np.mean(s.sample(sx,y)>z+1.07)>.56:return
    cx=.5*(v[top[0],0]+v[top[-1],0])
    width=.5*(v[top[-1],0]-v[top[0],0])
    original=len(v)
    a=b=np.array([],int);ratio=np.empty((0,1))
    if len(top)!=len(bottom) or not fold and np.max(abs(v[top,0]-v[bottom,0]))>width*.105:
        from rim_sampling import conform
        try:v,t,top,bottom,a,b,ratio=conform(v,t,top,bottom)
        except ValueError:return
    side=v[top]-v[bottom]
    if np.percentile(abs(side[:,0]),95.)>width*.15:return
    up=v[top]
    mid=abs(up[:,0]-cx)<width*.37
    if mid.sum()<3 or np.median(side[mid,1])<.20:return
    # The original dark band is not the new neutral contact line.
    from scipy.ndimage import gaussian_filter1d
    order=up[:,0].argsort()
    y0=float(np.median(up[mid,1]))
    h=width*1.065
    grid=np.linspace(cx-h,cx+h,129)
    path=np.column_stack((grid,gaussian_filter1d(np.interp(grid,up[order,0],up[order,1]),3.8)))
    local=dict(f,mouth=[float(cx),y0,float(h)],curve=path)
    plan=dict(v=v,tri=t,up=top,below=bottom,lower_new=np.array([],int),preserve_surface=True,
              source_a=a,source_b=b,ratio=ratio,resampled=bool(len(a)),
              meta=dict(route='Open lip folds' if fold else 'Open lip boundary',original_rows=original,
                        added_rows=len(a),stations=len(top),opening='Original opposing lip surfaces'))
    try:transport(v,t,local,jaw_support(v,t,local,plan))
    except ValueError:return
    plan['lip_guide']=local
    return plan

def rebase(fields,key,split,axes):
    """Each end of the jaw slider is reachable from the original model.
    Mouth rest carries the remaining correction when blending open and close."""
    from solve import add
    delta=split['rest_delta']
    ids=np.flatnonzero(length(delta)>1.e-7)
    for channel in ('jawOpen','mouthClose','mouthRest'):
        add(fields,channel,key,len(delta),ids,delta[ids]@axes,combine=True)
