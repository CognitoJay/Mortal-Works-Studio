"""Four-influence skinning. Solve on joined spatial rows and restore all original render rows."""
from pathlib import Path
import sys
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse.csgraph import dijkstra
from scipy.sparse import diags
from anatomy04 import Guides,geometry,smooth,unit,length,graph_mesh
from fit import DIGITS

def ramp(x,a,b):
    return smooth((x-a)/(b-a))

def graph_for_rows(g,idx):
    edges=g.t
    compact=np.full(len(g.q),-1,dtype='i4');compact[idx]=np.arange(len(idx))
    t=edges[compact[edges[:,0]]>=0]
    t=compact[t];t=t[t.min(1)>=0]
    return graph_mesh(g.q[idx],t),compact

def soften(g,idx,w,radius):
    # Diffuse only round a joint. Two nearby sheets of cloth cannot exchange
    # membership unless there is an edge path within the crop.
    if len(idx)<12:return w
    graph,_=graph_for_rows(g,idx)
    if graph.nnz<5:return w
    med=np.clip(np.median(graph.data),.0004,.012)
    graph.data[:]=1./np.maximum(graph.data,med*.42)
    norm=np.ravel(graph.sum(1))
    graph=diags(np.float32(1.)/np.maximum(norm,1.e-8))@graph
    iters=int(np.clip((radius/med)**2,2,120))
    b=w[idx].astype('f4')
    current=b.copy()
    keep=np.where(norm==0,1.,.24).astype('f4')
    for _ in range(iters):current=current*keep+(1.-keep)*(graph@current)
    out=w.copy();out[idx]=current
    return out

def add_supports(g):
    from shoulder_contour import profile,support_offset
    g.collar_profile=profile(g)
    for side in ['L','R']:
        s='.'+side
        for helper,child,parent in [('elbowSupport','forearm','upperarm'),('kneeSupport','shin','thigh'),
                ('shoulderSupport','upperarm','clavicle'),('kneeQuarterSupport','shin','thigh'),('kneeThreeQuarterSupport','shin','thigh')]:
            pivot=g.rows[child+s]
            if helper=='shoulderSupport':
                pivot=pivot+support_offset(g,side)
            g.add(helper+s,parent+s,pivot)
            g.guides[helper+s]['source']='Derived bend support for '+child+s

def distribute(names,cols,seq,f,scale):
    # A quadratic B-spline avoids kinks as a moving vertex crosses a support.
    x=np.clip(f,0.,1.)*len(seq)-.5
    for k,role in enumerate(seq):
        a=np.abs(x-k)
        w=np.where(a<.5,.75-a*a,.5*np.maximum(1.5-a,0.)**2)
        if k==0:w+=.5*np.maximum(.5-x,0.)**2
        if k==len(seq)-1:w+=.5*np.maximum(.5-((len(seq)-1)-x),0.)**2
        cols[names.index(role)]=scale*w

def diffuse_shoulder(g,sign,sh,el,region,clav):
    """Regularize the full four-way blend as one field so the fractions sum to one.
    The transition includes the deltoid and collar, not the wrist or front of the chest.
    """
    from scipy.ndimage import gaussian_filter,map_coordinates
    q=g.q
    x=sign*q[:,0];dz=q[:,2]-sh[2];dy=q[:,1]-sh[1]
    dx=x-abs(sh[0])
    shaft=unit(el-sh)
    along=(q-sh)@shaft
    cap=dx-.26*dz
    major=ramp(cap,-.079,.064)
    major=np.maximum(major,ramp(along,.027,.114)*region)
    envelope=np.maximum(region+clav,
            ramp(x,.024,abs(sh[0])-.017)*ramp(dz,-.115,.015)*ramp(dz,.088,.045)*ramp(abs(dy),.074,.022))
    outer=major*major*envelope
    leading=(1.-major)**2*envelope
    # Do not allow a broad shoulder cap to hold onto a downward hanging arm.
    forced=ramp(along,.057,.109)*region
    outer=outer*(1.-forced)+forced
    leading=leading*(1.-forced)
    shoulder=np.maximum(0.,envelope-outer-leading)
    ids=np.flatnonzero((x>=.006)&(dx<.141)&(dz>-.169)&(dz<.114)&(abs(dy)<.135))
    # Local normalized convolution, independent of tessellation density.
    step=.0042
    pts=q[ids]/step
    loc=pts-pts.min(0)+2
    ix=np.rint(loc).astype('i4')
    dims=tuple(ix.max(0)+3)
    coord=tuple(ix.T)
    cnt=np.zeros(dims,'f4')
    np.add.at(cnt,coord,1.)
    # Blend across the axillary fold so it can unfold without a sharp
    # jump in stretch, keeping the back of the upper arm independent.
    def diffuse(fields,radius,fade=None):
        sigma=radius/step
        den=gaussian_filter((cnt>0).astype('f4'),sigma,truncate=3.)
        den=np.maximum(map_coordinates(den,loc.T,order=1),1e-7)
        for field in fields:
            grid=np.zeros(dims,'f4')
            np.add.at(grid,coord,field[ids])
            blurred=gaussian_filter(grid/np.maximum(cnt,1.),sigma,truncate=3.)
            target=map_coordinates(blurred,loc.T,order=1)/den
            if fade is None:field[ids]=target
            else:field[ids]+=fade[ids]*(target-field[ids])
    diffuse((outer,leading,shoulder),.016)
    blend=ramp(x,.018,.046)*ramp(dx,.120,.067)*ramp(dz,.090,.052)*ramp(dz,-.128,-.061)*ramp(abs(dy),.094,.042)
    # The last part of the upper arm must give way to the elbow pivot.
    blend*=ramp(along,.114,.070)
    upper=outer*blend+region*(1.-blend)
    sup=shoulder*blend
    cl=leading*blend+clav*(1.-blend)
    # Share the lift over the inner fold and retain volume while opening the armpit.
    axilla=1.38*upper*np.maximum(0.,1.-upper-sup-cl)*ramp(dz,.008,-.053)
    link=np.minimum(upper,axilla*.57)
    upper-=link;sup+=link
    # The crest above the arm pivot follows the collar more closely than
    # the shaft. Give the half-rotation support the shared load rather
    # than averaging two distant rotations and flattening the deltoid.
    # A level arm puts even the fingertips at crest height. End collar
    # weight before the elbow, independent of how high the arm is held.
    crest=.25*ramp(dz,-.026,.042)*ramp(along,.114,.070)
    cl+=crest*(upper+sup)
    upper*=1.-crest
    sup*=1.-crest
    shared=np.minimum(np.minimum(upper,cl),.38*sup)
    upper-=shared
    cl-=shared
    sup+=shared*2.
    # A sloping collar leaves a taller cap above the arm pivot. Keep the
    # medial crest on the collar during abduction, with a wider transition
    # into the outer deltoid. Ramps are fractions of measured stature.
    neck_release=None
    drop=g.normalized('neck')[2]-sh[2]
    if drop>.052:
        # The extra curvature can invert sparse shoulder triangles. Fade
        # it in over 16–32 typical edges across the shoulder.
        cap_rows=(abs(dx)<.065)&(abs(dy)<.065)&(dz>0.)&(dz<.065)
        surface=g.t[cap_rows[g.t].all(1)]
        if len(surface):
            p=q[surface]
            spacing=np.median(length(p-np.roll(p,1,axis=1)))
            resolution=ramp(spacing,.075/16,.075/32)
            if resolution>0.:
                strength=resolution*ramp(drop,.052,.064)
                carry=.97*strength*ramp(dx,.042,-.052)*ramp(dz,-.027,.053)*ramp(dz,.100,.060)
                cl+=carry*(upper+sup)
                upper*=1.-carry
                sup*=1.-carry
                fade=strength*ramp(x,.024,.074)*ramp(dx,.080,.023)*ramp(dz,-.052,.010)*ramp(dz,.11,.064)
                diffuse((upper,sup,cl),.029,fade)
                # Three arm influences leave only one slot over the cap.
                # Transfer residual neck/head mass to the chest so the
                # fourth slot cannot snap between neck and moving shoulder.
                neck_release=strength*ramp(x,.049,.096)*ramp(dz,.121,.067)
    total=np.maximum(upper+sup+cl,1.)
    return (upper/total).astype('f4'),(sup/total).astype('f4'),(cl/total).astype('f4'),neck_release

def reduce_cols(cols,n):
    """Keep the strongest four targets. Sort ties deterministically and clear unused ids."""
    j=np.zeros((n,4),'u2');w=np.zeros((n,4),'f4')
    loss=0.
    for k in range(0,n,60000):
        sl=slice(k,k+60000)
        nonzero=[i for i,v in cols.items() if np.any(v[sl]>0)]
        if not nonzero:raise ValueError('Unattached vertices')
        m=np.stack([np.maximum(cols[i][sl],0.) for i in nonzero],axis=1).astype('f4')
        ranked=np.argsort(-m,axis=1,kind='stable')[:,:5]
        best=ranked[:,:4]
        mass=np.take_along_axis(m,best,axis=1)
        loss=max(loss,float((m.sum(1)-mass.sum(1)).max()))
        # When the fourth and fifth places swap, fade both toward zero at the
        # crossing. Never let a displaced limb jump into a neighboring spine row.
        if ranked.shape[1]>4:
            last=m[np.arange(len(ranked)),ranked[:,4]]
            atten=smooth((mass-last[:,None])/np.maximum(last[:,None]*1.4,1.e-7))
            total=(mass*atten).sum(1)
            mass=np.where((total>.10)[:,None],mass*atten,mass)
        w[sl,:mass.shape[1]]=mass
        j[sl,:mass.shape[1]]=np.array(nonzero,'u2')[best]
    w[w<.00006]=0.
    j[w==0.]=0
    mass=w.sum(1,keepdims=True)
    if not np.isfinite(mass).all() or mass.min()<.01:raise ValueError('Invalid or empty skin row')
    w/=mass
    return j,w,loss

def lateral_forearm(q,el,wr,sign):
    """Follow the actual forearm, including thumbs outside the upper arm ray."""
    axis=unit(wr-el)
    shaft=length(wr-el)
    depth=(q-el)@axis
    radius=length(q-el-depth[:,None]*axis)
    width=np.clip(.85*shaft,.083,.112)
    sleeve=ramp(radius,width+.038,width)*ramp(depth,shaft+.198,shaft+.148)
    # A splayed thumb or a bent palm can leave even the forearm corridor.
    # Require forward progress past the elbow before claiming this wider cap.
    palm=ramp(length(q-wr),.182,.151)*ramp(depth,.45*shaft,.92*shaft)
    lateral=ramp(sign*(q[:,0]-el[0]),-.044,-.005)
    return lateral*ramp(depth,-.067,-.024)*np.maximum(sleeve,palm)

def shoulder_share(g,side,sign):
    # Estimate a diagonal boundary through the deltoid. For separated arms,
    # override the entire distal region with its connected sleeve / hand.
    q=g.q
    shoulder,elbow,wrist=g.arms[side]
    x=q[:,0]*sign;z=q[:,2]
    shaft=unit(elbow-shoulder)
    h=shoulder[2];u=abs(shoulder[0])
    if side in getattr(g,'lateral',()):
        reach=(q-shoulder)@shaft
        dist=length(q-shoulder-reach[:,None]*shaft)
        opening=ramp(x,u-.036,u+.052)*ramp(z,h-.135,h-.056)
        sleeve=ramp(reach,.009,.091)*ramp(dist,.145,.075)
        return np.maximum(opening*ramp(z,h+.11,h+.06),sleeve).astype('f4')
    axis_x=np.interp(z,[wrist[2],elbow[2],h],[abs(wrist[0]),abs(elbow[0]),u])
    depth=np.interp(z,[wrist[2],elbow[2],h],[wrist[1],elbow[1],shoulder[1]])
    band=np.abs(q[:,1]-depth)
    core=ramp(z,h-.16,h-.033)
    line=np.maximum(.070,axis_x-.046)
    # Inside the axilla the arm stops where its surface rejoins the rib cage.
    corner=u-.005-.03*np.clip((z-h)/.10,-.55,.75)
    margin=np.maximum(line*(1.-core)+corner*core,.051)
    lat=x-margin
    mask=ramp(lat,-.018,.024)*ramp(band,.099,.047)*ramp(z,h+.092,h+.045)
    mask*=ramp(z,wrist[2]-.163,wrist[2]-.128)
    ids,cut=g.islands[side]
    if cut:
        solid=np.zeros(len(q),'f4');solid[ids]=1.
        # Flood to the actual armpit instead of terminating at a horizontal line in the sleeve.
        from scipy.sparse.csgraph import connected_components
        for level in (np.arange(h-.012,cut,-.009) if 'patches' not in g.notes else []):
            subset=np.flatnonzero((x>.018)&(z<level)&(z>cut-.05))
            if not len(subset):continue
            net,comp=graph_for_rows(g,subset)
            _,labels=connected_components(net,directed=False)
            src=comp[ids];src=src[src>=0]
            if len(src)<5:break
            which=np.bincount(labels[src]).argmax()
            sel=subset[labels==which]
            if len(sel)<12 or x[sel].min()<max(.049,u-.072):continue
            previous=sel[z[sel]<cut]
            if len(previous) and (solid[previous]<.5).mean()>.005:continue
            solid[sel]=1.;cut=level;break
        blend=ramp(z,cut-.046,cut)
        mask=mask*blend+solid*(1.-blend)
        # Preserve even a narrow finger that falls just below the test slab.
        mask[(solid>0)&(z<cut-.021)]=1.
    else:
        g.notes['arm.'+side]='Disconnected sleeve or body contact. Review elbow and wrist.'
    area=np.flatnonzero((x>.025)&(x<u+.136)&(z>min(cut if cut else h-.15,h-.12)-.045)&(z<h+.102))
    soft=soften(g,area,mask,.013)
    if cut:
        join=ramp(z,cut-.043,cut-.013)
        soft=soft*join+solid*(1.-join)
        # Surface geodesics from the last reliable collar and rib sections.
        # This keeps adjacent sheets apart even where their spatial gap is tiny.
        domain=np.flatnonzero((x>.012)&(x<u+.155)&(z>cut-.063)&(z<h+.102))
        if len(domain)>120 and 'patches' not in g.notes:
            net,compress=graph_for_rows(g,domain)
            dZ=z[domain];dX=x[domain]
            a0=np.flatnonzero((dZ<cut-.025)&(solid[domain]>.5))
            b0=np.flatnonzero(((dZ<cut-.025)&(solid[domain]<.5))|(dX<.024))
            if len(a0)>5 and len(b0)>5:
                da=dijkstra(net,indices=a0,min_only=True,directed=True)
                db=dijkstra(net,indices=b0,min_only=True,directed=True)
                valid=np.isfinite(da)|np.isfinite(db)
                signed=np.minimum(db,.38)-np.minimum(da,.38)
                share=ramp(signed,-.074,.079)
                observed=ramp(dZ,cut-.055,cut-.011)*ramp(dZ,h+.047,h-.02)
                observed*=ramp(dX,.018,.043)*ramp(dX,u+.142,u+.095)
                observed*=valid
                soft[domain]=soft[domain]*(1.-observed)+share*observed
        soft*=ramp(x,.022,.045)*ramp(z,h+.105,h+.060)
    return np.clip(soft,0,1).astype('f4')

def digit_weights(g,names,cols,side):
    if side in getattr(g,'reduced_hands',{}):
        from handfield import attach
        return attach(g,names,cols,side)
    # Surface distance prevents a finger from inheriting the motion of a nearby digit.
    s='.'+side
    digits=[k for k in ('thumb',*DIGITS,'extra') if k+s in g.digit_samples]
    if len(digits)<4:return
    q=g.q
    wrist=g.arms[side][2]
    hand=cols[names.index('hand'+s)]
    cells=np.flatnonzero((hand>.005)&(length(q-wrist)<.17))
    if len(cells)<25:raise ValueError('Digit region disconnected from hand')
    graph,compact=graph_for_rows(g,cells)
    distances=[]
    for d in digits:
        seed=compact[g.digit_samples[d+s]['ids']]
        seed=np.unique(seed[seed>=0])
        if not len(seed):raise ValueError('No usable contour on '+d+s)
        dist=dijkstra(graph,indices=seed,min_only=True,directed=True,limit=.05)
        distances.append(dist)
    distances=np.stack(distances,axis=1)
    mind=distances.min(1)
    hand_mass=hand[cells].astype('f4').copy()
    total=np.zeros(len(cells),'f4')
    pts=q[cells]
    for k,d in enumerate(digits):
        x,y,z=[g.normalized(d+str(r)+s) for r in range(1,4)]
        tip=(g.digit_samples[d+s]['tip']-g.origin)/g.height
        base_axis=unit(y-x)
        u=(pts-x)@base_axis
        f1=(pts-y)@unit(unit(z-y)+base_axis)
        f2=(pts-z)@unit(unit(tip-z)+unit(z-y))
        w1=ramp(f1,-.006,.006)
        w2=ramp(f2,-.005,.005)
        edge=distances[:,k]
        reach=np.nan_to_num(edge-np.minimum(mind,.051),posinf=.25)
        # Keep the web anchored to the palm while the finger bends.
        root=ramp(u,-.0055,.0085) if d=='thumb' else ramp(u,-.002,.011)
        influence=root*ramp(edge,.022,.005)*ramp(reach,.0075,0.)
        # An observed shaft is an anchor. Release competing finger
        # influence smoothly as we cross the web, while still allowing
        # shared weights on genuinely ambiguous rows in the web itself.
        influence*=np.where(reach>0.,ramp(mind,0.,.005),1.)
        if d=='thumb':
            influence*=ramp(length(pts-wrist),.009,.025)
        total+=influence
        for row,f in enumerate([1.-w1,w1*(1.-w2),w1*w2]):
            w=np.zeros(len(q),'f4')
            w[cells]=influence*f*hand_mass
            cols[names.index(d+str(row+1)+s)]=w
    for d in digits:
        for n in range(1,4):
            r=d+str(n)+s
            cols[names.index(r)][cells]/=np.maximum(total,1.)
            if np.count_nonzero(cols[names.index(r)]>.25)<2:
                g.issues[r]='Insufficient surface influence. Inspect hand.'
    hand[cells]=hand_mass*np.maximum(0.,1.-total)


def crosses_midline(g,near):
    # A close stance can bring both calves within a few millimetres of the
    # centre plane. Only share leg influences when the lower surface joins
    # both sides underneath the crotch.
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    x,_,z=g.q.T
    region=(z>.062)&(z<.397)
    valid=np.all(region[g.t],axis=1)
    edges=g.t[valid]
    if not len(edges):return False
    count=len(g.q)
    graph=coo_matrix((np.ones(2*len(edges),dtype='u1'),(edges[:,0:2].ravel(),edges[:,1:3].ravel())),shape=(count,count))
    _,cc=connected_components(graph,directed=False)
    ids=np.unique(cc[near])
    if not len(ids):return False
    left=np.unique(cc[region&(x>.026)])
    right=np.unique(cc[region&(x<-.026)])
    return bool(len(np.intersect1d(ids,np.intersect1d(left,right))))

def bind(g):
    from shoulder_fit import elbow_width,elbow_mix,refine
    add_supports(g)
    names=list(g.rows)
    q=g.q.astype('f4')
    x,y,z=q.T
    cols={}
    arms={}
    clavicles={}
    neck_release=[]
    widths=[]
    for side,sign in [('L',1),('R',-1)]:
        s='.'+side
        sh,el,wr=g.arms[side]
        region=shoulder_share(g,side,sign)
        # S-curve by the collar bone. All share above the elbow is divided
        # between clavicle, support and upper arm. No double transformations.
        coat=ramp(sign*x,.020,abs(sh[0])+.012)*ramp(z,sh[2]-.110,sh[2]+.015)*ramp(z,.875,.823)
        coat*=ramp(np.abs(y-sh[1]),.125,.043)
        outer,lifting,clav,release=diffuse_shoulder(g,sign,sh,el,region,coat*(1.-region))
        if side in getattr(g,'lateral',()):
            # In a high open pose the lower arm may point well away from the
            # shoulder-to-elbow line. End both collar supports at the elbow.
            distal=lateral_forearm(q,el,wr,sign).astype('f4')
            outer+=(1.-outer)*distal
            lifting*=1.-distal
            clav*=1.-distal
        if release is not None:neck_release.append(release)
        clavicles[side]=clav
        arms[side]=outer+lifting
        fore=unit(wr-el)
        upper=unit(el-sh)
        near_wrist=(q-wr)@fore
        bend_axis=unit(fore+upper)
        near_elbow=(q-el)@bend_axis
        wrist=ramp(near_wrist,-.021,.019)
        widths.append(elbow_width(q,outer,near_elbow,sh,el,wr))
        fore_mix=elbow_mix(near_elbow,widths[-1],outer)
        elbow_share=2.*fore_mix*(1.-fore_mix)
        lower=fore_mix**2
        cols[names.index('clavicle'+s)]=clav
        cols[names.index('shoulderSupport'+s)]=lifting
        cols[names.index('upperarm'+s)]=outer*(1.-wrist)*(1.-fore_mix)**2
        cols[names.index('elbowSupport'+s)]=outer*(1.-wrist)*elbow_share
        cols[names.index('forearm'+s)]=outer*(1.-wrist)*lower
        cols[names.index('hand'+s)]=outer*wrist
        digit_weights(g,names,cols,side)
    rest=np.maximum(0.,1.-arms['L']-arms['R']-clavicles['L']-clavicles['R'])
    across=(abs(x)<.009)&(z<.397)&(z>.062)
    bridge=z[across]
    joined=len(bridge)>=6 and crosses_midline(g,across)
    occluded=joined or any(k.startswith('skirt') for k in g.notes)
    tight=False
    if joined:
        width=float(np.quantile(abs(x[(z>.15)&(z<.345)]),.995))
        tight=width<.09
        g.notes['cloth']='Joined legs or very close garment. Inspect stride and knee bends.' if tight else 'Shared garment detected. Inspect stride and knee bends.'
    pooled=bool(np.quantile(y[z<.125],.995)-g.core_y>.188)
    if pooled:
        g.notes['trailing_cloth']='Floor-length geometry behind the legs. Check cape and feet on motion.'
    from bendfield import solve_lower,torso
    trunk=solve_lower(q,g.t,g.legs,occluded,rest,names,cols,pooled,g.core_y)
    p3,p4=[g.normalized(k) for k in ['neck','head']]
    a,b=torso(z)
    c=ramp(z,p3[2]-.055,p3[2]+.008)
    d=ramp(z,p4[2]-.046,p4[2]+.009)
    # Prevent the jaw from stretching during an ordinary head turn.
    d=np.maximum(d,ramp(z,.818,.861)*ramp(p4[1]-y,.012,.045))
    for release in neck_release:
        c*=1.-release
        d*=1.-release
    cols[names.index('pelvis')]=trunk*(1.-a)
    cols[names.index('spine')]=trunk*a*(1.-b)
    cols[names.index('chest')]=trunk*a*b*(1.-c)*(1.-d)
    cols[names.index('neck')]=trunk*c*(1.-d)
    cols[names.index('head')]=trunk*d
    j,w,loss=reduce_cols(cols,len(q))
    j,w,shoulders=refine(g,names,j,w,widths)
    from pose_fit import refine as refine_poses
    articulation=refine_poses(g,names,j,w)
    counts=np.bincount(j.ravel(),weights=w.ravel(),minlength=len(names))
    for role,mass in zip(names,counts):
        # A shared panel spends both sides' four slots on the half bends.
        if role.startswith(('kneeQuarterSupport','kneeThreeQuarterSupport')) and names.index(role) not in cols:
            continue
        if mass<.25:g.issues[role]='Little or no skin influence'
    g.stats=dict(max_discarded_mass=loss,weight_sum_max_error=float(np.abs(w.sum(1)-1.).max()),weighted_vertices=dict(zip(names,counts)),welded_points=len(q))
    g.stats['shoulders']=shoulders
    g.stats['articulation']=articulation
    return dict(roles=np.array(names),parent=np.array([names.index(g.guides[k]['parent']) if g.guides[k]['parent'] else -1 for k in names]),world_cm=np.array(list(g.rows.values())),joints=j,weights=w,dense_reach=True)

def layered(g,parts,mapping,fit,out):
    from face_sdk import write_json
    # Map body rows directly. A seam duplicate must receive exactly the same four weights.
    data={};records=[]
    names=list(fit['roles'])
    j,w=fit['joints'],fit['weights']
    tree=None
    for i,part in enumerate(parts):
        tag=f'p{i:02d}_'
        p=(part['position']*100-g.origin)/g.height
        label=part['name'].lower()
        if i in mapping:
            idx=mapping[i]
            J,W=j[idx],w[idx];method='Body correspondence'
        elif np.min(p[:,2])>.852 or (any(k in label for k in ('hair','groom','braid','earring','crown','chignon','lashes','brow','iris','eye ','lid detail','scalp','beard','teeth')) and np.max(p[:,2])>.85):
            J=np.zeros((len(p),4),'u2');W=np.zeros((len(p),4),'f4')
            J[:,0]=names.index('head');W[:,0]=1.
            method='Head attachment'
        elif np.max(p[:,2])<.60 and np.min(p[:,2])>.484 and any(k in label for k in ['belt','buckle','cabochon','clasp']):
            J=np.zeros((len(p),4),'u2');W=np.zeros((len(p),4),'f4')
            J[:,0]=names.index('pelvis');W[:,0]=1.
            method='Hip attachment'
        else:
            if tree is None:tree=cKDTree(g.q)
            # Denser body samples are combined with a soft falloff across the nearest patch.
            chunks=[];ww=[]
            for k in range(0,len(p),24000):
                pts=p[k:k+24000]
                dist,idx=tree.query(pts,k=12,workers=2)
                weights=1./(.000009+dist**2)
                weights/=weights.sum(1,keepdims=True)
                mass=(weights[:,:,None]*w[idx]).reshape(len(pts),-1).astype('f4')
                bones=j[idx].reshape(len(pts),-1)
                m=np.zeros((len(pts),len(names)),'f4')
                np.add.at(m,(np.arange(len(pts))[:,None],bones),mass)
                # Tight legwear uses the same side and bend fields as the underlying
                # legs. A tunic and its embroidery share a continuous bridge at the centre.
                x,y,z=pts.T
                legwear=any(k in label for k in ('trouser','pants','breech','leggings','shorts','tights','stocking','boot','hose'))
                if np.min(z)<.57 and (legwear or np.min(p[:,2])>.295):
                    lo=ramp(z,.582,.508)
                    waist=ramp(z,.511,.645)
                    hip=ramp(z,.562,.435)
                    hip*=1.-ramp(z,.376,.482)*.46*ramp(np.abs(x),.045,.004)
                    if legwear:
                        split=ramp(x,-.010,.010)
                    else:
                        split=ramp(x,-.051,.051)
                        hip=ramp(z,.549,.434)
                    alt={}
                    alt[names.index('pelvis')]=(1.-hip)*(1.-waist)
                    alt[names.index('spine')]=(1.-hip)*waist
                    for s,partmass in [('.L',hip*split),('.R',hip*(1.-split))]:
                        thigh,knee,heel,ball=g.legs[s[1:]]
                        if legwear:
                            ax=unit(unit(knee-thigh)+unit(heel-knee))
                            f=ramp((pts-knee)@ax,-.058,.058)
                            foot=ramp(z-heel[2],.049,-.016)
                            toe=ramp((pts-ball)@unit(ball-heel),-.021,.027)
                            alt[names.index('foot'+s)]=partmass*foot*(1.-toe)
                            alt[names.index('toe'+s)]=partmass*foot*toe
                            distribute(names,alt,[b+s for b in ('thigh','kneeQuarterSupport','kneeSupport','kneeThreeQuarterSupport','shin')],f,partmass*(1.-foot))
                        else:alt[names.index('thigh'+s)]=partmass
                    m*=1.-lo[:,None]
                    for col,q0 in alt.items():m[:,col]+=q0*lo
                # Use a shared continuous field on a close-fitting bodice and its
                # decoration. Nearest surface queries can jump to the inner upper arm.
                if not legwear and np.max(np.abs(p[:,0]))<.16 and np.min(p[:,2])>.292:
                    lower=ramp(z,.514,.574)
                    collar=ramp(z,.776,.846)
                    skull=ramp(z,.828,.883)
                    a=ramp(z,.511,.645)
                    b=ramp(z,.616,.757)
                    weights={}
                    for name,share in [('pelvis',1.-a),('spine',a*(1.-b)),('chest',b*(1.-collar)),('neck',collar*(1.-skull)),('head',skull)]:
                        weights[names.index(name)]=share
                    amount=np.zeros(len(pts))
                    for side,sign in [('L',1),('R',-1)]:
                        sh=g.arms[side][0]
                        high=ramp(z,sh[2]-.096,sh[2]+.020)
                        near=ramp(x*sign,.028,abs(sh[0])+.006)
                        reach=near*high*ramp(z,sh[2]+.105,sh[2]+.032)*ramp(abs(y-sh[1]),.089,.026)
                        amount+=reach
                        cap=ramp(sign*x-.27*(z-sh[2]),abs(sh[0])-.062,abs(sh[0])+.052)
                        weights[names.index('clavicle.'+side)]=reach*(1.-cap)**2
                        weights[names.index('shoulderSupport.'+side)]=reach*2.*cap*(1.-cap)
                        weights[names.index('upperarm.'+side)]=reach*cap**2
                    for role in ('pelvis','spine','chest','neck','head'):weights[names.index(role)]*=1.-amount
                    m*=1.-lower[:,None]
                    for col,dst in weights.items():m[:,col]+=lower*dst
                cj,cw,_=reduce_cols(dict(enumerate(m.T)),len(pts))
                chunks.append(cj);ww.append(cw)
            J=np.vstack(chunks);W=np.vstack(ww);method='Nearest surface patch'
        records.append(dict(name=part['name'],mesh=part['mesh'],primitive=part['primitive'],vertices=len(p),method=method))
        data[tag+'joints']=J;data[tag+'weights']=W
    np.savez(out/'bindings.npz',**data)
    write_json(out/'surfaces.json',records)

def solve(parts,out,locks=None):
    from face_sdk import write_json
    v,t,ix=geometry(parts)
    g=Guides(v,t,locks)
    g.fit()
    if any(k.startswith('contact.') for k in g.notes):
        write_json(out/'landmarks.json',dict(version=4,roles=g.guides,issues=g.issues,review=g.notes,hands=g.hand_notes))
        raise ValueError('Arm or hand connected to clothing. Separate the arm and hand surfaces before fitting. Face only remains available.')
    if locks:
        unknown=set(locks)-set(g.rows)
        if unknown:raise ValueError('Locked guides could not be placed: '+', '.join(sorted(unknown)))
    fit=bind(g)
    np.savez(out/'skin.npz',**fit)
    write_json(out/'landmarks.json',dict(version=4,frame='Source world centimetres. X across, Y back, Z up.',symmetry_plane_x_cm=g.origin[0],origin=g.origin,height=g.height,
                 symmetry=g.symmetry,roles=g.guides,issues=g.issues,review=g.notes,hands=g.hand_notes))
    write_json(out/'weights.json',g.stats)
    write_json(out/'locks-template.json',{n:g.rows[n] for n in g.rows if 'Support' not in n})
    layered(g,parts,ix,fit,out)
    return dict(status='Review' if g.notes or g.issues else 'Fitted',height_cm=g.height,
          main_primitives=list(ix),surfaces=len(parts),faces=len(t),rows=len(v),review=g.notes,issues=g.issues)

