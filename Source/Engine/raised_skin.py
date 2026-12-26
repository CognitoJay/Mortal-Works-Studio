"""Local, pose-driven relief for paired grooves where a dense chest meets the arm.

The exported skin and basis stay unchanged. Work on a welded patch so that
the same offset follows both sides of a UV split. All distances are fractions
of standing height, computed from the imported mesh and joint frame.
"""
import numpy as np

def norm(x):
    return np.linalg.norm(x,axis=-1)

def unit(x):
    return x/np.maximum(norm(x),1.e-13)[:,None]

def ramp(x,a,b):
    u=np.clip((x-a)/(b-a),0.,1.)
    return u*u*(3.-2.*u)

def weld(v):
    # Share a correction across *near* seams as well as exact duplicates.
    # The original positions and render indices remain independent.
    from mathutils.kdtree import KDTree
    tree=KDTree(len(v))
    for i,p in enumerate(v):tree.insert(p,i)
    tree.balance()
    links=np.arange(len(v))
    def root(i):
        while links[i]!=i:
            links[i]=links[links[i]]
            i=links[i]
        return i
    for i,p in enumerate(v):
        for _,j,_ in tree.find_range(p,.000082):
            if j<i:
                a,b=root(i),root(j)
                if a!=b:links[max(a,b)]=min(a,b)
    keys=np.array([root(i) for i in range(len(v))])
    _,src,ids=np.unique(keys,return_index=True,return_inverse=True)
    return src,ids

def diffuse(v,values,width):
    from mathutils.kdtree import KDTree
    tree=KDTree(len(v))
    for i,r in enumerate(v):tree.insert(r,i)
    tree.balance()
    i=[];j=[];dist=[]
    for k,r in enumerate(v):
        for _,p,d in tree.find_range(r,2.9*width):
            i.append(k);j.append(p);dist.append(d)
    w=np.exp(-.5*(np.array(dist)/width)**2)
    w/=np.bincount(i,w)[i]
    return np.stack([np.bincount(i,w*x) for x in values[j].T],axis=1)

def relief(p,t,upper,center,sign,obj,affine):
    width=sign*(upper[0]-center[0])
    if width<.106 or width>.154:return
    local=p-upper
    x=local[:,0]*sign
    y=local[:,1]
    z=local[:,2]
    # Front face of the crease immediately inside the joint.
    r=np.sqrt(((x+.031)/.026)**2+((z+.008)/.033)**2+((y+.044)/.035)**2)
    weight=ramp(r,1.24,.62)*ramp(y,-.014,-.026)
    touched=np.min(r[t],axis=1)<1.60
    if np.sum(touched)<2200:return
    ids,back=np.unique(t[touched].ravel(),return_inverse=True)
    faces=back.reshape(-1,3)
    src,idx=weld(p[ids])
    v=p[ids[src]].astype(float)
    tri=idx.ravel()[faces]
    tri=tri[(np.diff(np.sort(tri,axis=1),axis=1)>0).all(1)]
    W=weight[ids[src]]
    e=np.unique(np.sort(tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
    a,b=e[e[:,0]!=e[:,1]].T
    i,j=np.r_[a,b],np.r_[b,a]
    length=norm(v[i]-v[j])
    typical=float(np.median(length))
    if typical>.0027 or typical<1.e-6:return
    s=1./np.maximum(length,.00046)
    s*=ramp(length,.006,.003)
    s/=np.maximum(np.bincount(i,s,minlength=len(v))[i],1.e-9)
    def relax(p):
        d=(p[j]-p[i])*s[:,None]
        return np.column_stack([np.bincount(i,vals,minlength=len(v)) for vals in d.T])
    soft=v.copy()
    for k in range(94):
        soft+=.48*relax(soft)
    def normals(z):
        a,b,c=z[tri].transpose(1,0,2)
        return np.cross(b-a,c-a)
    n=normals(soft)
    normal=np.zeros_like(v)
    for rows in tri.T:np.add.at(normal,rows,n)
    normal=unit(normal)
    offset=(normal*(soft-v)).sum(1)
    delta=normal*offset[:,None]
    # Limit smoothing of the adjacent deltoid surface.
    delta*=np.minimum(1.,.00186/np.maximum(norm(delta),1.e-10))[:,None]
    delta*=W[:,None]*1.21
    deep=abs(offset)*W
    if np.sum(deep>.00044)<30 or typical>.00205:return
    delta=diffuse(v,delta,.00072)
    delta=clamp_patch(v,tri,delta,.38,.050,96)
    posed,matrix=projected_patch(obj,v,ids[src],affine)
    delta=pose_limit(v,tri,posed,matrix,delta)
    raw,mats=projected_patch(obj,p[ids],ids,affine)
    delta=protect_slivers(p[ids],faces,raw,mats,delta,idx.ravel())
    if not np.isfinite(delta).all() or norm(delta).max()>.0025:return
    return ids,delta[idx.ravel()],dict(rows=int((norm(delta)>.00001).sum()),
        peak_fraction=float(norm(delta).max()),median_edge=float(typical))

def clamp_patch(v,tri,delta,cap=.30,thin=.125,cycles=28):
    # Bound the change along the longest side and along the altitude of
    # each triangle. A narrow UV split needs a much tighter limit across
    # the sliver than along the neighbouring edge. Project simultaneously.
    edges=norm(v[tri]-v[tri[:,[1,2,0]]])
    i=edges.argmax(1)
    index=np.take_along_axis(tri,(i[:,None]+np.arange(3))%3,axis=1)
    a,b,c=v[index].transpose(1,0,2)
    line=b-a
    size=norm(line)
    u=np.sum(line*(c-a),axis=1)/np.maximum(size**2,1.e-15)
    altitude=norm(c-a-u[:,None]*line)
    top=np.repeat(np.array([[-1.,1.,0.]]),len(i),axis=0)
    coef=np.vstack([top,np.column_stack([u-1.,-u,np.ones(len(i))])])
    bound=np.r_[cap*size,np.clip(2.8*altitude/np.maximum(size,1.e-10),thin,cap)*altitude]
    ids=np.vstack([index,index])
    weight=coef/np.sum(coef**2,axis=1,keepdims=True)
    d=delta.copy()
    for _ in range(cycles):
        val=np.einsum('ij,ijk->ik',coef,d[ids])
        mag=norm(val)
        flag=mag>bound+1.e-9
        if not flag.any():break
        points=ids[flag].ravel()
        diff=val[flag]*(bound[flag]/mag[flag]-1.)[:,None]
        measure=weight[flag,:,None]*diff[:,None]
        acc=np.bincount(points,minlength=len(d))
        np.add.at(d,points,measure.reshape(-1,3)/acc[points,None])
    return d

def pose_limit(v,tri,posed,matrix,delta,cycles=40):
    # Project violations in the raised pose back through the skin map.
    # The first bound uses oriented area to keep strips turning outward.
    # Cap the actual unsigned expansion separately.
    a,b,c=v[tri].transpose(1,0,2)
    orig=np.cross(b-a,c-a)
    area=norm(orig)
    a,b,c=posed[tri].transpose(1,0,2)
    n0=np.cross(b-a,c-a)
    before=norm(n0)
    n0=unit(n0)
    lower=np.minimum(.69*area,.999*before)
    upper=np.maximum(1.72*area,1.02*before)
    d=delta.copy()
    for _ in range(cycles):
        q=posed+np.einsum('nij,nj->ni',matrix,d)
        u=q[tri]
        n=np.cross(u[:,1]-u[:,0],u[:,2]-u[:,0])
        length=norm(n)
        dt=np.sum(n*n0,axis=1)
        low=dt<lower
        high=length>upper
        active=(low|high)&(area>1.e-11)
        if not active.any():break
        target=np.where(low,lower-dt,upper-length)[active]
        direction=np.where(low[:,None],n0,n/np.maximum(length,1.e-13)[:,None])[active]
        changed=u[active]
        g=np.cross(changed[:,[1,2,0]]-changed[:,[2,0,1]],direction[:,None])
        g=np.einsum('ntab,nta->ntb',matrix[tri[active]],g)
        update=target/np.maximum(np.sum(g*g,axis=(1,2)),1.e-14)
        change=g*update[:,None,None]
        ids=tri[active].ravel()
        acc=np.bincount(ids,minlength=len(v))
        np.add.at(d,ids,.94*change.reshape(-1,3)/acc[ids,None])
    return d

def reach(rig,side,sign,width):
    """Actual reach from the fitted clavicle and upper-arm pivots."""
    def head(name):
        return np.array(rig.data.bones[name+'.'+side].head_local)/width
    upper=head('upperarm')
    arm=head('forearm')-upper
    home=np.rad2deg(np.arctan2(abs(arm[0]),-arm[2]))
    if home>56. or norm(arm)<.10:return
    total=np.clip(164.-home,49.,150.)
    collar=min(42.,.38*total)
    def yrot(angle):
        t=np.deg2rad(-sign*angle)
        c,s=np.cos(t),np.sin(t)
        return np.array([[c,0.,s],[0.,1.,0.],[-s,0.,c]])
    affine={}
    r=yrot(collar)
    d=head('clavicle')-r@head('clavicle')
    affine['clavicle.'+side]=(r,d)
    for role,angle in [('upperarm',total),('shoulderSupport',(collar+total)*.5)]:
        M=yrot(angle)
        affine[role+'.'+side]=(M,(r-M)@head(role)+d)
    for role in ['forearm','elbowSupport','hand']:
        affine[role+'.'+side]=affine['upperarm.'+side]
    return affine

def projected_patch(obj,coords,indices,affine):
    transform=np.zeros((len(indices),3,3))
    move=np.zeros((len(indices),3))
    lookup={g.index:affine.get(g.name,(np.eye(3),np.zeros(3))) for g in obj.vertex_groups}
    for i,k in enumerate(indices):
        for slot in obj.data.vertices[int(k)].groups:
            R,d=lookup[slot.group]
            transform[i]+=slot.weight*R
            move[i]+=slot.weight*d
    return np.einsum('nij,nj->ni',transform,coords)+move,transform

def register_driver(key,rig,side):
    # Cosines relative to the spine and collar axis follow from squared
    # distances between bone heads. Use the projection onto their plane
    # to reduce relief on forward and backward reaches. Suppress the key
    # on inward reaches. World-space distances also work during IK.
    driver=key.driver_add('value').driver
    driver.type='SCRIPTED'
    other='R' if side=='L' else 'L'
    E,S,P,N='forearm.'+side,'upperarm.'+side,'pelvis','neck'
    L,R='clavicle.'+side,'clavicle.'+other
    pairs=[(E,P),(E,N),(S,P),(S,N),(E,R),(E,L),(S,R),(S,L),
           (L,P),(L,N),(R,P),(R,N),(E,S),(L,R),(N,P)]
    for label,pair in zip('abcdefghijkluxz',pairs):
        var=driver.variables.new()
        var.name=label
        var.type='LOC_DIFF'
        for target,bone in zip(var.targets,pair):
            target.id=rig
            target.bone_target=bone
            target.transform_space='WORLD_SPACE'
    weight=driver.variables.new()
    weight.name='t'
    weight.type='SINGLE_PROP'
    weight.targets[0].id=rig
    weight.targets[0].data_path='["Shoulder crease relief"]'
    # Let p, q and r equal 2 times the arm/spine, arm/collar and
    # spine/collar dot products. The last factor is the squared length
    # of the projected unit arm via the inverse 2x2 Gram matrix.
    # Inline arithmetic fits Blender's restricted expression evaluator.
    p='(a*a-b*b-c*c+d*d)'
    q='(e*e-f*f-g*g+h*h)'
    r='i*i-j*j-k*k+l*l'
    driver.expression=(f't*max(0,min(1,({p}/(2*u*z)-.12)/.76,{q}/(.35*u*x),'
                       f'(.13-sqrt(1.0001-(pow({p}*x,2)+pow({q}*z,2)-{p}*{q}*({r}))'
                       f'/(u*u*(4*x*x*z*z-pow({r},2)))))/.07))')

def attach(rig,meshes):
    if len(meshes)!=1:return {}
    obj=meshes[0]
    mesh=obj.data
    if mesh.shape_keys or len(mesh.vertices)<145000:return {}
    if not all(np.allclose(o.matrix_world,np.eye(4),atol=1.e-6) for o in [rig,obj]):return {}
    if not all(stem+'.'+side in rig.data.bones for side in 'LR' for stem in
               ('upperarm','clavicle','forearm','shoulderSupport')):return {}
    co=np.empty((len(mesh.vertices),3),'f4')
    mesh.vertices.foreach_get('co',co.ravel())
    height=float(np.ptp(co[:,2]))
    if not .10<height<12.:return {}
    def head(name):
        return np.array(rig.data.bones[name].head_local)/height
    center=head('pelvis')
    collar=head('clavicle.L')-head('clavicle.R')
    spine=head('neck')-center
    if norm(collar)<.015 or norm(spine)<.1:return {}
    if norm(np.cross(collar,spine))<.60*norm(collar)*norm(spine):return {}
    if min(abs(head('upperarm.'+side)[0]-center[0]) for side in 'LR')<.106:return {}
    p=co.astype(float)/height
    mesh.calc_loop_triangles()
    t=np.empty((len(mesh.loop_triangles),3),'i4')
    mesh.loop_triangles.foreach_get('vertices',t.ravel())
    corrections={}
    stats={}
    for side,sign in [('L',1.),('R',-1.)]:
        affine=reach(rig,side,sign,height)
        if affine is None:return {}
        result=relief(p,t,head('upperarm.'+side),center,sign,obj,affine)
        if result is None:return {}
        idx,delta,report=result
        stats[side]=report
        corrections[side]=(idx,delta)
    rig['Shoulder crease relief']=1.
    rig.id_properties_ui('Shoulder crease relief').update(min=0.,max=1.,soft_min=0.,soft_max=1.,
        description='Softens small front shoulder folds during high reaches. Set to 0 for the plain exported skin.')
    obj.shape_key_add(name='Basis',from_mix=False)
    for side,(idx,delta) in corrections.items():
        key=obj.shape_key_add(name='Arm lift.'+side,from_mix=False)
        out=co.copy()
        out[idx]+=delta*height
        key.data.foreach_set('co',out.ravel())
        register_driver(key,rig,side)
    mesh.update()
    rig.update_tag()
    import forward_skin
    forward=forward_skin.attach(rig,meshes)
    if forward:stats["forward"]=forward
    return stats

def protect_slivers(v,tri,posed,matrix,delta,group):
    # Welded rows share the correction, but they may have slightly
    # different rest coordinates. Recheck each original render triangle.
    a,b,c=v[tri].transpose(1,0,2)
    area=norm(np.cross(b-a,c-a))
    a,b,c=posed[tri].transpose(1,0,2)
    base=np.cross(b-a,c-a)
    before=norm(base)
    d=delta.copy()
    for _ in range(18):
        q=posed+np.einsum('nij,nj->ni',matrix,d[group])
        points=q[tri]
        n=np.cross(points[:,1]-points[:,0],points[:,2]-points[:,0])
        after=norm(n)
        low=(after<.555*area)&(after<.991*before)
        high=(after>1.87*area)&(after>1.013*before)
        flag=(low|high)&(area>1.e-11)
        if not flag.any():break
        required=np.where(low,np.minimum(.57*area,before),np.maximum(1.84*area,before))
        x=points[flag]
        grad=np.cross(x[:,[1,2,0]]-x[:,[2,0,1]],unit(n[flag])[:,None])
        g=np.einsum('ntab,nta->ntb',matrix[tri[flag]],grad)
        factor=(required-after)[flag]/np.maximum(np.sum(g*g,(1,2)),1.e-18)
        update=g*factor[:,None,None]
        ids=group[tri[flag].ravel()]
        count=np.bincount(ids)
        np.add.at(d,ids,.92*update.reshape(-1,3)/count[ids,None])
    return d
