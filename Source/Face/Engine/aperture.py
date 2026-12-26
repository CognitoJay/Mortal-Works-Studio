"""Use existing apertures when available. Keep the original jaw key and its clips."""
import numpy as np
from scipy.spatial import cKDTree
from surface import length,triangles,ramp
from solve import add
from mouth import jaw_support
from export_face import target_names

def known_lining(a,main,parts,frame,original,ref):
    if not ref or 'POSITION' not in ref:return
    main_ref=a.array(ref['POSITION'])
    q=frame.local(main.xyz)
    movement=main_ref@np.linalg.inv(main.local_axes(frame))
    # Match both neutral position and open position. Matching only in rest
    # space collapses the two sides of an authored seam to the same vertex.
    search=None
    for p in parts:
        if p.mi!=main.mi or p.pi==main.pi or len(p.xyz)%3 or not 12<=len(p.xyz)<=6144:continue
        idx=original.get('jawOpen',{}).get(p.key)
        if not idx:continue
        count=len(p.xyz)//3
        v=frame.local(p.xyz)
        if np.max(length(v[:count]-v[count:2*count]))>.10:continue
        if np.ptp(v[:count,0])<5.:continue
        motion=a.array(idx['POSITION'])@np.linalg.inv(p.local_axes(frame))
        if length(motion[:count]-motion[count:2*count]).max()<.8:continue
        if search is None:
            referenced=np.unique(main.tri)
            search=cKDTree(np.column_stack((q[referenced],movement[referenced])))
        distance,rows=search.query(np.column_stack((v,motion))[:count*2])
        if distance.max()>.19:continue
        top,bottom=referenced[rows].reshape(2,count)
        # Shared corners are the lip commissures, and never travel apart.
        if top[0]==bottom[0] and top[-1]==bottom[-1]:
            same=(top[1:-1]==bottom[1:-1])
            for t in np.flatnonzero(same)+1:
                options=referenced[length(q[referenced]-q[top[t]])<.0001]
                if len(options)>1:bottom[t]=next(n for n in options if n!=top[t])
        if len(np.intersect1d(top[1:-1],bottom[1:-1])):continue
        if not (q[top[0],0]<q[top[-1],0]):top=top[::-1];bottom=bottom[::-1]
        # Include every referenced copy at UV and shading seams.
        samples=np.column_stack((q[bottom[1:-1]],movement[bottom[1:-1]]))
        replicas=search.query_ball_point(samples,.0004)
        lower=np.setdiff1d(referenced[np.unique(np.concatenate(replicas))],top)
        return p.pi,top.copy(),bottom.copy(),lower

def restore(v,tri,f,descriptor):
    pi,upper,lower,lower_new=descriptor
    record=dict(v=v,tri=tri,up=upper,below=lower,lower_new=lower_new,replace_lining=pi,
                source_a=np.zeros(0,'i4'),source_b=np.zeros(0,'i4'),ratio=np.zeros((0,1)),
                meta=dict(route='Existing lip seam with renewed jaw motion',stations=len(upper),original_rows=len(v),
                          added_rows=0,opening='Original boundary rows'))
    return jaw_support(v,tri,f,record)

def darken(a,key,name='Recessed mouth'):
    p=a.primitive(*key)
    materials=a.doc.setdefault('materials',[])
    mat=dict(name='MW • '+name,doubleSided=True,pbrMetallicRoughness=dict(
        baseColorFactor=[.014,.0014,.0028,1.],metallicFactor=0.,roughnessFactor=1.))
    materials.append(mat)
    p['material']=len(materials)-1
    for label in list(p['attributes']):
        if label.startswith('COLOR_'):del p['attributes'][label]

def recess(fields,key,v,axes,ids,amount=15.5):
    """A completely enclosed earlier mouth bag otherwise clips the new tongue."""
    ids=np.unique(ids)
    if not len(ids):return
    for name,refs in list(fields.items()):
        if key not in refs:continue
        field=refs[key]
        if not hasattr(field,'rows'):continue
        keep=~np.isin(field.rows,ids)
        field.rows=field.rows[keep]
        field.values=field.values[keep]
    delta=np.broadcast_to([0.,0.,-amount],(len(ids),3))
    add(fields,'jawOpen',key,len(v),ids,delta@axes,combine=True)
    # During F/V the lower lip retreats while the jaw barely opens.
    # Keep an older enclosed mouth bag behind the inward turn, too.
    if key in fields.get('lipBite',{}):
        add(fields,'lipBite',key,len(v),ids,(delta@axes)*.33,combine=True)

def cavity_rows(v,t,f):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from surface import welded
    mx,my,half=f['mouth']
    x,y,z=v.T
    mask=(abs(x-mx)<max(30.,half*2.25))&(abs(y-my)<19.5)&(z>f['nose'][2]-54.)
    inside=mask[t].all(1)
    ids,sub=np.unique(t[inside],return_inverse=True)
    if len(ids)<90:return []
    first,w=welded(v[ids],.0001)
    mesh=w[sub.reshape(-1,3)]
    net=coo_matrix((np.ones(mesh.size,'u1'),(mesh.ravel(),mesh[:,[1,2,0]].ravel())),shape=(len(first),)*2)
    labels=connected_components(net,directed=False)[1][w]
    excluded=set(labels[np.isin(ids,t[~inside&mask[t].any(1)].ravel())])
    groups=[]
    for k in np.flatnonzero(np.bincount(labels)>70):
        if k in excluded:continue
        group=ids[labels==k]
        q=v[group]
        lo=q.min(0);hi=q.max(0)
        center=.5*(hi+lo)
        width,height,depth=hi-lo
        if (half*1.3<width<half*3.7 and 7.<height<32. and depth>4. and abs(center[1]-my)<6.
            and abs(center[0]-mx)<4. and hi[2]<f['nose'][2]-7 and lo[1]<my-3. and hi[1]>my+3.):
            groups.append(group)
    return np.unique(np.concatenate(groups)).astype('i4') if groups else []


def authored(v,t,f,delta,extend=True):
    """Recover opposing contact regions from the artist's own phoneme.

    The inside of a lip often doubles back on itself. Screen-space proximity
    alone also matches teeth and the philtrum. Require proximity in 3-D,
    opposite travel in the source key, and continuity across the middle.
    """
    if len(v)!=len(delta):return
    mx,my,half=f['mouth']
    trace=np.asarray(f['curve'])
    x,y,z=v.T
    h=y-np.interp(x,trace[:,0],trace[:,1])
    zone=(abs(x-mx)<half*1.24)&(abs(h)<6.8)&(z>f['nose'][2]-32.)
    zone &= np.bincount(t.ravel(),minlength=len(v))>0
    if zone.sum()<16:return
    center=zone&(abs(x-mx)<half*.5)&(abs(h)<4.)
    if center.sum()<4:return
    depth=np.percentile(z[center],93.)
    zone&=z>=depth-9.3
    opening=-delta[:,1]
    depth_mask=zone&center
    if not depth_mask.any():return
    peak=float(np.percentile(opening[depth_mask],95.))
    if not 1.4<peak<21:return
    high=np.flatnonzero(zone&(opening<peak*.28))
    low=np.flatnonzero(zone&(opening>peak*.54))
    if min(len(high),len(low))<4:return
    dist,map_=cKDTree(v[high]).query(v[low])
    threshold=np.clip(np.percentile(dist,4.)+.16,.20,1.58)
    possible=np.flatnonzero((dist<threshold)&(v[high[map_],1]>v[low,1]-.56))
    if len(possible)<4:return
    # Isolate one pair per station along the lip to avoid dense UV borders.
    station=np.rint((x[low[possible]]-mx)/max(.58,half/21.)).astype(int)
    pairs=[]
    for n in np.unique(station):
        choices=possible[station==n]
        a0=choices[np.argmax(z[low[choices]]*.85-dist[choices]*1.31-.45*abs(h[low[choices]]))]
        pairs.append((high[map_[a0]],low[a0]))
    top,bot=np.array(pairs).T
    if len(top)<5 or np.ptp(x[bot])<half*.87 or min(mx-x[bot].min(),x[bot].max()-mx)<half*.36:return
    side=ramp(opening/peak,.035,.82)
    side=np.maximum(side,ramp(-h,2.4,6.2)*ramp(opening/peak,.1,.32))
    gain=float(np.clip(8.6/peak,1.,2.35)) if extend else 1.
    gain=min(gain,19.6/max(1e-4,length(delta).max()))
    if gain<.97:return
    result=dict(up=top,below=bot,lip_side=side,jaw=np.clip(opening/peak,0,1),jaw_motion=delta*gain,
                cx=mx,width=half,authored=True,
                meta=dict(route='Authored aperture with measured lip contact',stations=len(bot),gain=gain,
                          median_gap=float(np.median(length(v[top]-v[bot]))),opening_at_full=float(peak*gain)))
    # Shallow authored vowels can rotate the chin independently, leaving the
    # labiomental fold stationary. Amplifying those deltas buckles the lip.
    # Instead diffuse over the two sides of the artist's actual aperture.
    if gain>1.04:
        result['lower_new']=np.flatnonzero(opening>peak*.42)
        try:
            jaw_support(v,t,f,result)
            result.pop('jaw_motion')
            result['meta'].update(route='Authored aperture with distributed jaw motion',
                                  source_opening=peak)
            result['meta'].pop('opening_at_full')
            result['meta'].pop('gain')
        except ValueError:pass
    return result

def original_interior(a,parts,main,frame,f,plan,fields):
    """Recover an authored upper dental row sharing a material with a mouth bag."""
    from dentition import isolate
    for p in parts:
        if p.mi!=main.mi or p.pi==main.pi or len(p.xyz)>105000:continue
        q=frame.local(p.xyz)
        ids=cavity_rows(q,p.tri,f)
        if len(ids)<60:continue
        teeth=isolate(a,p.key,q,p.tri,f)
        if not teeth:continue
        if np.isin(teeth['triangles'].ravel(),ids).all():darken(a,p.key)
        recess(fields,p.key,q,p.local_axes(frame),ids)
        plan['incisors']=q[teeth['rows']]
        return dict(count=teeth['count'],mesh=p.mi,primitive=teeth['primitive'],cavity_rows=len(ids))
