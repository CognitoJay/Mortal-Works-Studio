"""Inventory separate teeth, tongues and inner lip meshes in the fitted frame.

A group of crowns is a rigid arch. A tongue has one continuous root and
an independent tip. A seam-matched inner lip follows the skin at both edges.
"""
from dataclasses import dataclass
from collections import defaultdict
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from surface import welded,length,ramp,smooth
from organic import hinge
from solve import Field,add

@dataclass
class Piece:
    part:object
    role:str
    rows:np.ndarray
    points:np.ndarray
    axes:np.ndarray
    reason:str

def groups(v,t):
    first,w=welded(v,.0001)
    tri=w[t]
    graph=coo_matrix((np.ones(tri.size,'u1'),(tri.ravel(),tri[:,[1,2,0]].ravel())),shape=(len(first),)*2)
    labels=connected_components(graph,directed=False)[1][w]
    order=np.argsort(labels,kind='stable')
    sizes=np.bincount(labels)
    for start,size in zip(np.cumsum(sizes)-sizes,sizes):
        if size>=6:yield order[start:start+size]

def inspect(parts,main,frame,plan,v,known=None):
    found=defaultdict(list)
    up,dn=plan['up'],plan['below']
    cx=plan['cx'];h=plan['width']
    upper=v[up];lower=v[dn]
    mid=abs(upper[:,0]-cx)<h*.36
    if mid.sum()<2:return {}
    _,cy,cz=np.median(upper[mid],axis=0)
    floor=np.median(lower[mid,1])
    unit=float(np.clip(h/12.5,.72,1.5))
    for part in parts:
        if (part is main or known==part.key or len(part.xyz)<8 or len(part.xyz)>180000):continue
        label=part.label.lower()
        teeth=any(k in label for k in ('tooth','teeth','dental','incisor','gums','dentur'))
        tongue=any(k in label for k in ('tongue','lingual','langue','lengua'))
        named=teeth or tongue
        if not named and (len(part.xyz)>65000 or any(k in label for k in
                     ('brow','lash','beard','tusk','fang','lens','hair','glasses','eyelid','earring'))):continue
        q=frame.local(part.xyz)
        x,y,z=q.T
        inside=(abs(x-cx)<2.23*h)&(y<=cy+11.*unit)&(y>=floor-14.*unit)&(z>cz-3.68*h)&(z<cz+1.88*unit)
        if np.mean(inside)<(.66 if named else .97):continue
        axes=part.local_axes(frame)
        rows=np.arange(len(q))
        def accept(role,ids,reason):
            r=np.sort(ids)
            found[role].append(Piece(part,role,r,q[r],axes,reason))
        def spread(ids):
            return .5*(q[ids].max(0)+q[ids].min(0)),np.ptp(q[ids],0)
        # Separate interiors can have their own material yet share both
        # lip boundaries. Guard against treating a mouth bag as a tongue.
        if len(q)>23 and not named:
            tree=cKDTree(q)
            held=[np.mean(tree.query(rail)[0]<.06) for rail in [upper,lower]]
            pair_score=min(held)
            if pair_score<=.51 and len(q)<8000 and np.ptp(q[:,0])>1.26*h and np.ptp(q[:,2])>.35*h:
                close=cKDTree(v).query(q)[0]<.022
                if close.sum()>=12 and close.mean()>.1 and np.ptp(q[close,0])>1.13*h:pair_score=1.
            if pair_score>.51:
                accept('lining',rows,'Matching lip edges')
                continue
        if tongue and not teeth:
            accept('tongue',rows,'Name and location')
            continue
        if teeth and not tongue:
            if any(k in label for k in ('upper','maxilla','topteeth','teeth_up')):
                accept('upper',rows,'Name and location')
                continue
            if any(k in label for k in ('lower','mandib','bottomteeth','teeth_low')):
                accept('lower',rows,'Name and location')
                continue
        crowns=defaultdict(list)
        blades=[]
        for ids in groups(q,part.tri):
            center,(w,height,depth)=spread(ids)
            a,b,c=center
            if abs(a-cx)>h*1.62 or b>cy+7.2*unit or b<floor-9.4*unit:continue
            if c>cz+.3*unit or c<cz-2.33*h:continue
            small=(.65*unit<w<8.8*unit and 1.18*unit<height<11.5*unit and .42*unit<depth<10.*unit)
            wide=(w>h*.7 and depth>.32*h and height<12.8*unit)
            if small or teeth and wide and not tongue:
                crowns['upper' if b>cy-1.62*unit else 'lower'].append(ids)
            elif (len(ids)>50 and abs(a-cx)<.42*h and
                  .49*h<w<1.77*h and .45*h<depth<2.45*h and
                  .89*unit<height<10.4*unit and b<cy-.6*unit and
                  cz-1.5*h<q[ids,2].max()<cz-1.43*unit):
                blades.append(ids)
        for role,pieces in crowns.items():
            ids=np.concatenate(pieces)
            if not teeth:
                centers=np.array([q[group].mean(0) for group in pieces])
                if len(pieces)<4 or len(pieces)>24 or np.ptp(centers[:,1])>5.8*unit:continue
                if min(cx-centers[:,0].min(),centers[:,0].max()-cx)<.39*h:continue
                if not np.any(abs(centers[:,0]-cx)<.34*h):continue
            accept(role,ids,'Dental islands' if not teeth else 'Dental name and height')
        for ids in blades:
            if len(ids)<len(q)*.71 and not (crowns or tongue):continue
            accept('tongue',ids,'Lingual surface behind the lip')
    # Single isolated fangs and other lateral hardware should not
    # suppress a full central incisor group.
    for role in ('upper','lower'):
        if role not in found:continue
        points=np.vstack([piece.points for piece in found[role]])
        if np.ptp(points[:,0])<.57*h or not np.any(abs(points[:,0]-cx)<.31*h):
            del found[role]
    if 'upper' in found:plan['incisors']=np.vstack([row.points for row in found['upper']])
    return dict(found)

def inventory(supply):
    return [dict(mesh=p.part.mi,primitive=p.part.pi,role=role,rows=len(p.rows),evidence=p.reason)
            for role,parts in supply.items() for p in parts]

def add_motion(fields,piece,motion,rest=None):
    for name,d in motion.items():
        add(fields,name,piece.part.key,len(piece.part.xyz),piece.rows,d@piece.axes,combine=True)
    if rest is not None:
        for name in ('jawOpen','mouthClose','mouthRest'):
            add(fields,name,piece.part.key,len(piece.part.xyz),piece.rows,rest@piece.axes,combine=True)

def dose_for_arch(plan,scale,pivot):
    dose=plan.get('rest_dose',0.)
    if not dose or 'lower' not in plan['supply']:return dose
    top=plan['incisors']
    bottom=np.vstack([piece.points for piece in plan['supply']['lower']])
    limit=max(3.8*scale,.28*plan['width'])
    top=top[abs(top[:,0]-plan['cx'])<limit]
    bottom=bottom[abs(bottom[:,0]-plan['cx'])<limit]
    if len(top)<3 or len(bottom)<3:return dose
    edge=bottom[bottom[:,1]>np.percentile(bottom[:,1],90.)]
    if not len(edge):return dose
    # Some sculpts part the lips over closed teeth. Avoid pushing the
    # mandibular crowns up through already aligned upper incisors.
    gap=top[:,1].min()-edge[:,1].max()-.245*scale
    motion=-np.median(hinge(edge,pivot,.175)[:,1])
    return float(np.clip(gap/max(2.,motion),0.,dose*1.17))

def close_hinge(q,pivot,dose):
    if dose is None:return q.copy()
    c=1.+np.asarray(dose)*(np.cos(.175)-1.)
    s=np.asarray(dose)*np.sin(.175)
    y=q[:,1]-pivot[1];z=q[:,2]-pivot[2]-2.9*dose
    out=q.copy()
    out[:,1]=pivot[1]+(c*y+s*z)/(c*c+s*s)
    out[:,2]=pivot[2]+(-s*y+c*z)/(c*c+s*s)
    return out

def bind_supplied(fields,plan,pivot,scale,adjustment,template,motions):
    """Use rigid jaw motion for lower teeth, a deformed blade for an
    existing tongue, oriented in the local space of its original mesh."""
    supply=plan['supply']
    initial=dose_for_arch(plan,scale,pivot)
    for piece in supply.get('lower',[]):
        q=piece.points
        neutral=close_hinge(q,pivot,initial)
        jaw=hinge(neutral,pivot,.175)+[0.,0.,2.9]
        motion=dict(jawOpen=jaw,lipsWhistle=jaw*adjustment['OO'],lipsRound=jaw*adjustment['OH'],tongueOut=jaw*.22)
        for k,d in [('jawForward',[0.,-.48,3.65]),('jawLeft',[3.29,-.61,0.]),('jawRight',[-3.29,-.61,0.])]:
            motion[k]=np.broadcast_to(d,q.shape)
        add_motion(fields,piece,motion,neutral-q if initial else None)
    if not supply.get('tongue'):return initial
    # Map each supplied point into the template by position relative to
    # the root and tip. Preserve transverse and longitudinal order.
    def normalized(q):
        low=q.min(0);high=q.max(0)
        return (q-low)/np.maximum(.1,high-low)
    values=np.vstack([piece.points for piece in supply['tongue']])
    neutral=values.copy()
    for _ in range(4):
        u=normalized(neutral)[:,2]
        edge=smooth(.039+1.02*u)
        neutral=close_hinge(values,pivot,initial*(.78-.27*edge))
    coords=normalized(neutral)
    template_coords=normalized(template)
    metric=np.array([.71,.47,2.48])
    d,idx=cKDTree(template_coords*metric).query(coords*metric,k=6)
    weight=1./np.maximum(d,.001)**2
    weight/=weight.sum(1,keepdims=True)
    motion={k:np.sum(weight[:,:,None]*delta[idx],axis=1) for k,delta in motions.items()}
    # Re-register the tongue tip to this mouth rather than inheriting a
    # shorter or longer tongue's reach. Preserve the contact under TH.
    expect=template+motions['jawOpen']*.52+motions['tongueOut']*.68+motions['tongueTipUp']*.28
    predicted=neutral+motion['jawOpen']*.52+motion['tongueOut']*.68+motion['tongueTipUp']*.28
    def tip(p):
        front=p[:,2].max()
        return np.array([0.,p[p[:,2]>front-3.1,1].max(),front])
    delta=np.clip(tip(expect)-tip(predicted),[-1.,-5.,-8.],[1.,5.,10.])
    motion['tongueOut']+=smooth((coords[:,2:3]-.16)/.75)*delta/.68
    start=0
    for p in supply['tongue']:
        target=slice(start,start+len(p.rows))
        part={k:d[target] for k,d in motion.items()}
        add_motion(fields,p,part,neutral[target]-values[target] if initial else None)
        start+=len(p.rows)
    return initial

def attach_subset(a,fields,key,v,axes,split,xyz,tri,color,anchor,lower_start,tongue_start,
                  pivot,scale,adjustment,motions):
    from attachments import attach
    supply=split['supply']
    # An existing upper arch has already been omitted from the template.
    take=np.ones(len(xyz),bool)
    if 'lower' in supply:take[lower_start:tongue_start]=False
    if 'tongue' in supply:take[tongue_start:]=False
    start=int(take[:tongue_start].sum())
    result=dict(generated_teeth=(int(lower_start>0)+int('lower' not in supply))*8,
                tongue_rows=int(take[tongue_start:].sum()),lower_start=lower_start,tongue_start=start)
    tongue_motion={k:value[tongue_start:] for k,value in motions.items()}
    result['original_jaw_dose']=bind_supplied(fields,split,pivot,scale,adjustment,xyz[tongue_start:],tongue_motion)
    if not take.any():return result
    rows=np.flatnonzero(take)
    t=np.asarray(tri)
    faces=np.searchsorted(rows,t[take[t].all(1)])
    points=xyz[rows].copy()
    base_motion={k:value[rows].copy() for k,value in motions.items()}
    if 'rest_dose' in split:
        shift=base_motion['jawOpen']*split['rest_dose']
        points+=shift
        for k in ('jawOpen','mouthClose','mouthRest'):
            base_motion[k]=base_motion.get(k,0.)-shift
    owner=attach(a,key,split.get('source_view',v),axes,'Dental arch and tongue',points,faces,np.asarray(color)[rows],.67,
                 inherit=np.full(len(rows),anchor,'i4'))
    result.update(mesh=owner[0],primitive=owner[1])
    ids=np.arange(len(rows))
    for k,d in base_motion.items():add(fields,k,owner,len(rows),ids,d@axes,combine=True)
    return result
def use_lining(plan,axes):
    """Reuse a source inner wall when its boundary is stitched to this mouth.

    Extend the *actual skin movements* to the interior with a sparse harmonic
    solve. No assumptions about row count, vertex ordering, UVs or material.
    """
    from surface import edges
    from scipy.sparse import diags
    from scipy.sparse.linalg import splu
    if 'replace_lining' in plan:return False
    for wall in plan.get('supply',{}).get('lining',[]):
        q=wall.points
        if not 10<len(q)<=24000:continue
        tri=wall.part.tri
        v=plan['v'];up=plan['up'];lo=plan['below']
        e,c=np.unique(np.sort(tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0,return_counts=True)
        rim=np.unique(e[c==1])
        if len(rim)<12:continue
        # The exact wall junction may be a little behind the detected roll.
        # Gather all nearby skin vertices to avoid leaving a split at a UV.
        indices=np.unique(plan['tri'])
        x,y,z=v[indices].T
        near=(abs(x-plan['cx'])<plan['width']*1.25)&(abs(y-np.median(v[up,1]))<20.)&(abs(z-np.median(v[up,2]))<18.)
        region=indices[near]
        if len(region)<9:continue
        distance,match=cKDTree(v[region]).query(q[rim])
        vertices=rim[distance<.026]
        sources=region[match[distance<.026]]
        if len(vertices)<10 or np.ptp(q[vertices,0])<1.13*plan['width']:continue
        # Open and closed charts are independent vertices. With coincident
        # coordinates, infer the opposing sides from near-edge neighbors.
        at,bottom=cKDTree(v[lo]).query(q[vertices])
        bt,top=cKDTree(v[up]).query(q[vertices])
        pairs=(at<.026)&(bt<.026)&(lo[bottom]!=up[top])
        if pairs.any():
            links=coo_matrix((np.ones(len(e)),e.T),shape=(len(q),)*2).tocsr()
            links=links+links.T
            _,ident=welded(q[vertices],.002)
            # Resolve the two coincident rims as continuous paths. At a
            # curved corner a single interior neighbour can be higher than
            # the opposite lip. A pointwise vote then stitches the upper
            # wall to the jaw and creates a long spike when the mouth opens.
            # Exclude shared corners and open vertices. They already have
            # an unambiguous nearest lip and must never join both paths.
            boundary=e[c==1]
            along=boundary[np.isin(boundary,vertices[pairs]).all(axis=1)]
            graph=coo_matrix((np.ones(len(along)),along.T),shape=(len(q),)*2).tocsr()
            labels=connected_components(graph,directed=False)[1][vertices]
            votes=defaultdict(list)
            candidates=[]
            for tag in np.unique(ident[pairs]):
                group=np.flatnonzero(ident==tag)
                if len(group)!=2:continue
                nearby=[np.setdiff1d(links.getrow(k).indices,vertices) for k in vertices[group]]
                heights=[(q[ix,1].mean()-q[k,1]) if len(ix) else 0. for k,ix in zip(vertices[group],nearby)]
                i,j=group
                # Vote consistently for a pair of connected boundary strips.
                if labels[i]>labels[j]:i,j=j,i;heights=heights[::-1]
                key=(int(labels[i]),int(labels[j]))
                delta=heights[1]-heights[0]
                candidates.append((key,i,j,delta))
                if key[0]!=key[1]:votes[key].append(delta)
            corrected=0
            for key,i,j,local in candidates:
                evidence=votes[key]
                trend=float(np.median(evidence)) if len(evidence)>=3 else local
                if abs(trend)<1.e-7:trend=local
                if trend*local<0:corrected+=1
                a,b=(i,j) if trend>=0 else (j,i)
                if plan['meta']['route']=='Existing folded lips':a,b=b,a
                sources[a]=lo[bottom[a]];sources[b]=up[top[b]]
            plan['meta']['lining_consistent_pairs']=corrected
        interior=np.setdiff1d(np.arange(len(q)),vertices)
        length0=length(q[e[:,0]]-q[e[:,1]])
        mat=coo_matrix((1./np.maximum(length0,.038),e.T),shape=(len(q),)*2).tocsr()
        mat=mat+mat.T
        lap=diags(mat.sum(axis=1).A1)-mat
        if not len(interior):continue
        try:solver=splu(lap[interior][:,interior].tocsc())
        except RuntimeError:continue
        update=mat[interior][:,vertices]
        def extend(field):
            outer=field.at(sources)@np.linalg.inv(axes)@wall.axes
            movement=np.zeros_like(q)
            movement[vertices]=outer
            movement[interior]=solver.solve(update@outer)
            return Field(len(q),np.arange(len(q)),movement)
        top_match=cKDTree(q[vertices]).query(v[up])[1]
        bottom_match=cKDTree(q[vertices]).query(v[lo])[1]
        # Keep the readback rails distinct too. A nearest query cannot
        # distinguish two seams occupying the same rest position.
        reverse={int(row):index for index,row in enumerate(sources)}
        for rail,lookup in ((up,top_match),(lo,bottom_match)):
            for i,row in enumerate(rail):
                if int(row) in reverse:lookup[i]=reverse[int(row)]
        plan.update(lining=wall.part.key,rail_indices=[vertices[top_match],vertices[bottom_match]],existing_wall=extend)
        plan['meta'].update(lining_rows=len(q),lining_source='Original mouth lining',lining_contacts=len(vertices))
        return True
    return False
def outer_surface(parts):
    """Omit interior surfaces only for a second portrait measurement."""
    interior=set()
    if len(parts)<2:return
    main=max(parts,key=lambda p:len(p.xyz))
    span=length(np.ptp(main.xyz,axis=0))
    if span<1.e-12:return
    tree=None
    for p in parts:
        if p is main or len(p.xyz)>23500 or len(p.xyz)<18:continue
        if length(np.ptp(p.xyz,axis=0))>.44*span:continue
        if any(k in p.label for k in ('teeth','tooth','tongue','dental','inner lip','inner mouth')):
            interior.add(p.key)
        elif len(p.xyz)<5500 and len(p.xyz)<len(main.xyz)*.20:
            if tree is None:tree=cKDTree(main.xyz)
            same=tree.query(p.xyz)[0]<.000026*span
            if .094<same.mean()<.59 and same.sum()>12:
                count=np.unique(np.sort(p.tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0,return_counts=True)
                rim=np.unique(count[0][count[1]==1])
                if len(rim)>=12 and same[rim].mean()>.87:interior.add(p.key)
    if interior:return [p for p in parts if p.key not in interior]
