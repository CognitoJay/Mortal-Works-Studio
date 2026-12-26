"""Additional hand controls where individual contours do not survive mesh reduction.

Wrist-distance persistence identifies the thumb away from the fingers. A welded
fan gets a single linked curl instead of independent pivots across the same skin.
"""
import numpy as np
from scipy.sparse.csgraph import dijkstra
from anatomy04 import length, unit, smooth

def tips(graph,field):
    # Join neighbouring high regions in descending surface distance. A peak
    # persists to the distance at which it first joins another distal region.
    parent=np.arange(len(field))
    visited=np.zeros(len(field),bool)
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    out=[]
    for i in np.argsort(-field,kind='stable'):
        if field[i]<.025:break
        visited[i]=True
        for j in graph.indices[graph.indptr[i]:graph.indptr[i+1]]:
            if not visited[j]:continue
            a,b=root(i),root(j)
            if a==b:continue
            if field[a]<field[b]:a,b=b,a
            parent[b]=a
            if field[b]-field[i]>.005:out.append((b,field[b]-field[i]))
    a=field.argmax()
    return [(a,field[a]-.025)]+sorted(out,key=lambda r:-r[1])

def trace(g,side,sign,p,graph,field,rows,wrist,axis,note):
    if len(p)<175 or field.max()>.204:return False
    peaks=[(i,h) for i,h in tips(graph,field) if field[i]>.058 and h>.008 and
           .039<length(p[i]-wrist)<.156 and (p[i]-wrist)@axis>.013]
    if not 2<=len(peaks)<=5:return False
    ids=np.array([i for i,h in peaks])
    pt=p[ids];radius=length(pt-wrist)
    gaps=length(pt[:,None]-pt[None,:])
    np.fill_diagonal(gaps,np.inf)
    # Thumb should emerge earlier than the long fingers and sit away from them.
    k=np.argmin(radius-.48*gaps.min(1))
    fingers=[i for i in range(len(ids)) if i!=k]
    if peaks[k][1]<.014 or gaps[k].min()<.022 or radius[k]>.94*radius[fingers].max():return False
    if np.ptp(radius[fingers])>.044 or min(radius[fingers])<.068:return False
    front=unit(pt[fingers].mean(0)-wrist)
    across=pt[k]-wrist
    across=across-front*(across@front)
    if not .017<length(across)<.104:return False
    across=unit(across)
    if front@axis<.43:return False
    # Near-contact fingers can make a tiny local maximum without having a
    # shaft. Require persistent, separated tips for a full independent hand.
    thresholds={4:(.017,.017),5:(.011,.008)}
    distinct=False
    if len(ids) in thresholds:
        minimum,spacing=thresholds[len(ids)]
        distinct=min(h for _,h in peaks)>minimum and gaps.min()>spacing
        along=pt[fingers]@across
        if len(fingers)>1 and np.diff(np.sort(along)).min()<.005:distinct=False
    if distinct:
        entries=['thumb','index','middle']+(['ring'] if len(ids)==5 else [])+['pinky']
        order=[k,*sorted(fingers,key=lambda i:-pt[i]@across)]
        seeds=ids[order]
    else:
        entries=['thumb','grasp']
        seeds=ids[[k,*fingers]]
    # A surface Voronoi map separates even a turned-in thumb. Compensate
    # for unequal lengths before computing the web so it remains on the palm.
    dist=dijkstra(graph,directed=True,indices=seeds)
    reachable=(field>0.)&np.isfinite(dist).all(axis=0)
    if not np.all(reachable[seeds]):return False
    dist=np.minimum(dist,1.)-.76*field[seeds,None]
    if not distinct:
        dist=np.stack([dist[0],dist[1:].min(0)])
    base=dist.min(0)
    conf=smooth(1.-(dist-base)/.013)
    conf[:,~reachable]=0.
    conf/=np.maximum(conf.sum(0),1.)
    paths=[]
    for i,name in enumerate(entries):
        direction=front if name=='grasp' else unit(p[seeds[i]]-wrist)
        remote=(p-wrist)@direction
        member=(conf[i]>.7)&(remote>.018)
        if member.sum()<15:return False
        extent=np.quantile(remote[member],.985)
        if not .033<extent<.155:return False
        if name=='grasp':
            # Use the palm centre, not the longest digit, for a joint shared
            # by a group. Keep the flexion axis consistent across its width.
            distal=member&(remote>.66*extent)
            if distal.sum()<12:return False
            direction=unit(np.median(p[distal],axis=0)-wrist)
            remote=(p-wrist)@direction
            extent=np.quantile(remote[member],.985)
        origin=.36 if name=='thumb' else .53
        if distinct:
            width=min(.046,max(.024,.82*peaks[order[i]][1]))
            origin=max(origin,1.-width/extent-.044)
            if name=='thumb':origin=min(.48,origin)
        fractions=origin+(1.-origin)*np.array([0.,.45,.75,.975])
        joints=[]
        for f in fractions:
            where=remote-f*extent
            cand=member&(np.abs(where)<.0075)
            c=wrist+direction*f*extent
            if cand.sum()>=5 and name!='grasp':
                mid=np.quantile(p[cand],[.08,.92],axis=0).mean(0)
                c+=.77*(mid-c-direction*((mid-c)@direction))
            joints.append(c)
        joints=np.array(joints)
        if length(np.diff(joints,axis=0)).min()<.0029:return False
        paths.append((name,joints,remote,extent,origin))
    ownership={}
    for i,(name,points,remote,extent,origin) in enumerate(paths):
        prev='hand.'+side
        for j,c in enumerate(points[:3]):
            role=name+str(j+1)+'.'+side
            points[j]=g.record(role,prev,c,'Persistent digital branch' if name!='grasp' else 'Continuous finger surface')
            prev=role
        start,mid,last=((points[:3]-wrist)@unit(points[-1]-wrist))
        span=np.clip((extent-start)*.26,.006,.016)
        root=conf[i]*smooth((remote-start+span)/(2*span))
        m=smooth((remote-mid+span)/(2*span))
        d=smooth((remote-last+span)/(2*span))
        ownership[name]=np.stack([root*(1.-m),root*m*(1.-d),root*m*d],axis=1)
        g.digit_samples[name+'.'+side]=dict(tip=g.origin+points[-1]*g.height,ids=rows[root>.35])
    if not hasattr(g,'reduced_hands'):g.reduced_hands={}
    g.reduced_hands[side]=(rows,ownership)
    note.update(method='Wrist distance persistence',detected=len(entries),tip_count=len(seeds),
                digit_paths={name:c.tolist() for name,c,*_ in paths})
    note['status']='Separate digit chains' if distinct else 'Thumb and grouped finger curl'
    g.issues.pop('digits.'+side,None)
    if not distinct:
        g.notes['digits.'+side]='Fingers share a curl. Verify the thumb and grip on fused surfaces.'
    elif len(entries)!=5:g.notes['digits.'+side]='Four persistent digits. Check finger labels before retargeting.'
    return True

def attach(g,names,cols,side):
    rows,group=g.reduced_hands[side]
    hand=cols[names.index('hand.'+side)]
    subtotal=np.zeros(len(rows),'f4')
    mass=hand[rows].copy()
    for name,tracks in group.items():
        for j,share in enumerate(tracks.T):
            col=np.zeros(len(hand),'f4')
            col[rows]=share*mass
            subtotal+=share
            cols[names.index(name+str(j+1)+'.'+side)]=col
    hand[rows]=mass*np.maximum(0.,1.-subtotal)
