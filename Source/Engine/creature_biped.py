"""Geometry-driven two-legged creature fitting in Studio (X across, -Y front, Z up)."""
import re

import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from anatomy04 import length, smooth, unit


def _ramp(v, lo, hi):
    return smooth((v-lo)/(hi-lo))


def _mid(points, default, trim=.05):
    if len(points)<4:
        # A fallback is often the preceding joint. Callers adjust the
        # returned center, so preserve the original ankle or shoulder.
        return np.array(default, float, copy=True)
    return np.mean(np.quantile(points,[trim,1-trim],axis=0),axis=0)


def _role(part):
    """Respect individual mechanical plates. A generic assembly name isn't a bone."""
    for tag in ('name','material'):
        token=re.sub(r'([a-z])([A-Z])',r'\1 \2',part.get(tag) or '')
        token=' '+' '.join(re.findall('[a-z]+',token.lower()))+' '
        for role,pattern in (
            ('Forearm',r'fore ?arm|lower arm|elbow|ulna'),
            ('UpperArm',r'upper arm|bicep|humerus|pauldron|shoulder'),
            ('Hand',r'hand|finger|fist|palm|thumb|gauntlet|wrist'),
            ('Clavicle',r'clavicle|collarbone'),
            ('Toe',r'toe|toes'),
            ('Foot',r'foot|feet|boot|ankle|heel'),
            ('Shin',r'shin|calf|lower leg|knee|tibia'),
            ('Thigh',r'thigh|upper leg|femur'),
            ('Head',r'head|face|eye|eyes|jaw|helmet|horn|skull|visor|antenna'),
            ('Neck',r'neck'),
            ('Pelvis',r'hips|pelvis|belt'),
            ('Chest',r'chest|thorax|torso|breastplate'),
            ('Spine',r'spine|abdomen|waist')):
            if re.search(r' (?:'+pattern+r') ',token):
                side='L' if re.search(r' (?:l|left) ',token) else 'R' if re.search(r' (?:r|right) ',token) else ''
                return role,side
    return '', ''


def _frame(sample, height, floor, named):
    """Estimate yaw by sagittal reflection. Feet disambiguate front from back."""
    v=sample.copy()
    v[:,2]-=floor
    v/=height
    base=v[(v[:,2]>.10)&(v[:,2]<.80)]
    if len(base)<32:
        raise ValueError('Need an upright biped, including torso and legs.')
    # Avoid fitting a plane to a single asymmetric weapon or ornament.
    if len(base)>4200:
        base=base[::int(np.ceil(len(base)/4200))]
    xy=base[:,:2]
    tree=cKDTree(base)
    def loss(deg):
        radians=np.deg2rad(deg)
        x=np.array([np.cos(radians),np.sin(radians)])
        sx=xy@x
        mid=np.mean(np.quantile(sx,[.025,.975]))
        mirror=base.copy()
        mirror[:,:2]-=2.*(sx-mid)[:,None]*x
        distances=tree.query(mirror)[0]
        # A lateral axis spans the two legs. Front/back reflections alone
        # are ambiguous on low detail, nearly cylindrical characters.
        leg=sx[(base[:,2]>.14)&(base[:,2]<.36)]
        width=np.ptp(np.quantile(leg,[.03,.97])) if len(leg)>3 else 0.
        score=np.minimum(distances,.047).mean()-.012*min(width,.23)
        return score,deg
    best=min(loss(k) for k in range(-90,90,10))[1]
    yaw=min(loss(k) for k in range(best-8,best+9,2))[1]
    if abs(yaw)<=2:yaw=0
    x=np.array([np.cos(np.deg2rad(yaw)),np.sin(np.deg2rad(yaw)),0.])
    z=np.array([0.,0.,1.])
    y=np.cross(z,x)
    depth=v@y
    feet=depth[v[:,2]<.055]
    ankles=depth[(v[:,2]>.075)&(v[:,2]<.135)]
    delta=float(_mid(feet,0.)-_mid(ankles,0.)) if min(len(feet),len(ankles))>3 else 0.
    signed=[]
    center=np.mean(np.quantile(base@x,[.025,.975]))
    for (role,side),p in named:
        if side and role in ('Foot','Shin','Thigh','Hand','Forearm','UpperArm'):
            signed.append((p@x/height-center)*(1 if side=='L' else -1))
    if signed and abs(np.median(signed))>.045:
        reverse=np.median(signed)<0.
        cue='Named sides'
    elif abs(delta)>.007:
        reverse=delta>0.
        cue='Foot projection'
    else:
        reverse=y[1]<0
        cue='Ambiguous feet, assumed standard front'
    return np.stack((-x,-y,z) if reverse else (x,y,z)),cue


def _skeleton(q, named, robot, helmet=None):
    x,y,z=q.T
    # Find where the gap between the legs meets the pelvic shell.
    centerline=z[(abs(x)<.028)&(z>.26)&(z<.64)]
    crotch=np.quantile(centerline,.07) if len(centerline)>12 else .42
    pelvis_z=float(np.clip(crotch+.085,.432,.535))
    high=abs(x[(z>.56)&(z<.86)])
    if len(high)<8 or np.quantile(high,.95)<.115:
        raise ValueError('Cannot separate shoulder and torso surfaces.')
    # The lateral extreme of an A pose is a hand, not a shoulder.
    # Measure the cap above the humerus independently of the arm span.
    cap=z[(abs(x)>.135)&(abs(x)<.21)&(z>.61)&(z<.859)]
    shoulder_z=float(np.clip(np.quantile(cap,.96)-.048,.64,.805)) if len(cap)>8 else .735
    def trunk(level):
        a=q[(abs(z-level)<.025)&(abs(x)<.13)]
        pos=_mid(a,[0.,0.,level],.06)
        pos[0]=0.;pos[2]=level
        return pos
    if helmet is not None:
        # Eight corners can represent a complete box head without a
        # single vertex on its crown centerline.
        head=helmet
        neck_z=np.clip(np.quantile(head[:,2],.01)-.012,.71,.86)
    else:
        center_top=z[(abs(x)<.056)&(z>.77)]
        if len(center_top)<6 or len(q)<512:
            center_top=z[(abs(x)<.125)&(z>.77)]
        if len(center_top)<4:raise ValueError('No central head found.')
        roof=np.quantile(center_top,.998)
        neck_z=np.clip(roof-.204,.71,.86)
        head=q[(z>neck_z)&(z<=roof)&(abs(x)<.105)]
        if len(head)<8:raise ValueError('No distinct head above the shoulders.')
    head_center=_mid(head,[0,0,.9])
    front=np.quantile(head[:,1],.01)
    head_center[1]=min(front+.108,head_center[1])
    head_pivot=trunk(neck_z)
    head_pivot[1]=head_center[1]
    head_pivot[2]=neck_z+.012
    trunk_rows=q[(abs(z-(pelvis_z+shoulder_z)/2)<.045)&(abs(x)<.18)]
    half=np.clip(np.quantile(abs(trunk_rows[:,0]),.86),.066,.155) if len(trunk_rows) else .11
    chest=trunk(shoulder_z-.054)
    waist=trunk(pelvis_z)
    rows={};parents=[]
    def place(role,point,parent):
        rows[role]=np.asarray(point,float)
        parents.append(list(rows).index(parent) if parent else -1)
        return rows[role]
    place('Root',[0.,waist[1],0.],None)
    place('Pelvis',waist,'Root')
    place('Spine',trunk(.49*(shoulder_z+pelvis_z)),'Pelvis')
    place('Chest',chest,'Spine')
    neck=trunk(neck_z-.032)
    neck[1]=.50*(head_center[1]+chest[1])
    place('Neck',neck,'Chest')
    place('Head',head_pivot,'Neck')
    for side,sign in [('L',1.),('R',-1.)]:
        suffix='.'+side
        sx=sign*x
        landmarks={}
        for (name,hint),p in named:
            if hint==side or not hint and sign*p[0]>.04:
                landmarks.setdefault(name,[]).append(p)
        def hint(role,guess):
            return np.median(landmarks[role],axis=0) if role in landmarks else guess
        cap=q[(sx>.05)&(abs(z-shoulder_z)<.038)&(sx<.28)]
        lateral=np.quantile(abs(cap[:,0]),.93) if len(cap)>12 else .18
        shx=np.clip(min(half+.046,lateral-.038),.085,.205)
        sh=np.array([sign*shx,chest[1],shoulder_z])
        sh[1]=_mid(cap,sh)[1]
        if 'UpperArm' in landmarks:
            upper=hint('UpperArm',sh)
            sh=.6*sh+.4*(upper+[0.,0.,.06])
        if 'Neck' in landmarks:sh[2]=min(sh[2],head_pivot[2]-.06)
        place('Clavicle'+suffix,[sh[0]*.33,chest[1],sh[2]],'Chest')
        place('UpperArm'+suffix,sh,'Clavicle'+suffix)
        # Follow the outer shaft in 3D, including outstretched and lowered
        # arms. Exclude the legs before taking distal percentiles.
        band=(sx>max(.11,shx-.037))&(z>max(.21,pelvis_z-.18))&(z<sh[2]+.108)
        band&=(z>pelvis_z+.022)|(sx>.18)
        limb=q[band]
        if len(limb)<8:raise ValueError('No distinguishable arm on '+side+'. Separate the arms and torso.')
        distal=length(limb-sh)+.32*abs(limb[:,0])
        near_tip=limb[distal>=np.quantile(distal,.93)]
        tip=hint('Hand',_mid(near_tip,sh+[sign*.12,0.,-.32]))
        axis=unit(tip-sh)
        distance=(limb-sh)@axis
        last=max(.13,np.quantile(distance,.985))
        def section(f):
            center=sh+axis*f*last
            group=limb[(abs(distance-f*last)<.025)&(length(limb-center)<.098)]
            return _mid(group,center,.08)
        elbow=section(.33 if robot else .37);wrist=section(.695)
        if 'UpperArm' in landmarks and 'Forearm' in landmarks:
            elbow=(hint('UpperArm',elbow)+hint('Forearm',elbow))*.5
        if 'Forearm' in landmarks and 'Hand' in landmarks:
            wrist=(hint('Hand',wrist)+hint('Forearm',wrist))*.5
        place('Forearm'+suffix,elbow,'UpperArm'+suffix)
        place('Hand'+suffix,wrist,'Forearm'+suffix)
        def leg(h,default):
            region=q[(sx>.012)&(sx<.24)&(abs(z-h)<.024)]
            c=_mid(region,default)
            c[2]=h
            return c
        hip=leg(pelvis_z-.082,[sign*.074,waist[1],0.])
        hip[2]=pelvis_z-.009
        knee=leg(pelvis_z*.58,[hip[0],hip[1]-.018,0.])
        ankle=leg(.098,[knee[0],hip[1],0.])
        ankle[2]=.074
        toe=leg(.026,ankle)
        toe[1]=min(ankle[1]-.053,toe[1]-.045)
        if 'Shin' in landmarks and 'Thigh' in landmarks:
            knee=(hint('Shin',knee)+hint('Thigh',knee))*.5
        if 'Foot' in landmarks:
            foot=hint('Foot',ankle)
            ankle[:2]=.45*foot[:2]+.55*ankle[:2]
        place('Thigh'+suffix,hip,'Pelvis')
        place('Shin'+suffix,knee,'Thigh'+suffix)
        place('Foot'+suffix,ankle,'Shin'+suffix)
        place('Toe'+suffix,toe,'Foot'+suffix)
    bounds=np.quantile(head,[.01,.99],axis=0)
    bounds[1,1]=min(bounds[1,1],front+.22)
    return rows,np.array(parents,dtype='i4'),bounds

def _weights(p,rows,names,robot):
    x,y,z=p.T
    w=np.zeros((len(p),len(rows)),'f4')
    def put(k,value):w[:,names.index(k)]=value
    arm_share=np.zeros(len(p))
    pelvis=rows['Pelvis'][2]
    for s,sign in [('.L',1),('.R',-1)]:
        shoulder,elbow,wrist=[rows[k+s] for k in ('UpperArm','Forearm','Hand')]
        upper,fore=unit(elbow-shoulder),unit(wrist-elbow)
        along=(p-shoulder)@upper
        lower=(p-elbow)@fore
        d1=length(p-shoulder-np.clip(along,0.,length(elbow-shoulder))[:,None]*upper)
        d2=length(p-elbow-np.clip(lower,0.,length(wrist-elbow)+.18)[:,None]*fore)
        radius=np.clip(.35*length(elbow-shoulder),.043,.083)
        # Sleeve/arm territory follows the shaft, while a clavicle-to-cap
        # transition shares the moving shoulder with the upper chest.
        sx=x*sign
        collar=_ramp(sx,.018,abs(shoulder[0])+.026)*_ramp(abs(z-shoulder[2]),.125,.022)
        collar*=_ramp(abs(y-shoulder[1]),.165,.066)
        region=_ramp(sx,abs(shoulder[0])-.035,abs(shoulder[0])+.016)
        region*=_ramp(np.minimum(d1,d2),radius+.058,radius)
        region*=_ramp(z,shoulder[2]+.137,shoulder[2]+.045)
        region=np.maximum(region,_ramp(sx,.20,.276)*_ramp(z,shoulder[2]+.12,shoulder[2]+.05))
        # Broad paws can stick out past the arm in plan. The lateral
        # extension is only for the hand and its distal claws.
        region*=_ramp(z,.11,.20)
        arm=np.maximum(collar,region)
        if robot:
            arm*=_ramp(z,rows['Head'][2]+.005,rows['Neck'][2]-.006)
        else:
            # The back of a heavily muscled arm can lie well beyond its
            # shaft radius. Blend the whole deltoid into the torso across
            # a wider band, returning to the shaft below the armpit.
            sideband=_ramp(sx,abs(shoulder[0])-.071,abs(shoulder[0])+.051)
            sideband*=_ramp(z,shoulder[2]+.155,shoulder[2]+.025)
            blend=_ramp(z,shoulder[2]-.31,shoulder[2]-.18)
            arm=(1.-blend)*arm+blend*np.maximum(collar,sideband)
            # Leaning forward brings the entire jaw in front of the collar.
            muzzle=_ramp(rows['Head'][1]-y,-.075,0.)*_ramp(z,rows['Head'][2]-.072,rows['Head'][2]+.009)
            arm*=1.-muzzle*_ramp(sx,.177,.095)
        arm_share+=arm
        lift=_ramp(sx,abs(shoulder[0])-.04,abs(shoulder[0])+.042)
        lift=np.maximum(lift,_ramp(along,.012,.091))
        width=.023 if robot else .057
        bend=_ramp((p-elbow)@unit(upper+fore),-width,width)
        hand=_ramp((p-wrist)@fore,-width*.65,width*.65)
        put('Clavicle'+s,arm*(1-lift))
        put('UpperArm'+s,arm*lift*(1-bend))
        put('Forearm'+s,arm*lift*bend*(1-hand))
        put('Hand'+s,arm*lift*bend*hand)
    core=np.maximum(0.,1.-arm_share)
    legs=core*_ramp(z,pelvis+.03,pelvis-.08)
    split=_ramp(x,-.017,.017)
    for s,mass in [('.L',legs*split),('.R',legs*(1.-split))]:
        knee,ankle,toe=[rows[k+s] for k in ('Shin','Foot','Toe')]
        width=.027 if robot else .055
        bend=_ramp(z,knee[2]+width,knee[2]-width)
        shoe=_ramp(z,ankle[2]+.031,ankle[2]-.019)
        tip=_ramp(y,toe[1]+.02,toe[1]-.02)
        put('Thigh'+s,mass*(1.-bend))
        put('Shin'+s,mass*bend*(1.-shoe))
        put('Foot'+s,mass*bend*shoe*(1.-tip))
        put('Toe'+s,mass*bend*shoe*tip)
    trunk=core-legs
    a=_ramp(z,pelvis,rows['Spine'][2]+.023)
    b=_ramp(z,rows['Spine'][2],rows['Chest'][2]+.025)
    # Protect the protruding snout of a hunched monster while leaving the
    # much higher rear shoulder free to follow the chest.
    local=z if robot else z+np.clip(rows['Head'][1]-y,-.16,.14)*.36
    c=_ramp(local,rows['Neck'][2]-.039,rows['Neck'][2]+.004)
    d=_ramp(local,rows['Head'][2]-.037,rows['Head'][2]+.012)
    if not robot:
        # Leave the broad rear shoulder on the trunk, preserving the horn tips.
        release=_ramp(y-rows['Head'][1],.036,.213)
        release*=_ramp(z,rows['Head'][2]+.177,rows['Head'][2]+.025)
        c*=1.-release
    put('Pelvis',trunk*(1.-a))
    put('Spine',trunk*a*(1.-b))
    put('Chest',trunk*a*b*(1.-c))
    put('Neck',trunk*a*b*c*(1.-d))
    put('Head',trunk*a*b*c*d)
    ids=np.argsort(-w,axis=1,kind='stable')[:,:4].astype('u2')
    weights=np.take_along_axis(w,ids,axis=1)
    weights/=weights.sum(1,keepdims=True)
    ids[weights==0.]=0
    return ids,weights


def _hard_parts(p,tri,role,side,names,j,w):
    """Bind named plates or small independent mechanical shells as rigid pieces."""
    if role and role in names:
        j[:]=0;w[:]=0.;j[:,0]=names.index(role);w[:,0]=1.
        return 1
    if role and role+'.L' in names and (side or np.min(p[:,0])>-.015 or np.max(p[:,0])<.015):
        suffix=side or ('L' if p[:,0].mean()>0 else 'R')
        j[:]=0;w[:]=0.;j[:,0]=names.index(role+'.'+suffix);w[:,0]=1.
        return 1
    # Reconnect split UV and flat-normal rows for topology analysis only.
    code=np.rint((p-p.min(0))*100000).astype('i8')
    key=(code[:,0]<<40)+(code[:,1]<<20)+code[:,2]
    _,inv=np.unique(key,return_inverse=True)
    t=inv[tri]
    graph=coo_matrix((np.ones(2*len(t),'u1'),(t[:,:2].ravel(),t[:,1:].ravel())),shape=(inv.max()+1,)*2)
    count,component=connected_components(graph,directed=False)
    which=component[inv]
    if count>50000:
        # Pathological all-triangle soups should not allocate a dense
        # component-by-joint table for every render row.
        return 0
    lo=np.full((count,3),np.inf);hi=-lo.copy()
    np.minimum.at(lo,which,p);np.maximum.at(hi,which,p)
    compact=np.ptp(np.stack([lo,hi]),axis=0).max(1)<.315
    strength=np.zeros((count,len(names)))
    for k in range(4):np.add.at(strength,(which,j[:,k]),w[:,k])
    strongest=strength.argmax(1)
    use=compact[which]
    j[use]=0;w[use]=0.
    j[use,0]=strongest[which[use]];w[use,0]=1.
    return int(compact.sum())


def solve(parts,profile):
    if profile not in ('monster','robot'):raise ValueError('Choose monster or robot.')
    if not parts:raise ValueError('No biped geometry found.')
    sample=np.vstack([p['position'][::max(1,len(p['position'])//60000)] for p in parts])
    if not np.isfinite(sample).all():raise ValueError('Invalid body points.')
    floor,top=np.quantile(sample[:,2],[.001,.999])
    height=top-floor
    if height<1.e-6 or np.ptp(sample[:,0])+np.ptp(sample[:,1])<.15*height:
        raise ValueError('Expected an upright biped in Y-up GLB coordinates.')
    # A whole fused robot can be sold under a component-like name.
    labels=[_role(part) if np.ptp(part['position'][:,2])<height*.56 else ('','') for part in parts]
    named=[(label,_mid(part['position'],[0.,0.,0.])) for label,part in zip(labels,parts) if label[0]]
    axes,cue=_frame(sample,height,floor,named)
    local=sample@axes.T
    center=_mid(local[(local[:,2]>floor+.12*height)&(local[:,2]<floor+.4*height)],np.mean(local,0),.03)
    center[2]=floor
    q=(local-center)/height
    named=[(label,(p@axes.T-center)/height) for label,p in named]
    helmet=None
    if profile=='robot':
        for part,(role,_) in zip(parts,labels):
            if role!='Head':continue
            shell=(part['position']@axes.T-center)/height
            span=np.ptp(shell,axis=0)
            if (len(shell)>=8 and .085<span[2]<.35 and .07<span[0]<.35
                    and np.median(shell[:,2])>.78 and abs(np.median(shell[:,0]))<.055):
                if helmet is None or span[2]>np.ptp(helmet[:,2]):helmet=shell
    rows,parents,bounds=_skeleton(q,named,profile=='robot',helmet)
    names=list(rows)
    points=(np.array(list(rows.values()))*height+center)@axes*100.
    rigid=0
    bindings={}
    for i,(part,(role,side)) in enumerate(zip(parts,labels)):
        p=(part['position']@axes.T-center)/height
        blocks=[_weights(p[a:a+50000],rows,names,profile=='robot') for a in range(0,len(p),50000)]
        j,w=[np.vstack(x) for x in zip(*blocks)]
        if profile=='robot':
            rigid+=_hard_parts(p,part['triangles'],role,side,names,j,w)
        if not np.isfinite(w).all() or np.max(abs(w.sum(1)-1.))>1.e-6:
            raise ValueError('Invalid biped skinning weights')
        tag=f'p{i:02d}_'
        bindings[tag+'joints']=j;bindings[tag+'weights']=w
    fit=dict(roles=np.array(names),world_cm=points,parent=parents,axes=axes,
             face_bounds=bounds*height+center,orientation=cue,rigid_parts=rigid)
    return fit,bindings
