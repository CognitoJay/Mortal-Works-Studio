"""Topology-aware mouth opening. All edits are made to the output copy only."""
from collections import defaultdict
from dataclasses import dataclass
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.ndimage import gaussian_filter1d
from surface import edges, length, smooth, unit, welded, ramp, gauss, column
from seam04 import plan as edge_split

def patch(v,t,f):
    mx,my,half=f['mouth']
    x,y,z=v.T
    active=(abs(x-mx)<max(48,2.25*half))&(y>my-51)&(y<my+29)&(z>f['nose'][2]-58)
    faces=np.flatnonzero(active[t].all(1))
    rows,local=np.unique(t[faces],return_inverse=True)
    if len(rows)<55:raise ValueError('Too few independent lip samples')
    first,w=welded(v[rows],1.e-5)
    return faces,rows,local.reshape(-1,3),first,w

def split_crossings(v,tri,s,f):
    """Trace a visible crease through triangle interiors when no suitable edge loop exists.

    Every original corner survives. Each split edge gets interpolated per-corner
    attributes on both sides. Only the interior of the chosen path is opened.
    """
    mx,my,half=f['mouth']
    curve=np.asarray(f['curve'],float)
    faces,rows,local,first,weld=patch(v,tri,f)
    p=v[rows[first]];t=weld[local]
    x,y,z=p.T
    delta=y-np.interp(x,curve[:,0],curve[:,1])
    delta[np.abs(delta)<.0001]=.0001
    edge=t[:,[[0,1],[1,2],[2,0]]]
    hit=(delta[edge[:,:,0]]*delta[edge[:,:,1]])<0
    cross=np.flatnonzero(hit.sum(1)==2)
    if len(cross)<6:raise ValueError('No continuous crease across this surface.')
    ce=edge[cross][hit[cross]]
    pairs,ix,count=np.unique(np.sort(ce,axis=1),axis=0,return_inverse=True,return_counts=True)
    ix=ix.reshape(-1,2)
    t0,t1=pairs.T
    mix=np.clip(delta[t0]/(delta[t0]-delta[t1]),.035,.965)
    pos=(1.-mix[:,None])*p[t0]+mix[:,None]*p[t1]
    x,y,z=pos.T
    dz=abs(z-s.sample(x,y))
    valid=(count==2)&(abs(x-mx)<half*1.37)&(abs(y-my)<6.8)&(dz<3.9)
    ok=valid[ix].all(1)
    connects=ix[ok]
    if not len(connects):raise ValueError('Crease is obscured or discontinuous.')
    cost=(length(pos[connects[:,0]]-pos[connects[:,1]])+.001)*(1.+dz[connects].mean(1))
    graph=coo_matrix((cost,connects.T),shape=(len(pos),)*2).tocsr()
    goal=half*.90
    def choices(sign):
        penalty=(x-mx-sign*goal)**2+.9*dz**2+.23*(y-my)**2
        ids=np.unique(connects)
        ids=ids[sign*(x[ids]-mx)>.51*half]
        return ids[np.argsort(penalty[ids])[:14]]
    left,right=choices(-1),choices(1)
    if not len(left) or not len(right):raise ValueError('Both lip corners must lie on the same surface.')
    distance,prev=dijkstra(graph,directed=False,indices=left,return_predecessors=True)
    score=distance[:,right]+4*(x[left,None]-mx+goal)**2+4*(x[right]-mx-goal)**2
    i,j=np.unravel_index(score.argmin(),score.shape)
    if not np.isfinite(score[i,j]):raise ValueError('The crease crosses separate surfaces.')
    chain=[right[j]]
    while chain[-1]!=left[i]:
        other=prev[i,chain[-1]]
        if other<0 or len(chain)>1000:raise ValueError('Crease tracing exceeded its safe range.')
        chain.append(other)
    chain=np.asarray(chain[::-1],dtype='i4')
    run=pos[chain]
    gaps=length(np.diff(run,axis=0))
    if (len(run)<6 or np.ptp(run[:,0])<half*1.18 or gaps.max()>max(6.3,.49*half)
            or np.min(np.diff(run[:,0]))<-.94 or np.quantile(dz[chain],.9)>2.1 or
            np.max(abs(run[:,1]-np.interp(run[:,0],curve[:,0],curve[:,1])))>2.2):
        raise ValueError('The detected mouth lacks a safe opening path.')
    return assemble(v,tri,faces,rows,local,weld,delta,t0,mix,pos,dz,cross,ix,hit,chain)

def assemble(v,tri,faces,rows,local,weld,delta,t0,mix,pos,dz,cross,ix,hit,chain):
    """Open a verified continuous path, preserving source UV and joint seams."""
    active=set(chain);inner=set(chain[1:-1])
    slots={};sources=[];top={};bottom={}
    def vertex(row,other,k,is_upper):
        rail=1 if is_upper or k not in inner else -1
        a,b=sorted([row,other])
        key=(int(a),int(b),rail)
        if key not in slots:
            slots[key]=len(v)+len(sources)
            amount=mix[k] if weld[a]==t0[k] else 1.-mix[k]
            sources.append((int(rows[a]),int(rows[b]),float(amount),k,rail))
        vid=slots[key]
        (top if is_upper else bottom)[k]=vid
        if k not in inner:top[k]=bottom[k]=vid
        return vid
    replacements=[];remove=[]
    for face,ids in zip(cross,ix):
        if not active.intersection(ids):continue
        # Split an adjacent cap triangle at each end to avoid T junctions.
        around=dict(zip(np.flatnonzero(hit[face]),ids))
        selected=[k for k,b in around.items() if b in active]
        orig=local[face];abc=rows[orig]
        remove.append(faces[face])
        if len(selected)==1:
            i=selected[0];j=(i+1)%3;k=(i+2)%3
            if around[i] in inner:raise ValueError('Unpaired lip edge.')
            m=vertex(orig[i],orig[j],around[i],True)
            replacements.extend([(abc[i],m,abc[k]),(m,abc[j],abc[k])])
        else:
            # Rotate so A is the isolated original vertex. Split into a triangle
            # and a quad and use the shorter diagonal in the latter.
            i=next(k for k in selected if (k-1)%3 in selected)
            j=(i+1)%3;k=(i+2)%3
            a,b,c=abc[i],abc[j],abc[k]
            above=delta[weld[orig[i]]]>0
            h1,h2=around[i],around[k]
            m=vertex(orig[i],orig[j],h1,above)
            n=vertex(orig[k],orig[i],h2,above)
            u=vertex(orig[i],orig[j],h1,not above)
            w=vertex(orig[k],orig[i],h2,not above)
            replacements.append((a,m,n))
            if length(pos[h1]-v[c])<length(v[b]-pos[h2]):
                replacements.extend([(u,b,c),(u,c,w)])
            else:
                replacements.extend([(u,b,w),(b,c,w)])
    if set(top)!=active or set(bottom)!=active:raise ValueError('The cut failed its rail coverage check.')
    keep=np.ones(len(tri),bool);keep[remove]=False
    newtri=np.vstack((tri[keep],np.asarray(replacements,dtype='i4')))
    q=np.asarray(sources)
    av,bv=q[:,0].astype(int),q[:,1].astype(int)
    ratio=q[:,2,None]
    extra=v[av]+ratio*(v[bv]-v[av])
    newv=np.vstack((v,extra))
    up=np.asarray([top[k] for k in chain]);down=np.asarray([bottom[k] for k in chain])
    if length(newv[up]-newv[down]).max()>.0001:raise ValueError('Interpolated lip sides disagree at rest.')
    if np.min(np.diff(np.sort(newtri[-len(replacements):],axis=1),axis=1))<=0:
        raise ValueError('Degenerate lip split.')
    return dict(v=newv,tri=newtri,up=up,below=down,source_a=av,source_b=bv,ratio=ratio,
                lower_new=np.flatnonzero(q[:,4]<0)+len(v),face_ids=np.asarray(remove),
                meta=dict(route='Interpolated surface crease',original_rows=len(v),added_rows=len(q),
                          added_faces=len(newtri)-len(tri),stations=len(up),
                          depth_error_p90=float(np.quantile(dz[chain],.9))))

def jaw_support(v,t,f,plan):
    """Diffuse separate rail constraints over the mandible while locking upper tissue."""
    mx,my,half=f['mouth']
    faces,rows,local,first,w=patch(v,t,f)
    # Do not weld opposing rails, even where they coincide in the closed pose.
    lower=np.isin(rows,plan['lower_new'])
    w[lower]+=len(first)
    _,first,w=np.unique(w,return_index=True,return_inverse=True)
    record=np.full(len(v),-1,'i4');record[rows]=w
    p=v[rows[first]]
    e=edges(w[local]);d=np.maximum(.00001,length(p[e[:,0]]-p[e[:,1]]))
    net=coo_matrix((d,e.T),shape=(len(p),)*2).tocsr()
    top=record[plan['up'][1:-1]];bot=record[plan['below'][1:-1]]
    if np.any(np.r_[top,bot]<0) or np.intersect1d(top,bot).size:
        raise ValueError('Could not separate the upper and lower lip constraints.')
    du,dl=[dijkstra(net,indices=rail,directed=False,min_only=True) for rail in (top,bot)]
    x,y,z=p.T
    valid=np.isfinite(du)&np.isfinite(dl)
    if plan.get('preserve_surface'):
        # Separate islands can be connected only outside the head patch.
        # Preserve finite distances on the actually attached side.
        both=valid
        lower_only=np.isfinite(dl)&~both
        upper_only=np.isfinite(du)&~both
        du[lower_only]=dl[lower_only]+half*2.
        dl[upper_only]=du[upper_only]+half*2.
        valid=both|lower_only|upper_only
    # Deeply folded lips can join the mucosa at a fan where mean edge height
    # labels the inner fold as the upper lip. Decide from the exterior instead.
    trace=np.asarray(f['curve'])
    ty=y-np.interp(x,trace[:,0],trace[:,1])
    zone=(abs(x-mx)<.63*half)&valid
    votes=[]
    for sign in (1.,-1.):
        band=zone&(sign*ty>1.6)&(sign*ty<6.4)
        if band.sum()<3:break
        exposed=band&(z>np.quantile(z[band],.48))
        if not exposed.any():break
        votes.append(np.median(du[exposed]-dl[exposed]))
    if len(votes)==2 and votes[0]>votes[1]+1.:
        du,dl=dl,du
        plan['up'],plan['below']=plan['below'],plan['up']
        plan['meta']['orientation']='Exterior lip correction'
    # Only compare finite paths. Gaps and detached teeth never become part of the jaw skin.
    g=np.zeros_like(x)
    difference=du[valid]-dl[valid]
    anatomy=1.-ramp(np.minimum(du[valid],dl[valid]),10.,1.1)
    bias=np.clip(-ty[valid]*.205,-.7,.7)
    g[valid]=smooth(.5+difference/max(8.,half*.91)+bias*anatomy)
    if 'replace_lining' in plan:
        # The earlier seam sometimes runs underneath the visible vermilion.
        # The fixed border is then reachable from *both* rims by a short
        # interior path. Resolve ownership using the outer profile as well.
        rail=v[plan['up']]
        order=rail[:,0].argsort()
        sy=np.interp(x,rail[order,0],rail[order,1])
        sz=np.interp(x,rail[order,0],rail[order,2])
        protected=ramp(z-sz,.01,.85)*ramp(abs(x-mx)/half,.82,.44)
        lock_top=protected*ramp(y-sy,-.13,.51)*ramp(y-sy,11.,5.)
        lock_bottom=protected*ramp(y-sy,-.19,-.91)*ramp(y-sy,-11.,-5.)
        g*=1.-lock_top
        g+=(1.-g)*lock_bottom
    g[dl<1.e-6]=1;g[du<1.e-6]=0
    side=np.full(len(v),.5,'f4')
    side[rows]=g[w]
    plan['lip_side']=side
    a,b=v[plan['up'][[0,-1]],0];cx=.5*(a+b);width=.5*(b-a)
    ease=np.clip(1.-abs((x-cx)/width)**2.45,0.,1.)**1.16
    g*=ease+(1.-ease)*smooth(np.minimum(dl,np.maximum(0.,-ty)*1.36)/(half*1.04))
    g*=ramp(abs(x-cx),42.,22.)*ramp(y-my,-46.,-26.)*ramp(z-f['nose'][2],-55.,-33.)
    g*=ramp(y-my,17.,4.)*ramp(dl,49.,28.)
    g[record[plan['up'][[0,-1]]]]=0
    lock=np.union1d(record[plan['up']],record[plan['below']])
    free=np.flatnonzero(valid&(np.minimum(du,dl)>.8)&(abs(x-cx)<42)&(y>my-44)&(y<my+15))
    free=np.setdiff1d(free,lock)
    mat=net+net.T
    mat.data=1./np.maximum(mat.data,.13)
    mat=mat[free]
    ratio=1./np.maximum(mat.sum(1).A1,1.e-9)
    prior=g[free].copy()
    for _ in range(26):g[free]=.24*g[free]+.69*(mat@g)*ratio+.07*prior
    if 'replace_lining' in plan:g[free]*=1.-.88*lock_top[free]
    jaw=np.zeros(len(v),'f4');jaw[rows]=g[w]
    if jaw[plan['below']].max()<.68:raise ValueError('Lower lip motion too weak for speech.')
    plan.update(jaw=jaw,width=width,cx=cx)
    return plan

def contour_quality(split):
    rail=split['v'][split['up']]
    order=rail[:,0].argsort()
    x,y,z=rail[order].T
    stations=np.linspace(x[0],x[-1],129)
    measured=np.interp(stations,x,y)
    fitted=gaussian_filter1d(measured,6.,mode='nearest')
    residual=abs(measured-fitted)
    return float(np.quantile(residual,.9)),stations,fitted

def smooth_path(v,tri,s,f,split):
    """Replace a visibly serrated edge route with a cut along its broad arc.

    Measure in evenly spaced lateral samples. A dense cluster of short
    edges at a UV boundary must not bias the curve. Keep every original
    point, and keep the first valid seam whenever the alternative fails.
    """
    if split.get('preserve_surface') or split.get('replace_lining'):return split
    deviation,x,y=contour_quality(split)
    if deviation<.161:return split
    ask=dict(f,mouth=[split['cx'],float(np.median(y)),split['width']/.91],
             curve=np.column_stack((x,y)).tolist())
    try:
        raw=split_crossings(v,tri,s,ask)
        candidate=jaw_support(raw['v'],raw['tri'],f,raw)
        error,other,line=contour_quality(candidate)
        if (error<.63*deviation and .86<candidate['width']/split['width']<1.14 and
            np.max(abs(np.interp(x,other,line)-y))<.83 and
            len(candidate['up'])>=max(12,len(split['up'])*.69)):
            candidate['meta']['smoothing']=dict(previous=split['meta']['route'],
                 deviation_before=round(deviation,5),deviation_after=round(error,5))
            return candidate
    except ValueError:pass
    return split

def plan_opening(v,t,s,f):
    mx,my,half=f['mouth']
    evidence=f['quality']
    from paired_edge import existing as paired_edge
    original=paired_edge(v,t,f)
    if original is not None:return original
    from parted import fit as parted
    original=parted(v,t,s,f)
    if original is not None:return original
    if not f.get('manual') and not (f.get('globes') and evidence.get('inferred')) and max(evidence.get('strength',0),evidence.get('paired_depth',0))<.105:
        raise ValueError('No reliable mouth crease. The jaw will move under a sealed surface.')
    from natural_lips import existing
    original=existing(v,t,s,f)
    if original is not None:return original
    # A short alternate route handles non-manifold inner lip detail in dense heads.
    for center,span in [(mx,half),(f['nose'][0],min(half*.9,14.6)),(mx,half*.82)]:
        try:
            local=dict(f,mouth=[float(center),my,float(span)])
            split=edge_split(v,t,{'depth':s.depth,'rgb':s.rgb},local)
            dup=split['dup']
            split.update(source_a=dup,source_b=dup,ratio=np.zeros((len(dup),1)),lower_new=np.arange(len(v),len(v)+len(dup)))
            split=jaw_support(split['v'],split['tri'],f,split)
            if np.ptp(split['v'][split['up'],0])>1.18*half:return smooth_path(v,t,s,f,split)
        except ValueError:pass
    split=split_crossings(v,t,s,f)
    return smooth_path(v,t,s,f,jaw_support(split['v'],split['tri'],f,split))

from pigment import lining_palette

def install(a,key,split,axes):
    """Install the seam and a recessed, shaded inner lining. No detached tooth strip."""
    from topology import prolong
    from surface import normals
    mi,pi=key
    prim=a.primitive(mi,pi)
    if 'replace_lining' not in split and (not split.get('preserve_surface') or split.get('resampled')):
        prolong(a,prim,split['tri'],split['source_a'],split['source_b'],split['ratio'])
    if 'lining' in split.get('supply',{}):
        from oral_parts import use_lining
        if use_lining(split,axes):return split
    attrs=prim['attributes']
    v=a.array(attrs['POSITION'])
    up,down=split['up'],split['below']
    source=split['v'][up]
    n=len(up)
    u=np.clip((source[:,0]-split['cx'])/split['width'],-1.,1.)
    fade=np.clip(1.-u*u,.0,1.)**.6
    if split.get('side_profile'):
        u=split['arc']*2.-1.
        fade=np.clip(1.-u*u,0.,1.)**.75
    depth=split['meta'].get('lining_depth',7.5)
    # Both rims are exact copies, so skinning and pose deltas meet at every dose.
    # Inner rings roll back from each lip toward a dark central closure.
    layers=[(0.,0.,0.,[.19,.039,.036]),(.11,.095,-.13,[.13,.022,.024]),
            (.34,.35,-.085,[.065,.008,.013]),(.50,1.,.00,[.012,.0012,.002]),
            (.66,.35,.085,[.085,.011,.017]),(.89,.095,.13,[.16,.026,.029]),(1.,0.,0.,[.21,.048,.042])]
    if split.get('generate_interior'):
        # Tuck the rim under a recovered incisor arch. Its older skin
        # cavity can leave an exposed line just below the traced crease.
        lower=(.988,.109,-.83,[.045,.005,.008]) if split.get('recovered_arch') else (.965,.28,-.09,[.074,.008,.012])
        if split.get('recovered_arch') and not split.get('preserve_surface'):
            # A skin detour leaves the former inner fold just behind the
            # lower margin. Roll over this surface as the lip meets enamel.
            lower=(.977,.107,.135,[.088,.010,.013])
            split['roll_in']=fade[:,None]*axes[1]
        layers=[(0.,0.,0.,[.11,.014,.018]),(.025,.28,.17,[.045,.004,.008]),(.07,.88,.62,[.014,.001,.002]),
                (.5,1.,0.,[.009,.0009,.0015]),(.91,.88,-.37,[.023,.002,.005]),lower,(1.,0.,0.,[.16,.024,.028])]
        if split.get('preserve_surface'):
            # A pair of folded lips can be almost touching in the bind pose.
            # Roll the inner margins slightly past one another. This backs
            # tiny slits with mucosa while following the two distinct rails.
            layers.insert(1,(.007,.025,-.45,[.045,.004,.008]))
            layers.insert(-1,(.993,.025,.45,[.056,.005,.009]))
    if split.get('mechanical'):
        layers=[(0.,0.,0.,[.04,.056,.072]),(.09,.55,.14,[.011,.016,.02]),
                (.5,1.,0.,[.002,.004,.008]),(.91,.55,-.14,[.012,.019,.027]),(1.,0.,0.,[.048,.06,.079])]
    if split.get('side_profile'):
        layers=[(0.,0.,0.,[.047,.010,.010]),(.036,.15,-.055,[.021,.004,.006]),
                (.14,.53,-.02,[.010,.0015,.003]),(.5,1.,.0,[.004,.0005,.001]),
                (.86,.53,.02,[.012,.0016,.003]),(.964,.15,.055,[.025,.004,.006]),(1.,0.,0.,[.044,.008,.010])]
    vertices=[];colors=[];tri=[];ix=[];rail_a=[];rail_b=[];blend=[];inherit=[]
    correction=np.zeros(len(source))
    if split.get('generate_interior') and not split.get('side_profile'):
        correction=gaussian_filter1d(source[:,2],max(.8,n*.058))-source[:,2]
    if split.get('side_profile'):
        # Smooth the inner fold by physical distance along the margin. The
        # outer ring is still an exact copy of every chart on the skin.
        smooth_axis=split['arc']
        stations=np.linspace(0.,1.,max(80,n))
        curve=np.column_stack([np.interp(stations,smooth_axis,col) for col in source.T])
        curve=gaussian_filter1d(curve,.039*len(stations),axis=0,mode='nearest')
        residual=np.column_stack([np.interp(smooth_axis,stations,col) for col in curve.T])-source
    for j,(t,dz,dy,color) in enumerate(layers):
        arc=[]
        for k in range(n):
            if j and k in (0,n-1):
                arc.append(ix[0][k]);continue
            arc.append(len(vertices))
            delta=np.array([0.,dy*fade[k],dz*(correction[k]-depth)*fade[k]])@axes
            if split.get('side_profile'):
                profile=split['profile_path']
                # The inner wall recedes toward the centreline at the cheeks
                # and toward the hinge at the tip. A fixed-depth extrusion
                # can emerge through the narrower muzzle behind a corner.
                travel=max(0.,source[k,2]-split['hinge_z'])
                distance=min(.78*travel,depth)
                shrink=(split['cx']-source[k,0])*.97*dz*fade[k]**.58
                back=-dz*distance*fade[k]
                wall=np.interp(source[k,2]+back,profile[:,0],profile[:,1])
                height=wall-np.interp(source[k,2],profile[:,0],profile[:,1])
                pull=residual[k]*min(1.,dz*4.6)*fade[k]
                delta=(np.array([shrink,height*(1.-.17*dz)+dy*fade[k]*.24,back])+pull)@axes
            vertices.append(v[up[k]]*(1.-t)+v[down[k]]*t+delta)
            colors.append(color)
            rail_a.append(up[k]);rail_b.append(down[k]);blend.append(t)
            inherit.append(down[k] if t>.5 else up[k])
        if j:
            for k in range(n-1):
                ia,ib=ix[-1][k:k+2];ic,id_=arc[k:k+2]
                if ia!=ic:tri.append((ia,ic,ib))
                if ib!=id_:tri.append((ib,ic,id_))
        ix.append(arc)
    vertices=np.array(vertices,'f4');tri=np.array(tri,'u4')
    normal=normals(vertices.astype(float),tri)
    # Supply stable normals on the folded, nearly coincident rest lining.
    fallback=unit(axes[2])
    normal[length(normal)<.9]=fallback
    uv,shading=lining_palette(a,layers,colors)
    at=dict(POSITION=a.add_array(vertices,'VEC3',True),NORMAL=a.add_array(normal.astype('f4'),'VEC3'),
            TEXCOORD_0=uv)
    for name,ref in attrs.items():
        if name.startswith(('JOINTS_','WEIGHTS_')):
            at[name]=a.add_array(a.array(ref)[inherit],'VEC4')
            if a.doc['accessors'][ref].get('normalized'):a.doc['accessors'][at[name]]['normalized']=True
    materials=a.doc.setdefault('materials',[])
    materials.append(dict(name='MW • Inner lip',doubleSided=True,pbrMetallicRoughness=shading))
    if split.get('mechanical'):materials[-1]['name']='MW • Voice chamber'
    new=dict(attributes=at,indices=a.add_array(tri.ravel(),'SCALAR'),material=len(materials)-1)
    tracks=np.asarray(blend)[:,None]
    for old in prim.get('targets',[]):
        orig=a.array(old['POSITION']) if 'POSITION' in old else np.zeros_like(v)
        diff=orig[rail_a]*(1.-tracks)+orig[rail_b]*tracks
        new.setdefault('targets',[]).append({'POSITION':a.add_array(diff.astype('f4'),'VEC3',True)})
    primitives=a.doc['meshes'][mi]['primitives']
    slot=split.get('replace_lining',len(primitives))
    split.update(lining=(mi,slot),rail_a=np.asarray(rail_a),rail_b=np.asarray(rail_b),rail_mix=tracks,rail_indices=ix)
    if slot==len(primitives):primitives.append(new)
    else:primitives[slot]=new
    split['meta'].update(lining_depth=float(depth),lining_rows=len(vertices))
    return split

def carry_lining(fields,key,split):
    from solve import Field
    if 'existing_wall' in split:
        for refs in fields.values():
            if key in refs:
                d=split['existing_wall'](refs[key])
                if len(d.rows):refs[split['lining']]=d
        return
    blend=split['rail_mix']
    for name,refs in fields.items():
        if key not in refs:continue
        field=refs[key]
        delta=field.at(split['rail_a'])*(1.-blend)+field.at(split['rail_b'])*blend
        if 'roll_in' in split and name in ('lipBite','jawOpen'):
            inset=np.asarray(split['rail_indices'][-2][1:-1])
            delta[inset]+=split['roll_in'][1:-1]*(.87 if name=='lipBite' else .48)
        if split.get('side_profile'):
            for indices in split['rail_indices'][1:-1]:
                inset=np.asarray(indices)
                curve=delta[inset]
                filtered=gaussian_filter1d(curve,max(1.,len(curve)*.031),axis=0,mode='nearest')
                delta[inset[1:-1]]=filtered[1:-1]
        if np.max(np.abs(delta))>0:
            refs[split['lining']]=Field(len(delta),np.arange(len(delta)),delta)
