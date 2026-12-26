"""Keep independent knuckles inside the hand and derive flexion in its own frame."""
import numpy as np
from scipy.spatial.transform import Rotation

def unit(x):
    return x/max(np.linalg.norm(x),1.e-10)

def surface(near,x):
    # Closest point on any face interior or boundary segment of the local mesh.
    t=near-x
    a,b,c=t[:,0],t[:,1],t[:,2]
    n=np.cross(b-a,c-a)
    n/=np.maximum(np.linalg.norm(n,axis=1)[:,None],1.e-12)
    dot=lambda u,v:(u*v).sum(-1)
    closest=n*dot(a,n)[:,None]
    d=dot(closest,closest)
    e=t[:,[1,2,0]]-t
    d[(dot(np.cross(e,-t),n[:,None,:])<0).any(1)]=np.inf
    k=d.argmin()
    loc=t+e*np.clip(-dot(e,t)/np.maximum(dot(e,e),1.e-15),0.,1.)[:,:,None]
    dist=dot(loc,loc)
    i,j=np.unravel_index(dist.argmin(),dist.shape)
    r,m=(closest[k],n[k]) if d[k]<dist[i,j] else (loc[i,j],n[i])
    length=np.linalg.norm(r)
    return length if r@m>=0 else -length,x+r,m

def winding(tri,x):
    y=tri-x
    y/=np.maximum(np.linalg.norm(y,axis=2)[:,:,None],1.e-10)
    a,b,c=y[:,0],y[:,1],y[:,2]
    van=np.sum(a*np.cross(b,c),axis=1)
    den=1.+np.sum(a*b+b*c+c*a,axis=1)
    return np.arctan2(van,den).sum()/(2.*np.pi)

def settle_thumb(tri,points):
    # A deep base followed by a sharply tapered shaft can put the pivot
    # behind the glove cuff. Advance it only inside the measured shaft.
    a,b,_=points
    length=np.linalg.norm(b-a)
    if length<.008:return None
    near=tri[(np.sum((tri-(a+b)*.5)**2,axis=2)<(.5*length+.018)**2).any(axis=1)]
    area=np.linalg.norm(np.cross(near[:,1]-near[:,0],near[:,2]-near[:,0]),axis=1)
    near=near[area>1.e-13]
    if not len(near):return None
    root,_,normal=surface(near,a)
    axis=(b-a)/length
    if root<.34*length or axis@normal<.72:return None
    depth,_,_=surface(near,b)
    if depth<=0. or depth>.5*root:return None
    position=a+axis*min(.23*length,.42*root)
    if surface(near,position)[0]<.5*root or abs(winding(tri,position))<.7:return None
    return position

def refine(g,side):
    # A root projected back from a curved web can fall outside the hand.
    # Restrict changes to independent, observed shafts. A shared grasp pivot
    # can legitimately be between two fingers. Never alter a locked chain.
    suffix='.'+side
    if 'thumb1'+suffix not in g.rows:return
    wrist=g.normalized('hand'+suffix)
    mask=np.sum((g.q-wrist)**2,axis=1)<.17**2
    tri=g.q[g.t[mask[g.t].all(1)]]
    for digit in ('thumb','index','middle','ring','pinky','extra'):
        keys=[digit+str(i)+suffix for i in (1,2,3)]
        if any(k not in g.rows or k in g.overrides for k in keys):continue
        points=[g.normalized(k)for k in keys]
        changed=False
        for i in (0,1):
            first=points[i]
            second=points[i+1]
            near=tri[np.any(np.sum((tri-first)**2,axis=2)<.018**2,axis=1)]
            if not len(near):continue
            area=np.linalg.norm(np.cross(near[:,1]-near[:,0],near[:,2]-near[:,0]),axis=1)
            near=near[area>1.e-13]
            if not len(near):continue
            inside,edge,normal=surface(near,first)
            if inside>=.0012 or inside<-.009 or abs(winding(tri,first))>.68:continue
            score=inside
            best=first
            for trial in (edge-normal*.0028,.68*first+.32*second,
                          .85*first+.15*wrist,.65*first+.25*second+.10*wrist):
                delta=np.linalg.norm(trial-first)
                if delta>.009 or np.linalg.norm(trial-second)<.004:continue
                if i and np.linalg.norm(trial-points[0])<.004:continue
                depth,_,_=surface(near,trial)
                quality=min(.0036,depth)-.13*delta
                if depth>.001 and quality>score and abs(winding(tri,trial))>.65:
                    score=quality
                    best=trial
            if best is not first:
                points[i]=best
                changed=True
        if digit=='thumb':
            trial=settle_thumb(tri,points)
            if trial is not None:
                points[0]=trial
                changed=True
        if not changed:continue
        parent='hand'+suffix
        for k,c in zip(keys,points):
            g.record(k,parent,c,'Observed finger shaft and joint clearance')
            parent=k
        paths=g.hand_notes[side].get('digit_paths',{})
        if digit in paths:paths[digit][:3]=[v.tolist()for v in points]

def controls(names,pts,side):
    s='.'+side
    sign=1. if side=='L' else -1.
    def p(name):return pts[names.index(name+s)]
    digits=[d for d in ('index','middle','ring','pinky','extra') if d+'1'+s in names]
    if any(d not in digits for d in ('index','middle','pinky')):return {}
    if any(d+str(i)+s not in names for d in ['thumb',*digits] for i in (1,2,3)):return {}
    roots=np.array([p(d+'1')for d in digits])
    center=roots.mean(0)
    wrist=p('hand')
    long=unit(center-wrist)
    radial=p('index1')-p('pinky1')
    radial=unit(radial-long*(long@radial))
    palm=unit(np.cross(long,radial))*sign
    if np.linalg.norm(palm)<.9 or np.linalg.norm(center-wrist)<1.e-8:return {}

    def path(d,axis,degrees,shares):
        # Sample both ends and the middle of each phalanx as the hand
        # closes. Every local rotation of this digit uses the same hinge.
        xyz=np.array([p(d+str(i)) for i in (1,2,3)])
        ray=np.diff(np.vstack((xyz,xyz[2]+.78*(xyz[2]-xyz[1]))),axis=0)
        angles=np.outer((0.,.50,.75,.91,1.),np.cumsum(shares))*degrees
        R=Rotation.from_rotvec(axis[None]*np.radians(angles.reshape(-1,1))).as_matrix().reshape(5,3,3,3)
        v=np.einsum('tijk,ik->tij',R,ray)
        center=xyz[0]+np.cumsum(v,axis=1)
        samples=np.concatenate((center-.45*v,center),axis=1)
        rows=[(d+str(i)+s,axis,degrees*w) for i,w in enumerate(shares,1)]
        return samples,rows

    options={}
    regularity={}
    for d in digits:
        a,b,c=[p(d+str(i)) for i in (1,2,3)]
        ray=unit(c-a)
        pre=np.degrees(np.arctan2(ray@palm,ray@long))
        # A finger already arced into the palm needs less additional bend.
        angle=np.clip(145.-.45*pre,112.,142.)
        options[d]=[];regularity[d]=[]
        for bias in (0.,.10,-.10,.18,-.18,.24):
            direction=unit(long+.40*radial*(ray@radial))
            axis=unit(np.cross(direction,palm-radial*bias))
            for trim in (0.,12.,24.):
                options[d].append(path(d,axis,angle-trim,(.29,.45,.26)))
                regularity[d].append(.24*bias*bias+.000087*trim*trim)
    a,b,c=[p('thumb'+str(i))for i in (1,2,3)]
    options['thumb']=[];regularity['thumb']=[]
    for k,target in enumerate((.74*palm-.64*radial+.32*long,
                                .94*palm-.34*radial+.24*long,
                                .47*palm-.91*radial+.22*long,
                                palm-.11*radial+.12*long)):
        axis=unit(np.cross(c-a,target))
        if np.linalg.norm(axis)<.9:continue
        for angle in (62.,73.,51.):
            options['thumb'].append(path('thumb',axis,angle,(.42,.36,.22)))
            regularity['thumb'].append(.006*k+.00011*(angle-62.)**2)
    if not options['thumb']:return {}
    # Estimate a clearance radius from the middle phalanx and constrain it
    # by palm length to avoid excessive effects from curled or locked hands.
    radius=np.clip(np.linalg.norm(p('middle3')-p('middle2'))*.68,
                   np.linalg.norm(center-wrist)*.068,np.linalg.norm(center-wrist)*.13)
    samples={d:np.array([positions for positions,_ in options[d]]) for d in options}
    def clearance(a,b):
        # Penalize close approaches for Grip and for a single moving finger.
        # Shapes are options by pose sample by probe point by coordinate.
        A,B=samples[a],samples[b]
        def minimum(A,B):
            sep=A[:,None,:,:,None,:]-B[None,:,:,None,:,:]
            return np.sqrt((sep*sep).sum(-1).min((-1,-2)))
        base=minimum(A[:1,:1],B[:1,:1])[0,0,0]
        span=2.43*radius if a=='thumb' else max(2.05*radius,base*.84)
        def loss(A,B):
            d=minimum(A,B)
            return np.mean(np.maximum(0.,span-d)**2,axis=2)/(radius*radius)
        return 3.*loss(A[:,1:],B[:,1:])+2.*loss(A[:1,:1],B[:,1:])+2.*loss(A[:,1:],B[:1,:1])
    # Condition on the thumb, then minimize the adjacent finger sequence.
    # The cost for each pair discourages converging hinges. Backtrack to
    # recover the joint axes and angles shared by Grip and isolated curls.
    memo=np.array(regularity['thumb'])[:,None]+np.array(regularity['index'])[None]+clearance('thumb','index')
    trace={}
    for left,right in zip(digits,digits[1:]):
        x=np.array([rows[0][1]@palm for _,rows in options[left]])
        y=np.array([rows[0][1]@palm for _,rows in options[right]])
        table=memo[:,:,None]+clearance(left,right)[None,:,:]+3.*(x[:,None]-y[None,:])**2
        trace[right]=table.argmin(1)
        memo=table.min(1)+np.array(regularity[right])[None]
        if right=='middle':memo+=clearance('thumb','middle')
    thumb,k=np.unravel_index(memo.argmin(),memo.shape)
    answer={'thumb'+s:options['thumb'][thumb][1]}
    for d in reversed(digits):
        answer[d+s]=options[d][k][1]
        if d in trace:k=trace[d][thumb,k]
    return answer

def isolated(names,pts,side,rows):
    # A full grip can sweep neighboring fingers sideways together. When
    # only one bends, use the palm plane to keep its neighbors stationary.
    if not rows or not rows[0][0].startswith(('middle','ring','pinky','extra')):return rows
    s='.'+side
    def p(name):return pts[names.index(name+s)]
    roots=[p(d+'1')for d in ('index','middle','ring','pinky','extra')if d+'1'+s in names]
    span=np.mean(roots,axis=0)-p('hand')
    normal=unit(np.cross(span,p('index1')-p('pinky1')))
    lean=0.
    if rows[0][0].startswith('middle') and 'ring1'+s in names:
        # A pre-curled middle finger can pass too close to the stationary
        # ring or index. Only bias toward the free space when every joint
        # of the shaft is off-center in the same direction.
        a,b,c=np.array([[p(d+str(j))for j in (1,2,3)]for d in ('index','middle','ring')])
        radial=unit(np.cross(normal,span))
        width=(a-c)@radial
        curl=unit(b[2]-b[0])@normal*(1 if side=='L' else -1)
        if curl>.35 and np.min(width)>0:
            center=((a+c)*.5-b)@radial/width
            gap=max(0.,np.min(center)-.025)+min(0.,np.max(center)+.025)
            lean=np.clip((curl-.35)/.15,0.,1.)*np.clip(12.*gap,-.105,.105)
    return [(name,unit(axis+normal*(lean-axis@normal)),angle)for name,axis,angle in rows]
