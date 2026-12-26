"""A continuous three-dimensional opening around a long muzzle or a bill."""
from collections import defaultdict
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra,connected_components
from scipy.ndimage import gaussian_filter1d
from surface import welded,unit,length,smooth,gauss,ramp,triangles,area_vectors,edges
from mouth import assemble,install,carry_lining
from solve import Field,add,find_face
from organic import SIDES,hinge
from attachments import attach
from export_face import target_names
from mandible import level
from topology import refine
from partition import separate_head
from stability import stabilize

def lip_regions(split,side,progress,sep,near):
    """Keep every connected fold on the same side of the hinge.

    A plane through a concave muzzle can also cross small uncut pockets.
    The new margin is the authority there. A pure height test on the
    original triangles would leave little bridges across the moving jaw.
    """
    v=split['v'];tri=split['tri']
    mask=(progress>.062)&(abs(sep)<13.)&near
    subset=tri[mask[tri].all(1)]
    if not len(subset) or not np.any(np.ptp(side[subset],axis=1)):return
    nodes,local=np.unique(subset,return_inverse=True)
    lower=np.isin(nodes,split['lower_new'])
    # Weld texture chart copies, keeping the two freshly cut sides distinct.
    first,graph_id=welded(np.column_stack((v[nodes],lower)),1.e-5)
    links=edges(graph_id[local.reshape(-1,3)])
    network=coo_matrix((np.ones(len(links)),links.T),shape=(len(first),)*2).tocsr()
    _,groups=connected_components(network,directed=False)
    tag=groups[graph_id]
    generated=nodes>=split['meta']['original_rows']
    # A detached tooth or whisker crossing the plane is an intact island.
    count=np.bincount(tag)
    votes=np.bincount(tag,weights=side[nodes])
    bottom=np.bincount(tag,weights=lower)>0
    top=np.bincount(tag,weights=generated&~lower)>0
    owned=np.where(top|bottom,bottom,2.*votes>count)
    labels=np.where((top&bottom)[tag],side[nodes],owned[tag])
    changed=int(np.count_nonzero(labels!=side[nodes]))
    if changed:
        side[nodes]=labels
        split['meta']['reassigned_fold_rows']=changed
    unresolved=np.ptp(side[subset],axis=1)>0.
    if np.any(unresolved & (progress[subset].min(1)>.29)):
        raise ValueError('The two jaw surfaces remain connected beyond the hinge.')

def profile_cut(v,tri,f,adjust=0.):
    rail=np.asarray(f['profile_path'])
    mx,my,half=f['mouth']
    start,end=rail[0,0],rail[-1,0]
    lo,hi=rail[:,1].min(),rail[:,1].max()
    x,y,z=v.T
    broad=max(half*2.28,29.)
    active=(abs(x-mx)<broad)&(y>lo-18.)&(y<hi+22.)&(z>=start-19.)
    faces=np.flatnonzero(active[tri].all(1))
    rows,local=np.unique(tri[faces],return_inverse=True)
    local=local.reshape(-1,3)
    if len(rows)<25:raise ValueError('Not enough cheek and jaw samples.')
    first,weld=welded(v[rows],1.e-4)
    p=v[rows[first]];t=weld[local]
    x,y,z=p.T
    delta=y-level(f,rail,x,z)-adjust
    delta[abs(delta)<.0001]=.0001
    edge=t[:,[[0,1],[1,2],[2,0]]]
    hit=delta[edge[:,:,0]]*delta[edge[:,:,1]]<0.
    cross=np.flatnonzero(hit.sum(1)==2)
    if len(cross)<5:raise ValueError('No paired surface found on the upper and lower jaw.')
    ce=edge[cross][hit[cross]]
    pairs,ix,count=np.unique(np.sort(ce,axis=1),axis=0,return_inverse=True,return_counts=True)
    ix=ix.reshape(-1,2)
    t0,t1=pairs.T
    mix=np.clip(delta[t0]/(delta[t0]-delta[t1]),.024,.976)
    pos=(1.-mix[:,None])*p[t0]+mix[:,None]*p[t1]
    x,y,z=pos.T
    error=abs(y-level(f,rail,x,z)-adjust)
    valid=(count==2)&(z>start-4.)&(error<2.1)&(abs(x-mx)<broad-1.)
    connections=ix[valid[ix].all(1)]
    if not len(connections):raise ValueError('Muzzle has disconnected edge boundaries.')
    costs=length(pos[connections[:,0]]-pos[connections[:,1]])+.001
    graph=coo_matrix((costs,connections.T),shape=(len(pos),)*2).tocsr()
    usable=np.unique(connections)
    leading=z[usable].max()
    eligible=usable[(z[usable]>leading-max(4.,.14*(end-start)))&(abs(x[usable]-mx)<max(half*.81,5.))]
    if not len(eligible):raise ValueError('Unable to locate the front of the lower jaw.')
    # The path must come from one side, turn around the tip and continue on
    # the other. Body parts or whisker fragments in front are never joined.
    order=eligible[np.argsort(-(z[eligible]-.46*abs(x[eligible]-mx)))][:8]
    target=start+.032*(end-start)
    chain=None
    for front in order:
        dist,prev=dijkstra(graph,indices=front,directed=False,return_predecessors=True)
        sides=[]
        for sign in (-1.,1.):
            enough=(x-mx)*sign>max(half*.31,1.)
            pool=np.flatnonzero(np.isfinite(dist)&enough&(z<leading-.31*(leading-start)))
            if not len(pool):break
            cost=abs(z[pool]-target)+.26*abs(abs(x[pool]-mx)-half)+.040*dist[pool]
            path=[int(pool[np.argmin(cost)])]
            while path[-1]!=front and len(path)<=len(pos):
                parent=prev[path[-1]]
                if parent<0:break
                path.append(parent)
            if path[-1]!=front:break
            sides.append(path)
        if len(sides)!=2:continue
        trial=np.r_[sides[0],sides[1][-2::-1]]
        if len(trial)<7 or len(np.unique(trial))!=len(trial):continue
        segment=pos[trial]
        arc=length(np.diff(segment,axis=0))
        if arc.sum()>3.9*(leading-start+half) or np.ptp(segment[:,0])<half*.81:continue
        if arc.max()>max(6.,.34*(leading-start)):continue
        if abs(segment[0,2]-segment[-1,2])>max(6.,(end-start)*.28):continue
        if np.max(abs(segment[:,0]-mx))>max(29.,2.11*half):continue
        chain=trial
        break
    if chain is None:raise ValueError('A continuous crease around the snout was not found.')
    split=assemble(v,tri,faces,rows,local,weld,delta,t0,mix,pos,error,cross,ix,hit,chain)
    v=split['v']
    seam=v[split['up']]
    arc=np.r_[0.,np.cumsum(length(np.diff(seam,axis=0)))]
    arc/=arc[-1]
    # Monotone opening along the hinge axis. Taper at both oral commissures
    # even if their depths differ slightly on an asymmetric face.
    width=float(max(1.,np.ptp(seam[:,0])*.5))
    start=.5*(seam[0,2]+seam[-1,2])
    tip=float(np.max(seam[:,2]))
    if tip-start<2.65:raise ValueError('The muzzle is too short for this profile.')
    cx=.5*(seam[-1,0]+seam[0,0])
    x,y,z=v.T
    u=np.clip((x-cx)/width*.5+.5,0.,1.)
    z0=(1.-u)*seam[0,2]+u*seam[-1,2]
    progress=np.clip((z-z0)/max(1.,tip-start),0.,1.)
    sep=y-level(f,rail,x,z)-adjust
    side=(sep<-.0001).astype(float)
    # Non-indexed scans have multiple UV corners at the same position. All
    # upper rail copies have to stay fixed, including copies on a second chart.
    side[split['meta']['original_rows']:]=0.
    side[split['lower_new']]=1.
    lip_regions(split,side,progress,sep,abs(x-mx)<broad)
    keep=ramp(abs(x-mx),broad,broad*.7)*ramp(sep,-26.,-12.)
    angle=ramp(progress,0.,.41)*keep
    if 'lower_arc' in f and half>12.8:
        # Wide hanging lips are carried by the maxilla at the sides.
        # The lower jaw is appreciably narrower and should take the lead
        # between the whisker pads. Keep the lip corners attached.
        angle*=1.-.82*ramp(abs(x-mx)/half,.19,.95)*ramp(sep,-16.,-5.)
    jaw=side*angle
    jaw[split['up'][[0,-1]]]=0.
    if np.max(jaw[split['below']])<.5:raise ValueError('Muzzle hinge has insufficient jaw clearance.')
    split.update(arc=arc,width=width,cx=cx,side_profile=True,lip_side=side,jaw=jaw,station=progress,profile_path=rail,
                 seam_offset=adjust,tip=tip,hinge_z=start)
    split['meta'].update(route='Continuous muzzle crease',lining_depth=float(np.clip((tip-start)*.84,5.,21.)),
                         arc_length=float(length(np.diff(seam,axis=0)).sum()),width=width,offset=adjust)
    return split

def supported_tip(v,tri,f,split):
    """Find where the lower lip begins underneath an overhanging upper lip.

    A side view can place the front of the crease along the underside of
    the nose. Test several sections of the actual solid. A sudden setback
    followed by a near-vertical wall is a thin overhang, not the mandible.
    Keep the tracked corners and ease only the end onto the lower lip.
    """
    if f['evidence']['muzzle_profile']!='muzzle':return None
    tip,start=split['tip'],split['hinge_z']
    rail=split['profile_path']
    path=split['v'][split['up']]
    width=split['width']
    center=np.median(path[np.argsort(path[:,2])[-4:],0])
    keep=(abs(v[:,0]-center)<width*.8+3.)&(v[:,2]>start)
    t=tri[keep[tri].any(1)]
    levels=np.arange(0.,3.41,.125)
    samples=[]
    for dx in (-.16,-.08,.0,.08,.16):
        x=v[:,0]-(center+width*dx+.00011)
        sign=x[t]>0.
        cut=t[sign.any(1)&(~sign).any(1)]
        if not len(cut):continue
        e=cut[:,[[0,1],[1,2],[2,0]]]
        p,q=e[(x[e[:,:,0]]>0.)!=(x[e[:,:,1]]>0.)].T
        lines=(v[p]+(v[q]-v[p])*(x[p]/(x[p]-x[q]))[:,None]).reshape(-1,2,3)
        drop=np.interp(lines[:,:,2],rail[:,0],rail[:,1])+split['seam_offset']-lines[:,:,1]
        lo,hi=drop.T
        z0,z1=lines[:,:,2].T
        s=np.abs(hi-lo)>1.e-8
        u=(levels[:,None]-lo[s])/(hi[s]-lo[s])
        depths=np.where((u>=0.)&(u<=1.),z0[s]+u*(z1[s]-z0[s]),start).max(1,initial=start)
        if depths[0]>tip-.22*(tip-start):samples.append(depths)
    if len(samples)<3:return None
    front=np.median(samples,axis=0)
    # The expected slope varies with the length and scale of the muzzle.
    # A continuously tapering jaw should never be shortened by this test.
    loss=front[:-3]-front[3:]
    k=np.argmax(loss[:15])
    if loss[k]<max(1.36,.054*(tip-start)):return None
    lower=max(k+3,4)
    while lower<19 and front[lower]-front[lower+3]>.53:lower+=1
    if lower>=19 or front[lower+5]-start<(tip-start)*.53:return None
    height=levels[lower]+.24
    shift=ramp((rail[:,0]-start)/(tip-start),.32,.70)*height
    revised=rail.copy()
    revised[:,1]-=shift
    return revised,float(height)

def find_cut(a,key,v,t,f):
    problem=None
    fallback=None
    for step in [None,1.89,1.13]:
        if step:v,t,n=refine(a,key,v,t,f,step=step,passes=3)
        for adjust in [0.,.39,-.45,.93,-1.13,1.62]:
            try:
                split=profile_cut(v,t,f,adjust)
                if 'lower_arc' in f:
                    split['meta']['frontal_return']=f['lower_arc']['offset']
                    return split
                suggestion=supported_tip(v,t,f,split)
                if suggestion is not None:
                    if fallback is None:fallback=split
                    revised,offset=suggestion
                    alternatives=[]
                    for factor in (1.,1.23,1.62,1.92,2.21,.9):
                        if offset*factor>max(offset*1.18,2.48):continue
                        path=split['profile_path']+(revised-split['profile_path'])*factor
                        try:
                            new=profile_cut(v,t,dict(f,profile_path=path),adjust)
                        except ValueError:continue
                        if .56*(split['tip']-split['hinge_z'])<new['tip']-new['hinge_z'] and new['tip']<split['tip']-.95:
                            new['meta'].update(overhang=float(split['tip']-new['tip']),lower_lip_drop=offset*factor)
                            # A crease under a turned-up nose can return on
                            # itself between two successive whisker pads.
                            # Prefer an equally supported lower roll with
                            # fewer abrupt turns in its physical tangent.
                            rail=new['v'][new['up']]
                            direction=unit(np.diff(rail,axis=0))
                            turn=1.-np.sum(direction[1:]*direction[:-1],axis=1)
                            cost=float(turn.sum()+.75*((factor-1.)*offset)**2)
                            alternatives.append((cost,new))
                    if alternatives:return min(alternatives,key=lambda item:item[0])[1]
                    continue
                return split
            except ValueError as err:problem=err
        if fallback is not None:return fallback
    raise ValueError(str(problem))

def express(fields,key,v,axes,f,split):
    profile=f['evidence']['muzzle_profile']
    rigid=profile=='beak'
    fish=profile=='fish'
    rail=np.asarray(f['profile_path'])
    start,end=rail[0,0],rail[-1,0]
    mx,my,half=f['mouth']
    if split:
        half=split['width'];mx=split['cx']
        start=split['hinge_z'];end=split['tip']
    run=max(4.,end-start)
    size=np.clip(.034*run+.385,.64,1.27)
    aperture=np.clip((7.2 if not rigid else 8.1)*size,5.1,11.7)
    line=lambda z:np.interp(z,rail[:,0],rail[:,1])
    pivot=np.array([mx,float(line(start))+(2.6 if rigid else 4.65),start-4.])
    theta=float(np.clip(np.arcsin(np.clip(aperture/(run+4.),0.,.68)),.13,.49))
    mask=(abs(v[:,0]-mx)<max(45.,half*2.24))&(v[:,1]<28.)&(v[:,1]>rail[:,1].min()-38.)&(v[:,2]>-25.)
    ids=np.flatnonzero(mask)
    pts=v[ids];x,y,z=pts.T
    t=(z-start)/run
    dx=x-mx
    norm=abs(dx)/half
    dy=y-level(f,rail,x,z)
    width=ramp(norm,2.15,1.13)
    if split:
        side=split['lip_side'][ids];jaw=split['jaw'][ids]
    else:
        side=ramp(dy,1.56,-2.66)
        jaw=side*ramp(t,0.,.59)*ramp(dy,-24.,-14.)*width
    motion=hinge(pts,pivot,theta if split else theta*.48)*jaw[:,None]
    if split and 'lower_arc' in f:
        # Add condylar glide. A pure hinge retracts the lip so far behind
        # the muzzle that the inner lining can turn inside out.
        motion[:,2]+=np.minimum(3.75,theta*(pivot[1]-line(end))*.73)*jaw
        if f['mouth'][2]>12.8:
            # The two pads leave a double curve in the contact line. The
            # relaxed lower lip recovers a single arc between the cheeks.
            # Guide only the roll, easing back into the rigid chin.
            info=f['lower_arc']
            nose_x,nose_y,nose_w=f['mouth']
            ax=(x-nose_x)/nose_w
            radial=ramp(t,.22,.58)
            pull=split['lip_side'][ids]*ramp(abs(dy),8.7,.68)*radial*ramp(abs(ax),1.15,.37)
            depth=info['depth']
            ledge=nose_y-aperture*(1.04-.83*ax**2)
            wall=depth-.94-.30*half*ax**2
            dy_goal=ledge-level(f,rail,x,z)
            motion[:,1]+=.92*pull*(dy_goal-motion[:,1])
            motion[:,2]+=.78*pull*(np.clip(wall-z,-5.5,2.1)-motion[:,2])
            motion[:,0]-=.118*dx*pull
    def put(name,x=0.,y=0.,z=0.,delta=None):
        if delta is None:delta=np.column_stack((dx*0.+x,dx*0.+y,dx*0.+z))
        delta[length(delta)<.001]=0.
        add(fields,name,key,len(v),ids,delta@axes)
    put('jawOpen',delta=motion)
    put('jawForward',y=-.41*jaw,z=(1.63 if rigid else 2.69)*jaw)
    flex=.18 if rigid else .71 if fish else 1.
    gate=ramp(t,-.39,.37)*ramp(dy,-20.,-8.)*ramp(dy,15.,6.)*width
    edge=gauss(t,.24)*gauss(dy,5.)*width
    lip=gate*gauss(dy,5.9)
    near=lip*ramp(t,.32,.91)
    # Blend upper and lower pulls into a common motion at both corners.
    # These meet precisely on short triangular faces at the hinge.
    relative=.5+(side-.5)*ramp(t,-.005,.196)
    high=lip*(1.-relative)
    low=lip*relative
    cheek=gauss(dx,half*1.7)*gauss(dy-7.,9.)*gauss(t+.09,.29)*ramp(z,-18.,-4.)
    put('mouthClose',x=-.025*dx*near,y=-.17*dy*lip,z=.81*lip*flex)
    put('mouthPucker',x=-.27*dx*near*flex,y=-.11*dy*near*flex,z=3.1*near*flex)
    put('mouthFunnel',x=-.28*dx*lip*flex,y=-.08*dy*lip*flex,z=2.85*lip*flex)
    shared=ramp(abs(dy),.22,3.)
    put('mouthRollUpper',y=-.24*dy*high*flex*shared,z=-1.13*high*flex*shared)
    put('mouthRollLower',y=-.16*dy*low*flex*shared,z=-1.8*low*flex*shared)
    put('mouthShrugUpper',y=1.31*high*flex,z=.31*high)
    put('mouthShrugLower',y=1.64*low*flex,z=.19*low)
    put('lipBite',y=.51*low*size*flex,z=-.88*low*flex)
    put('cheekPuff',x=2.94*cheek*np.tanh(dx/8.)*flex,y=.54*cheek,z=.73*cheek)
    for name,narrow,bias in [('lipsRound',.285,.72),('lipsWhistle',.41,.91)]:
        w=lip*ramp(t,.05,.83)
        reduction=1.-ramp(abs(dx)/max(1.,half),.31,1.07)
        correction=flex*(1.-reduction)*jaw*motion[:,1]*w*bias
        if 'lower_arc' in f and f['mouth'][2]>12.8:correction*=.49
        put(name,x=-narrow*dx*w*flex,y=-correction-.4*w*flex,z=2.15*near*flex)
    for side_name,short,sign in SIDES:
        portion=ramp(dx*sign,-.82,max(3.,half*.51))
        placement=portion*edge
        put('jaw'+side_name,x=sign*1.79*jaw,y=-.31*jaw)
        put('mouth'+side_name,x=sign*2.15*lip*flex,y=.21*lip)
        put('mouthSmile'+side_name,x=sign*.85*placement*flex,y=3.78*placement*flex+.68*cheek*portion,z=-1.67*placement)
        put('mouthFrown'+side_name,y=-2.73*placement*flex,z=.59*placement)
        put('mouthStretch'+side_name,x=sign*2.16*lip*portion*flex,z=-.42*placement)
        put('mouthPress'+side_name,y=-.28*dy*portion*near*flex,z=-.64*portion*near)
        put('mouthDimple'+side_name,y=.27*placement,z=-1.62*placement*flex)
        put('mouthUpperUp'+side_name,y=2.56*portion*high*flex,z=.82*portion*high)
        put('mouthLowerDown'+side_name,y=-2.52*portion*low*flex,z=.33*portion*low)
        wrink=portion*gauss(t-.68,.32)*gauss(dy-5.,4.6)*width
        put('noseSneer'+side_name,x=sign*.38*wrink*flex,y=1.63*wrink*flex)
        ex,ey,r,h,tilt=f['eyes'][short]
        seat=gauss(z-f.get('orbit_depth',{}).get(short,0.),9.3)*gauss(x-ex,max(7.3,r*1.44))*ramp(sign*x,0.,6.)
        brow=gauss(y-ey-1.66*h,1.05*h+1.67)*seat*ramp(y-ey,-.16*h,.98*h)
        lower=gauss(y-ey+h*1.6,3.27+h)*seat*ramp(y-ey,.22*h,-h)
        put('eyeSquint'+side_name,y=1.43*lower,z=.31*lower)
        put('eyeWide'+side_name,y=1.15*brow-.67*lower)
        put('cheekSquint'+side_name,y=2.21*lower+.81*cheek*portion,x=.49*lower*sign)
        put('browOuterUp'+side_name,y=2.81*brow,x=sign*.61*brow)
        put('browDown'+side_name,y=-1.94*brow,x=-sign*.75*brow)
    inside=gauss(x,13.)*gauss(y-6.19,5.15)*gauss(z,10.)*ramp(y,-1.,4.)
    put('browInnerUp',y=2.76*inside,z=.42*inside)
    return pivot,theta

def tongue(a,fields,key,v,axes,split,f,pivot,theta):
    """Tapered tongue follows the local vocal tract and the lower jaw."""
    from speech_anatomy import bridge
    profile=f['evidence']['muzzle_profile']
    narrow=profile=='beak'
    curve=np.asarray(f['profile_path'])
    rail=v[split['up']]
    cx=split['cx']
    start=split['hinge_z'];end=split['tip']
    run=end-start
    scale=np.clip(run*.035,.45,1.34)
    verts=[];faces=[];tints=[];weights=[];spread=[]
    # Intersect the actual perimeter with transverse planes. The left and
    # right outlines may double back in a hooked beak or a split muzzle.
    def cross(z):
        edge=rail[:,2]>z
        indices=np.flatnonzero(edge[1:]!=edge[:-1])
        if len(indices)<2:return None
        a0,b0=rail[indices],rail[indices+1]
        xs=np.sort(a0[:,0]+(b0[:,0]-a0[:,0])*(z-a0[:,2])/(b0[:,2]-a0[:,2]))
        segments=xs[:(len(xs)//2)*2].reshape(-1,2)
        preferred=np.array([cx,rail[rail[:,2].argmax(),0]]).mean()
        lo,hi=max(segments,key=lambda q:q[1]-q[0]-.64*abs(q.mean()-preferred))
        return .5*(lo+hi),.5*(hi-lo)
    limit=.86
    for portion in np.linspace(.37,.86,42):
        info=cross(start+run*portion)
        if not info or info[1]<split['width']*.22 or abs(info[0]-cx)>split['width']*.48:
            limit=max(.42,portion-.052)
            break
    for i,u in enumerate(np.linspace(0.,1.,25)):
        z=start+run*(.24+(limit-.24)*u)
        y=np.interp(z,curve[:,0],curve[:,1])+split['seam_offset']
        mid,w=cross(z) or (cx,split['width']*.28)
        cap=np.sqrt(max(.004,1.-np.clip((u-.61)/.39,0.,1.)**2))
        r=min(split['width']*.47,max(.09,w*.53))*cap
        height=min((1.39-.29*u)*scale,.59*r)
        arc=[]
        for j,angle in enumerate(np.arange(22)*np.pi/11.):
            c=np.cos(angle);b=np.sin(angle)
            verts.append([mid+r*c,y+(.08+.17*b)*height,z])
            # Open into the floor of the mouth. Smooth the centreline so
            # the dorsum does not inherit the lips' creases and folds.
            chord=np.interp([start+run*.24,start+run*limit],curve[:,0],curve[:,1])
            smooth_y=(1.-u)*chord[0]+u*chord[1]+split['seam_offset']
            smooth_y+=.53*scale*np.sin(np.pi*u)
            spread.append(-(1.34+.24*u)*scale+.92*b*height+np.clip(smooth_y-y,-1.9*scale,1.9*scale))
            weights.append(.25+.75*smooth(u))
            tints.append(np.array([.335,.057,.062])*(.31+.53*u-.103*np.exp(-(c/.21)**2))*(.78+.22*b))
            arc.append(len(verts)-1)
        if i:bridge(faces,before,arc)
        before=arc
    for i in range(1,len(arc)-1):faces.append([arc[0],arc[i],arc[i+1]])
    xyz=np.asarray(verts)
    ids=np.arange(len(xyz));w=np.array(weights)
    idx=split['up'][np.argmax(rail[:,2])]
    part=attach(a,key,v,axes,'Tongue',verts,faces,np.array(tints),.64,inherit=np.full(len(verts),idx))
    motion=hinge(xyz,pivot,theta)
    def bind(k,delta):add(fields,k,part,len(ids),ids,delta@axes)
    lower=motion*(.72-.20*w[:,None])
    lower[:,1]+=np.asarray(spread)
    if profile=='muzzle':
        # The floor of a hanging lip is often far below the measured
        # side crease. Fit the moving tongue to the actual opened front.
        from speech_anatomy import posed
        center=abs(split['arc']-.5)<.067
        if not center.any():center[np.argmin(abs(split['arc']-.5))]=True
        def edge(token):
            high=posed(fields,key,v,axes,split['up'][center],token)
            low=posed(fields,key,v,axes,split['below'][center],token)
            return np.median(high,0),np.median(low,0)
        hi,lo=edge('AH')
        probe=xyz+.94*lower
        tip=probe[probe[:,2]>probe[:,2].max()-max(1.05,split['width']*.168)]
        goal=lo[1]+.318*(hi[1]-lo[1])
        sink=np.clip(goal-np.mean(tip[:,1]),-3.57,.43)
        sink=max(sink,lo[1]+.27-np.min(tip[:,1]))
        lower[:,1]+=(sink/.94)*ramp(w,.28,.90)
    bind('jawOpen',lower)
    bind('jawForward',np.broadcast_to([0.,-.41,1.63 if narrow else 2.69],xyz.shape))
    for name,sign in [('Left',1.),('Right',-1.)]:
        bind('jaw'+name,np.broadcast_to([sign*1.79,-.31,0.],xyz.shape))
        bind('tongue'+name,w[:,None]*[sign*1.75,0.,.47])
    walk=min(run*.45,run*(1.-limit)+4.8*scale)
    path=xyz[:,2]+w*walk
    bend=np.interp(path,curve[:,0],curve[:,1])-np.interp(xyz[:,2],curve[:,0],curve[:,1])
    reach=np.column_stack((0*w,bend-.31*w*scale,walk*w))
    lift=w[:,None]**2*[0.,2.16*scale,run*.081]
    if profile=='muzzle':
        hi,lo=edge('TH')
        target=.53*hi+.47*lo
        probe=xyz+.52*lower+.68*reach+.28*lift
        tip=probe[probe[:,2]>probe[:,2].max()-max(1.05,split['width']*.168)]
        move=np.clip(target-np.mean(tip,axis=0),[-1.5,-2.,-2.],[1.5,2.,2.])
        move[2]=np.clip(target[2]+np.clip(2.4*scale,1.38,2.45)-tip[:,2].max(),-2.,2.)
        reach+=(ramp(w,.28,.88)/.68)[:,None]*move
    bind('tongueOut',reach)
    bind('tongueTipUp',lift)
    bind('tongueBack',w[:,None]*[0.,.54,-run*.21])
    return dict(profile=profile,tongue_rows=len(verts),surface=part[1],relative_length=limit)

def eyes(a,fields,parts,main,key,v,s,f,keep):
    from scipy.spatial.transform import Rotation
    from surface import Frame
    from raster import render
    from eyes import fused
    from eyelid import build_lids
    metrics={}
    for side,short,sign in SIDES:
        ex,ey,r,h,m=f['eyes'][short]
        angle=float(f['evidence']['orbital_view'])*sign
        basis=Rotation.from_euler('y',angle,degrees=True).as_matrix()
        size=r/8.35
        center=[ex,ey,f.get('orbit_depth',{}).get(short,0.)]
        orb=Frame(s.frame.world(center),s.frame.axes@basis,s.frame.scale*size)
        survey=render(parts,orb)
        pts=(v-center)@basis/size
        axes=main.local_axes(orb)
        ref=dict(eyes={short:[0.,0.,8.35,h/size,m]},nose=[0.,-7.,9.],oblique=True,profile='animal',
                 eye_finish=f.get('eye_finish','auto'),iris=f.get('iris','auto'))
        right=((side,short,sign),)
        test=fused(fields,key,pts,axes,survey,ref,sides=right)
        if short not in test:continue
        if not keep and f['evidence']['muzzle_profile']!='fish':
            build_lids(a,fields,parts,key,pts,axes,survey,ref,test,sides=right)
        test[short]['axis']=angle
        metrics[short]=test[short]
    return metrics

def animal(a,parts,s,f,out,keep,report):
    from builder import existing
    # The side-facing eye and the tip can be on different material slots.
    # Prefer the one owning the front of the aperture.
    main=find_face(parts,s,f)
    v=s.frame.local(main.xyz)
    axes=main.local_axes(s.frame)
    ni,mi,pi,v,part=separate_head(a,main.ni,main.mi,main.pi,v,f,out,keep)
    key=mi,pi
    prim=a.primitive(*key)
    t=triangles(a,prim)
    old=target_names(a.doc['meshes'][mi])
    report.update(source_face=dict(mesh=int(mi),primitive=int(pi),node=int(ni),rows=len(v)),partition=part,original_keys=old)
    fields=defaultdict(dict)
    split=None
    active=any('POSITION' in tg and np.max(abs(a.array(tg['POSITION'])))>1.e-9 for tg in prim.get('targets',[]))
    if 'JawAh' in old and 'jawOpen' not in old:active=False
    if not keep and not active:
        before=len(v)
        if 'lower_arc' in f:
            # A long triangle at a hinge can cross the mouth and the cheek.
            # Give the folded margin its own support instead of translating
            # the distant corner when the animal smiles.
            v,t,_=refine(a,key,v,t,f,step=2.41,passes=3,lips_only=True)
        try:split=find_cut(a,key,v,t,f)
        except ValueError as exc:
            report['notes'].append(str(exc))
            # Refinement may have been requested before the final fallback.
            # Reload all interpolated rows from this copy, in the same frame.
            attr=prim['attributes']['POSITION']
            raw=a.array(attr)
            if len(raw)!=len(v):
                v=v[0]+(raw-raw[0])@np.linalg.inv(axes)
                t=triangles(a,prim)
        if split:
            # Use the supported rail only in this solve. Reopening a
            # project for a guide correction must not lower it again.
            f=dict(f,profile_path=split['profile_path'].tolist())
            report['refinement_rows']=split['meta']['original_rows']-before
            install(a,key,split,axes)
            v,t=split['v'],split['tri']
            report['mouth']=split['meta']
    if not split:
        report['mouth']=dict(route='Existing panels or a connected muzzle')
        report['notes'].append('The existing skin stays connected. Review how far the lower jaw can move.')
    pivot,theta=express(fields,key,v,axes,f,split)
    if split:
        report['anatomy']=tongue(a,fields,key,v,axes,split,f,pivot,theta)
    report['eyes']=eyes(a,fields,parts,main,key,v,s,f,keep or active)
    report['stability']=stabilize(fields,key,v,t,axes,split)
    if split:
        from speech_anatomy import seal
        report['seal']=seal(fields,key,v,axes,split)
        carry_lining(fields,key,split)
        np.savez_compressed(out/'Lips.npz',mesh=mi,primitive=pi,upper=split['up'],lower=split['below'],arc=split['arc'],
                            lining=split['lining'][1],lining_rows=split['rail_indices'],source_a=split['source_a'],
                            source_b=split['source_b'],ratio=split['ratio'])
    for k,refs in existing(a).items():
        if split and k=='jawOpen':continue
        if k in fields and key in refs:
            fields[k].update(refs)
    report['notes'].append('The jaw follows the measured muzzle. Review speech and eyelids in both side views.')
    return fields
