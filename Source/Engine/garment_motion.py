"""Deform close-fitting tops under the actual exported motion probes.

The fit alternates between skin weights in the four-channel simplex and a
continuous rest-space displacement field shared by lining, trim and cloth.
No topology changes. Coordinates use the engine's metres, Z-up convention.
Only the internal optimization objectives use thousandths of body height.
"""
import numpy as np
from numba import njit
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.optimize import minimize
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
from garment_fit import Surface, _long_edges, _unit as unit, _normals
from motion import fk, skin, drive_supports
from garment_contact import penetrates, overlaps


def norm(v):
    return np.linalg.norm(v,axis=-1)


def faces(v,t):
    a,b,c = v[t].transpose(1,0,2)
    return np.cross(b-a,c-a)


def cofactor(matrix):
    return np.cross(matrix[:,[1,2,0]],matrix[:,[2,0,1]])


def mass_change(j,w,new_j,new_w):
    """Fraction of weight transferred to another joint per row."""
    same = j[:,:,None]==new_j[:,None,:]
    amount = (same*new_w[:,None,:]).sum(2)
    return np.clip(1.-np.minimum(w,amount).sum(1),0.,1.)


def smooth_weights(panel):
    from bind04 import reduce_cols
    p = panel
    roles = p.fit['roles']
    width = abs(p.points[roles.tolist().index('upperarm.L'),0]-p.center[0])/p.h
    # Wider crests distribute the lift over a longer shoulder arc. Ease off
    # the medial squeeze of the clavicle near a narrow, authored neckline.
    if p.native:
        fraction = np.clip((width-.092)/.020,0.,1.)
        sigma = .012+.008*fraction
        fade = .2*(1.-fraction)
    else:
        sigma = .016+.003*np.clip((width-.10)/.033,0.,1.)
        fade = 0.
    voxels = ((p.v-p.v.min(0))/(p.h*.004)).T
    indices = tuple(np.rint(voxels).astype(int))
    size = tuple(np.max(indices,axis=1)+1)
    mass,blur = {},{}
    for k in np.unique(p.j[p.w>0]):
        mass[k] = np.sum(p.w*(p.j==k),axis=1).astype(float)
        grid = np.zeros(size)
        np.add.at(grid,indices,mass[k])
        field = gaussian_filter(grid,sigma/.004)
        blur[k] = map_coordinates(field,voxels,order=1,mode='nearest')
    total = np.maximum(1.e-12,np.sum(list(blur.values()),axis=0))
    for k in blur:
        blur[k] /= total
    if p.native:
        chest = roles.tolist().index('chest')
        if chest in blur:
            for k in blur:
                if roles[k].split('.')[0] in ('clavicle','upperarm','shoulderSupport'):
                    share = fade*blur[k]
                    blur[k] -= share
                    blur[chest] += share
        tv = .5*np.sum([abs(blur[k]-mass[k]) for k in blur],axis=0)
        factor = np.minimum(1.,.30/np.maximum(tv,1.e-12))
        for k in blur:
            blur[k] = mass[k]+factor*(blur[k]-mass[k])
    return reduce_cols(blur,len(p.v))[:2]


def main_sheet(raw,tri):
    # The fitted cloth and the raised embroidery should have different
    # contact targets, even when both are part of a single draw surface.
    points,ids = np.unique(raw.round(7),axis=0,return_inverse=True)
    edges = ids[tri][:,[[0,1],[1,2],[2,0]]].reshape(-1,2)
    graph = csr_matrix((np.ones(len(edges)),edges.T),shape=(len(points),len(points)))
    islands = connected_components(graph,directed=False)[1][ids]
    return islands


def creator_motion(asset,collar_samples=None):
    """Select the deepest actual arm tucks and waves from the native skin."""
    from motion import BASIS
    nodes = asset.doc['nodes']
    joints = asset.doc['skins'][0]['joints']
    sides = [next((k for k,n in enumerate(joints) if
                   nodes[n].get('name','').lower()=='upperarm.'+side),None) for side in ('l','r')]
    clavicles = [k for k,n in enumerate(joints) if
                 nodes[n].get('name','').lower() in ('clavicle.l','clavicle.r')]
    if None in sides:
        return ()
    tucked,forward,peak_collar = [],[],{}
    for clip in asset.doc.get('animations',[]):
        rots = {}
        for channel in clip.get('channels',[]):
            target = channel['target']
            if target['path']!='rotation' or target['node'] not in joints:
                continue
            s = clip['samplers'][channel['sampler']]
            if s.get('interpolation','LINEAR')!='LINEAR':
                continue
            q = asset.array(s['output'])
            if len(q)>1200 or not len(q) or not np.all(np.isfinite(q)) or np.min(norm(q))<.9:
                continue
            rots[joints.index(target['node'])] = BASIS.T@Rotation.from_quat(q).as_matrix()@BASIS
        if not all(k in rots for k in sides) or len({len(q) for q in rots.values()})!=1:
            continue
        count = len(rots[sides[0]])
        local = np.tile(np.eye(3),(count,len(joints),1,1))
        for k,R in rots.items():
            if len(R)!=count:
                continue
            local[:,k] = R
        if collar_samples is not None:
            for joint in clavicles:
                angle = norm(Rotation.from_matrix(local[:,joint]).as_rotvec())
                index = int(np.argmax(angle))
                if angle[index]>peak_collar.get(joint,(.08,None))[0]:
                    peak_collar[joint] = (angle[index],local[index].copy())
        for side,sign in zip(sides,(1.,-1.)):
            turn = Rotation.from_matrix(local[:,side]).as_rotvec()
            inward = sign*turn[:,1]
            peak = int(np.argmax(inward))
            if inward[peak]>.03:
                tucked.append((sign,float(inward[peak]),local[peak]))
            lift = -turn[:,0]
            peaks = np.flatnonzero((lift>=np.roll(lift,1))&(lift>=np.roll(lift,-1))&(lift>.35))
            for i in peaks[np.argsort(-lift[peaks])[:3]]:
                forward.append((float(lift[i]),local[i]))
    out = []
    for side in (1.,-1.):
        choices = [(amount,frame) for sign,amount,frame in tucked if sign==side]
        if choices:
            out.append(max(choices,key=lambda x:x[0])[1])
    for amount,state in sorted(forward,key=lambda x:-x[0])[:2]:
        out.append(state)
    if collar_samples is not None:
        collar_samples.extend(state for _,state in peak_collar.values())
    return out


class Panel:
    def __init__(self,raw,neutral,trial,tri,surface,height,fit,J,W,j,w,native):
        from rig import motions
        self.raw,self.base,self.v,self.tri = raw,neutral,trial,tri
        self.native,self.h = native,height
        self.surface,self.J,self.W = surface,J,W
        self.fit,self.j,self.w = fit,j,w
        self.points = fit['world_cm']*.01
        self.center = self.points[fit['roles'].tolist().index('pelvis')].copy()
        self.center[2] = surface.vertices[:,2].min()
        self.clips = motions(fit)
        self.sheets = main_sheet(raw,tri)
        self.primary = np.bincount(self.sheets)[self.sheets]>len(raw)*.06
        self.both = self.clips['Reach left'][1][2] @ self.clips['Reach right'][1][2]
        self.long = _long_edges(raw,tri,height,.005)
        self.scale = 1000./height
        # Create splits the body across material seams. A cap can be the
        # closest triangle while its individual normal points tangentially
        # into the neck. Use area-weighted normals from both sides of each
        # coincident seam for contact, without welding the exported mesh.
        seam_ids = None
        if native:
            _,first,seam_ids = np.unique(surface.vertices.round(7),axis=0,
                                         return_index=True,return_inverse=True)
            if len(first)==len(surface.vertices):
                seam_ids = None
        self.probes = []
        for name,r,m in self.configs():
            if name=='rest':
                from copy import copy
                mesh = copy(surface)
            else:
                posed = skin(surface.vertices,self.points,J,W,r,m)
                cloth = skin(trial,self.points,j,w,r,m)
                lo,hi = cloth.min(0)-height*.08,cloth.max(0)+height*.08
                keep = ((posed>lo)&(posed<hi)).all(1)
                selected = keep[surface.tri].any(1)
                mesh = Surface(posed,surface.tri[selected]) if selected.any() else Surface(posed,surface.tri)
            if seam_ids is not None:
                normal = np.zeros((len(first),3))
                weighted = faces(mesh.vertices,mesh.tri)
                for rows in mesh.tri.T:
                    np.add.at(normal,seam_ids[rows],weighted)
                group = unit(normal)[seam_ids]
                valid = (norm(group)>.9)&(norm(mesh.vertices-mesh.vertices[first[seam_ids]])<height*1.e-5)
                mesh.normals = np.where(valid[:,None],group,mesh.normals)
            self.probes.append((name,mesh,r,m))

    def raised(self,fraction=1.,side='both'):
        local = self.both if side=='both' else self.clips['Reach '+side][1][2]
        local = Rotation.from_rotvec(Rotation.from_matrix(local).as_rotvec()*fraction).as_matrix()
        return fk(self.points,self.fit['parent'],local)

    def configs(self):
        d = self
        names = d.fit['roles'].tolist()
        ident = np.tile(np.eye(3),(len(names),1,1))
        yield 'rest',ident,d.points
        for amount in (1.,.75,.5):
            yield f'reach{amount}',*d.raised(amount)
        for name in ['Body check','Stride']:
            yield name,*fk(d.points,d.fit['parent'],d.clips[name][1][2])
        for sign,i in [(1,2),(-1,5)]:
            yield 'turn'+str(sign),*fk(d.points,d.fit['parent'],d.clips['Head turn'][1][i])
        if d.native and d.fit.get('creator_samples'):
            for i,local in enumerate(d.fit['creator_samples']):
                yield 'creator'+str(i),*fk(d.points,d.fit['parent'],local)
        elif d.native:
            local = ident.copy()
            for side,sign in [('L',1),('R',-1)]:
                local[names.index('upperarm.'+side)] = Rotation.from_rotvec(
                    np.deg2rad([1.7,14.*sign,4.2*sign])).as_matrix()
            yield 'idle',*fk(d.points,d.fit['parent'],local)
        for angle in [31,-31]:
            local = ident.copy()
            axis = d.points[names.index('neck')]-d.points[names.index('chest')]
            local[names.index('chest')] = Rotation.from_rotvec(np.deg2rad(angle)*axis/norm(axis)).as_matrix()
            yield 'twist'+str(angle),*fk(d.points,d.fit['parent'],local)
        local = ident.copy()
        for role,deg in [('spine',26),('chest',24),('thigh.L',-70),('thigh.R',-70),('shin.L',85),('shin.R',85)]:
            local[names.index(role)]=Rotation.from_rotvec([np.deg2rad(deg),0.,0.]).as_matrix()
        yield 'bend',*fk(d.points,d.fit['parent'],drive_supports(local,names))


    def projections(self,v,j,w):
        d=self
        samples=[]
        for name,mesh,r,m in self.probes:
            p=skin(v,d.points,j,w,r,m)
            _,_,a,n,g=mesh.project(p)
            normal=np.einsum('nijk,ni,nj->nk',r[j],w,n)
            samples.append((name,g*self.scale,normal,None))
            u,t = self.long.T
            mid = .5*(p[u]+p[t])
            _,_,_,n,g = mesh.project(mid)
            for ix in (u,t):
                grad=np.einsum('nijk,ni,nj->nk',r[j[ix]],w[ix],n)
                samples.append(('edge',g*self.scale,grad,ix))
            # An elongated armhole triangle can bridge a moving crease
            # between a corner and its midpoint on the imported skin.
            if not d.native:
                wide=self.long[norm(d.raw[u]-d.raw[t])>d.h*.008]
                if not len(wide):
                    continue
                a,b=wide.T
                for fraction in (.25,.75):
                    _,_,_,n,g=mesh.project(p[a]*fraction+p[b]*(1.-fraction))
                    for ix in (a,b):
                        grad=np.einsum('nijk,ni,nj->nk',r[j[ix]],w[ix],n)
                        samples.append(('edge',g*self.scale-.15,grad,ix))
        return samples

    def solve(self,j,w,step=14.,smooth=.14,pull=.36,contact=160.,area=180.,
              outer=4,iters=75,pressure=45.,crest=False):
        d=self
        s=self.scale
        rest=d.raw*s
        target=(d.v-d.raw)*s
        B,edges,derivative=lattice(rest,step)
        Bs=B.T.tocsr()
        M=np.asarray(Bs.sum(1)).ravel().clip(.01)
        P=1./np.sqrt(M+.15)
        x=(Bs@target)/M[:,None]
        ref=rest_energy(rest,d.tri,area)
        z=(d.raw[:,2]-d.center[2])/d.h
        band=np.clip((z-.65)/.115,0.,1.)
        fitw=.06+(.12*(1.-band))
        close=np.clip((z-.80)/.05,0.,1.)
        ridge=np.clip((z-.755)/.075,0.,1.) if crest else np.zeros_like(z)
        broad=False
        if crest and d.native:
            # A broad authored shoulder already carries the outer strap
            # close to the deltoid at full lift. Preserve more room there.
            arm=d.fit['roles'].tolist().index('upperarm.L')
            broad=abs(d.points[arm,0]-d.center[0])>.105*d.h
        cur=target.copy()
        for cycle in range(outer):
            trial=d.raw+cur/s
            terms=[]
            for name,g,normal,edge in self.projections(trial,j,w):
                bound=.75 if name=='rest' else (.9 if name=='reach0.75' else .67)
                if crest and not broad and name!='rest':
                    bound=1.16 if name.startswith('reach') else .79
                if name=='edge':
                    active=np.flatnonzero(g<5.)
                    rhs=(normal*cur[edge]).sum(1)+.56-g
                    terms.append((edge[active],normal[active],rhs[active],np.full(len(active),float(contact)*(1.+cycle))))
                    continue
                active=np.flatnonzero(g<bound+6.)
                rhs=(normal*cur).sum(1)+bound-g
                terms.append((active,normal[active],rhs[active],np.full(len(active),float(contact)*(1.+cycle))))
                if name=='rest':
                    active=np.flatnonzero(band>0)
                    desired=np.where(d.primary,1.75,2.45)
                    desired-=ridge*(1.36 if broad else 1.62)
                    rhs=g-desired-(normal*cur).sum(1)
                    k=band*pull*(1.+close*1.5)*(1.+ridge*(3.2 if broad else 5.2))
                    terms.append((active,-normal[active],rhs[active],k[active]))
            args=[np.concatenate(field,axis=0) for field in zip(*terms)]
            # Pulling the crest closer can compress both sides of the trim
            # into one surface, even while the visible triangles look sound.
            # Penalize local volume loss where this step could pinch a fold.
            watch=None
            if crest and not broad:
                det=np.linalg.det(derivative(x)+np.eye(3))
                watch=(det<.59)|(det>1.78)
                selected=[M[watch] for M in derivative.maps]
                backmaps=[M.T.tocsr() for M in selected]

            def objective(z):
                X=z.reshape(-1,3)*P[:,None]
                delta=B@X
                grad=(delta-target)*fitw[:,None]
                loss=float(np.sum((delta-target)*grad))
                loss+=linear_energy(delta,grad,*args)
                loss+=shape_energy(rest+delta,grad,*ref)
                G=np.zeros_like(X)
                if broad:
                    loss+=smooth*smooth_energy(X,G,edges,step*.31,pressure*3.)
                elif crest:
                    loss+=smooth*smooth_energy(X,G,edges,step*.365,pressure*1.4)
                else:
                    loss+=smooth*smooth_energy(X,G,edges,step*.42,pressure)
                G=G*smooth+Bs@grad
                if watch is not None and watch.any():
                    jac=np.stack([M@X for M in selected],axis=2)+np.eye(3)
                    det=np.linalg.det(jac)
                    dz=det-np.clip(det,.235,1.90)
                    if (dz!=0.).any():
                        loss+=18000.*np.dot(dz,dz)
                        gdet=cofactor(jac)*(18000.*dz[:,None,None])
                        for k,back in enumerate(backmaps):
                            G+=back@gdet[:,:,k]
                return .5*loss,(G*P[:,None]).ravel()
            out=minimize(objective,(x/P[:,None]).ravel(),jac=True,method='L-BFGS-B',
                         options=dict(maxiter=iters,ftol=1.e-8,gtol=1.e-6,maxcor=8))
            x=out.x.reshape(-1,3)*P[:,None]
            new=B@x
            cur=new
        result=d.raw+cur/s
        return result,derivative(x)+np.eye(3)


def lattice(v,step):
    """Cardinal quadratic B splines with a sparse set of volume controls."""
    q = (v-v.min(0))/step+1.
    i = np.floor(q+.5).astype(np.int32)
    u = q-i
    f = np.stack([.5*(.5-u)**2,.75-u*u,.5*(.5+u)**2],axis=2)
    df = np.stack([u-.5,-2.*u,u+.5],axis=2)/step
    size = i.max(0)+2
    index = np.array([size[1]*size[2],size[2],1])
    offsets = np.indices((3,3,3)).reshape(3,-1).T
    ids = (i@index)[:,None]+((offsets-1)@index)[None,:]
    weights = f[:,0,offsets[:,0]]*f[:,1,offsets[:,1]]*f[:,2,offsets[:,2]]
    nodes = np.full(np.prod(size),-1,dtype='i4')
    nodes[ids] = 0
    active = np.flatnonzero(nodes==0)
    nodes[active] = np.arange(len(active))
    columns = nodes[ids].ravel()
    indptr = np.arange(0,columns.size+1,27,dtype='i4')
    shape = (len(v),len(active))
    B = csr_matrix((weights.ravel(),columns,indptr),shape=shape)
    grid = nodes.reshape(size)
    neighbours = []
    for axis in range(3):
        g = np.moveaxis(grid,axis,0)
        keep = (g[1:]>=0)&(g[:-1]>=0)
        neighbours.append(np.column_stack([g[1:][keep],g[:-1][keep]]))

    maps=[]
    def derivative(x):
        if not maps:
            for k in range(3):
                m = (df if k==0 else f)[:,0,offsets[:,0]]
                m *= (df if k==1 else f)[:,1,offsets[:,1]]
                m *= (df if k==2 else f)[:,2,offsets[:,2]]
                maps.append(csr_matrix((m.ravel(),columns,indptr),shape=shape))
        return np.stack([M@x for M in maps],axis=2)

    derivative.maps=maps
    return B,np.vstack(neighbours),derivative


@njit(cache=True)
def linear_energy(d,grad,ids,n,minimum,k):
    loss = 0.
    for i in range(len(ids)):
        row = ids[i]
        dz = d[row,0]*n[i,0]+d[row,1]*n[i,1]+d[row,2]*n[i,2]-minimum[i]
        if dz<0.:
            scale = k[i]*dz
            loss += dz*scale
            for ax in range(3):
                grad[row,ax]+=scale*n[i,ax]
    return loss


@njit(cache=True)
def smooth_energy(x,grad,edges,limit,pressure):
    loss = 0.
    for a,b in edges:
        sq = 0.
        for k in range(3):
            sq += (x[a,k]-x[b,k])**2
        length = np.sqrt(sq)
        excess = max(0.,length-limit)
        loss += sq+pressure*excess**2
        factor = 1.+pressure*excess/max(length,1.e-12)
        for k in range(3):
            u = (x[a,k]-x[b,k])*factor
            grad[a,k] += u
            grad[b,k] -= u
    return loss


@njit(cache=True)
def shape_energy(v,grad,t,reference,norm2,coeff):
    cost = 0.
    for i in range(len(t)):
        k = coeff[i]
        if k==0.:
            continue
        a,b,c = t[i]
        ux,uy,uz = v[b,0]-v[a,0],v[b,1]-v[a,1],v[b,2]-v[a,2]
        vx,vy,vz = v[c,0]-v[a,0],v[c,1]-v[a,1],v[c,2]-v[a,2]
        nx,ny,nz = uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx
        x,y,z = reference[i]
        orient = (nx*x+ny*y+nz*z)/norm2[i]
        area = np.sqrt((nx*nx+ny*ny+nz*nz)/norm2[i])
        angle = min(0.,orient-.67)
        width = area-min(1.4,max(.78,area))
        if angle==0. and width==0.:
            continue
        cost += k*(angle*angle+width*width)
        alpha = k*angle/norm2[i]
        beta = k*width/(norm2[i]*max(area,1.e-12))
        fx,fy,fz = alpha*x+beta*nx,alpha*y+beta*ny,alpha*z+beta*nz
        gbx,gby,gbz = vy*fz-vz*fy,vz*fx-vx*fz,vx*fy-vy*fx
        gcx,gcy,gcz = fy*uz-fz*uy,fz*ux-fx*uz,fx*uy-fy*ux
        grad[b,0] += gbx
        grad[b,1] += gby
        grad[b,2] += gbz
        grad[c,0] += gcx
        grad[c,1] += gcy
        grad[c,2] += gcz
        grad[a,0] -= gbx+gcx
        grad[a,1] -= gby+gcy
        grad[a,2] -= gbz+gcz
    return cost


def rest_energy(reference,t,amplitude):
    a,b,c = reference[t].transpose(1,0,2)
    areas = np.cross(b-a,c-a)
    norm2 = norm(areas)**2
    diameter = np.maximum(np.maximum(norm(b-a),norm(c-a)),norm(c-b))
    width = norm2/np.maximum(diameter**2,1.e-12)
    coeff = amplitude*np.clip(width,.0005,1.)
    coeff[norm2<1.e-14] = 0.
    return (t,areas,np.maximum(norm2,1.e-14),coeff)


@njit(cache=True)
def _pose_energy(x,grad,rows,positions,sensitivity,n,g,pressure,faces,reference,size,k,edges,edgeK,residual,strict):
    p=positions.copy()
    h=np.zeros_like(p)
    value=0.
    for i in range(len(rows)):
        index=rows[i]
        dist=g[i]
        for c in range(3):
            d=0.
            for a in range(3):
                d+=sensitivity[i,a,c]*x[index,a]
            p[i,c]+=d
            dist+=d*n[i,c]
        if dist<0.:
            value+=pressure*dist*dist
            for c in range(3):
                h[i,c]+=pressure*dist*n[i,c]
    for i in range(len(edges)):
        a,b=edges[i]
        for axis in range(3):
            z=(p[a,axis]-positions[a,axis])-(p[b,axis]-positions[b,axis])
            val=edgeK[i]*z
            value+=z*val
            h[a,axis]+=val
            h[b,axis]-=val
    # In the local pass, let healthy neighbours move freely so the last
    # creases can relax without forcing the entire region to the same area.
    lo,hi,limit=(.555,1.86,.215) if residual else (.655,1.58,.385)
    if strict:
        # While recovering a fold, signed area must outweigh the unsigned
        # lower bound. Otherwise a flipped sliver can stay in a local minimum.
        limit=.575
    value+=penalty(p,h,faces,reference,size,lo,hi,limit,k)
    for i in range(len(rows)):
        for a in range(3):
            for c in range(3):
                grad[rows[i],a]+=sensitivity[i,a,c]*h[i,c]
    return value


def balance(panel,v,J,W,conditioned=False,residual=False,playback=False,library=False):
    """Adjust only the existing channels. Each free coefficient borrows
    from the strongest channel, with a shared upper budget to keep all four
    nonnegative. Use actual posed displacement as the optimization scale.
    Playback can start from a clip with known penetrations. Include them
    in the solve even when the affected fabric has a healthy area ratio.
    """
    allowance,pressure,amplitude,damping,smooth=.16,320.,58.,.007,.05
    steps_out,steps=(5,165) if conditioned else (4,135)
    if residual:
        steps_out,steps=8,240
        allowance,pressure,amplitude,damping,smooth=.065,900.,360.,.001,.007
        if library:
            # The recorded clips include sharper turns and longer reaches.
            allowance,pressure,amplitude,damping,smooth=.095,650.,960.,.001,.009
    d=panel
    tapered=getattr(d,'short_edges',False)
    if tapered and residual:
        steps_out,steps=4,300
    target_gap=getattr(d,'contact_margin',.55)
    scale=d.scale
    p,first,ids=np.unique(v,axis=0,return_index=True,return_inverse=True)
    t=ids[d.tri]
    j=J[first]
    w=W[first].astype(float)
    order=np.argsort(-w,axis=1,kind='stable')
    j=np.take_along_axis(j,order,axis=1)
    w=np.take_along_axis(w,order,axis=1)
    active=w[:,1]>1.e-6
    axes=[]
    size_factor=np.full((len(p),3),1.e-3)
    normal=faces(p*scale,t)
    size=norm(normal)
    a,b,c=(p[t]*scale).transpose(1,0,2)
    longest=np.maximum(norm(a-b),np.maximum(norm(b-c),norm(c-a)))
    incoming=amplitude*np.clip((size/np.maximum(longest,1.e-8))**2,
                               .000018 if tapered else .0006,1.2)
    # A turned sleeve hem can rotate relative to the torso. The sewn
    # pattern has a separate signed-area and contact solve for those folds.
    strict=residual and not d.native and not getattr(d,'joined',False)
    if strict:
        incoming=np.maximum(incoming,amplitude*(.00003 if tapered else .025))
    incoming[size<1.e-8]=0.
    if hasattr(d,'bend_samples'):
        extra=d.bend_samples(residual)
    else:
        extra=[('left',None,*d.raised(1.,'left')),('right',None,*d.raised(1.,'right'))]
    if residual and not hasattr(d,'bend_samples'):
        for f in ((.35,.46,.60,.9) if strict else (.35,.60,.9)):
            extra.append(('sweep',None,*d.raised(f)))
        if 'Walk in place' in d.clips:
            walk=d.clips['Walk in place'][1]
            for k in (0,len(walk)//2):
                extra.append(('walk',None,*fk(d.points,d.fit['parent'],walk[k])))
    marked=np.zeros(len(p),bool)
    for name,mesh,r,m in (d.probes[1:]+extra):
        posed=skin(p,d.points,j,w,r,m)
        offsets=m-np.einsum('nij,nj->ni',r,d.points)
        moved=np.einsum('ncij,nj->nci',r[j],p)+offsets[j]
        sensitivity=(moved[:,1:]-moved[:,:1])*scale
        sensitivity[w[:,1:]<1.e-6]=0.
        scale_p=norm(sensitivity)
        can_change=scale_p.max(1)>1.e-3
        size_factor=np.maximum(size_factor,scale_p)
        if not can_change.any():
            continue
        R=np.einsum('nc,ncij->nij',w,r[j])
        transport=cofactor(R[t].mean(1))
        ref=unit(np.einsum('nij,nj->ni',transport,normal))
        n=faces(posed*scale,t)
        area=norm(n)/np.maximum(size,1.e-9)
        dot=(n*ref).sum(1)/np.maximum(size,1.e-9)
        hazard=((area<.7)|(area>1.55)|(dot<.39))&(size>1.e-8)
        if residual:
            hazard=((area<.528)|(area>1.88)|(dot<.19))&(size>1.e-8)
        marked[t[hazard].ravel()]=True
        if playback and conditioned and mesh is not None:
            marked|=mesh.project(posed)[-1]*scale<target_gap+.01
        axes.append((name,mesh,posed,can_change,sensitivity,ref))
    if not marked.any():
        return J,W
    for _ in range(steps_out):
        marked[t[marked[t].any(1)].ravel()]=True
    active&=marked&(size_factor.max(1)>1.e-3)
    rows=np.flatnonzero(active)
    keys=np.full(len(p),-1,int)
    keys[rows]=np.arange(len(rows))
    mvar=(w[rows,1:]>1.e-6)&(size_factor[rows]>.01)
    if not mvar.any():
        return J,W
    lo=-np.minimum(w[rows,1:],allowance)
    hi=np.minimum(w[rows,:1]/np.maximum(1,mvar.sum(1,keepdims=True)),allowance)
    if panel.native:
        spent=mass_change(panel.j[first[rows]],panel.w[first[rows]],j[rows],w[rows])
        budget=np.maximum(.0,.40-spent)[:,None]
        for margin in (lo,hi):
            total=np.maximum(1.e-10,(np.abs(margin)*mvar).sum(1,keepdims=True))
            margin*=np.minimum(1.,budget/total)
        mvar&=(hi-lo)>1.e-9
        if not mvar.any():
            return J,W
    sf=np.maximum(size_factor[rows],3.)
    if tapered:
        # Tiny slivers along a trouser inseam can be a thousand times
        # narrower than the next triangle. Scale each variable by the
        # largest local area gradient to avoid pinning the whole panel.
        importance=np.zeros(len(p))
        local=((incoming/amplitude)**.5)*np.maximum(longest,1.e-8)/np.maximum(size,1.e-8)
        for corners in t.T:
            np.maximum.at(importance,corners,local)
        sf*=np.clip(importance[rows],.25,1.e3)[:,None]
    bounds=np.stack([lo*sf,hi*sf],axis=2)[mvar]
    edges=np.unique(np.sort(t[:,[[0,1],[0,2],[1,2]]].reshape(-1,2),axis=1),axis=0)
    dist,nb=cKDTree(p).query(p[rows],k=5)
    near=np.column_stack([np.repeat(rows,4),nb[:,1:].ravel()])
    edges=np.vstack([edges,near[dist[:,1:].ravel()*scale<4.]])
    stiffness=smooth/np.maximum(.23,norm(p[edges[:,0]]-p[edges[:,1]])*scale)**2
    terms=[]
    for name,mesh,posed,change,sens,ref in axes:
        move=active&change
        faces_to_move=move[t].any(1)
        if not faces_to_move.any():
            continue
        e=move[edges].any(1)
        if name in ('left','right','reach0.5','reach0.75','Body check','Stride'):
            e[:]=False
        inner=np.flatnonzero(move)
        near=move.copy()
        near[t[faces_to_move].ravel()]=True
        near[edges[e].ravel()]=True
        outer=np.flatnonzero(near&~move)
        selected=np.concatenate([inner,outer])
        inv=np.empty(len(p),int)
        inv[selected]=np.arange(len(selected))
        idx=keys[inner]
        dirs=sens[inner]/sf[idx,:,None]
        if conditioned and mesh is not None:
            _,_,_,n,g=mesh.project(posed[inner])
            g=g*scale-target_gap if playback else np.maximum(0.,g*scale-.43)
        else:
            n=np.zeros((len(inner),3))
            g=np.full(len(inner),100.)
        adapt=.45 if name in ('left','right') else 1.
        args=(idx,posed[selected]*scale,dirs,n,g,pressure,inv[t[faces_to_move]],
              ref[faces_to_move],size[faces_to_move],incoming[faces_to_move]*adapt,
              inv[edges[e]],stiffness[e],residual,strict)
        terms.append(args)
    def objective(delta):
        x=np.zeros((len(rows),3))
        x[mvar]=delta
        g=x*damping
        f=np.sum(x*g)
        for args in terms:
            f+=_pose_energy(x,g,*args)
        return f*.5,g[mvar]
    opt=minimize(objective,np.zeros(len(bounds)),bounds=bounds,jac=True,method='L-BFGS-B',
                 options=dict(maxiter=steps,ftol=1.e-9,maxcor=8))
    correction=np.zeros_like(sf)
    correction[mvar]=opt.x/sf[mvar]
    w[rows,1:]+=correction
    w[rows,0]-=correction.sum(1)
    w=np.maximum(0.,w)
    w/=w.sum(1,keepdims=True)
    return j[ids],w[ids].astype('f4')


@njit(cache=True)
def penalty(v,grad,t,reference,size,lo,hi,limit,coeff):
    cost = 0.
    for i in range(len(t)):
        k = coeff[i]
        if k==0.:
            continue
        a,b,c = t[i]
        ux,uy,uz = v[b,0]-v[a,0],v[b,1]-v[a,1],v[b,2]-v[a,2]
        vx,vy,vz = v[c,0]-v[a,0],v[c,1]-v[a,1],v[c,2]-v[a,2]
        nx,ny,nz = uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx
        x,y,z = reference[i]
        orient = nx*x+ny*y+nz*z
        area = np.sqrt(nx*nx+ny*ny+nz*nz)
        angle = min(0.,orient-limit*size[i])
        width = area-min(hi*size[i],max(lo*size[i],area))
        if angle==0. and width==0.:
            continue
        k /= size[i]**2
        cost += k*(angle*angle+width*width)
        alpha = k*angle
        beta = k*width/max(area,1.e-12)
        fx,fy,fz = alpha*x+beta*nx,alpha*y+beta*ny,alpha*z+beta*nz
        gbx,gby,gbz = vy*fz-vz*fy,vz*fx-vx*fz,vx*fy-vy*fx
        gcx,gcy,gcz = fy*uz-fz*uy,fz*ux-fx*uz,fx*uy-fy*ux
        grad[b,0] += gbx
        grad[b,1] += gby
        grad[b,2] += gbz
        grad[c,0] += gcx
        grad[c,1] += gcy
        grad[c,2] += gcz
        grad[a,0] -= gbx+gcx
        grad[a,1] -= gby+gcy
        grad[a,2] -= gbz+gcz
    return cost


def candidate_axes(raw,pairs,t):
    """Separating axes of two source triangles, including coplanar edges."""
    a,b=raw[t[pairs]].transpose(1,0,2,3)
    e=a[:,[1,2,0]]-a
    f=b[:,[1,2,0]]-b
    n1=np.cross(e[:,0],e[:,1])[:,None]
    n2=np.cross(f[:,0],f[:,1])[:,None]
    axes=np.concatenate([n1,n2,np.cross(e[:,:,None],f[:,None]).reshape(-1,9,3),np.cross(e,n1),np.cross(f,n2)],axis=1)
    axes=unit(axes)
    side1=a@axes.transpose(0,2,1)
    side2=b@axes.transpose(0,2,1)
    g1=side2.min(1)-side1.max(1)
    g2=side1.min(1)-side2.max(1)
    diff=np.maximum(g1,g2)
    diff[norm(axes)<.5]=-1.e6
    rows=np.arange(len(diff))
    k=diff.argmax(1)
    normal=axes[rows,k]*np.where(g1[rows,k]>g2[rows,k],1.,-1.)[:,None]
    return normal,diff[rows,k]


def protect(raw,v,t,pairs,F=None):
    n,g=candidate_axes(raw,pairs,t)
    if F is not None:
        mean=F[t[pairs]].mean((1,2))
        n=unit(np.einsum('ijk,ik->ij',cofactor(mean),n))
    return n,g


@njit(cache=True)
def separate(v,grad,ids,normal,gap,coeff):
    value=0.
    for i in range(len(ids)):
        n=normal[i]
        for a in ids[i,0]:
            for b in ids[i,1]:
                distance=(v[b,0]-v[a,0])*n[0]+(v[b,1]-v[a,1])*n[1]+(v[b,2]-v[a,2])*n[2]
                need=gap[i]-distance
                if need>0.:
                    value+=coeff*need*need
                    for k in range(3):
                        grad[a,k]+=coeff*need*n[k]
                        grad[b,k]-=coeff*need*n[k]
    return value

def untangle(raw,v,t,pairs,F,base):
    height=np.ptp(raw[:,2])*3.
    scale=1000./height
    n=faces(raw,t)
    a=norm(n)
    b=faces(v,t)
    dot=(n*b).sum(1)
    size=norm(b)
    bad=((dot<.27*a*a)|(size<.56*a)|(size>1.88*a))&(a>height**2*1.e-12)
    if base is not None:
        ref=faces(base,t)
        bad|=(ref*b).sum(1)<.16*norm(ref)*a
    if len(pairs):
        normal,g=protect(raw,v,t,pairs,F)
    else:
        normal,g=np.empty((0,3)),np.empty(0)
    mask=g>1.e-10
    normal,g,pairs=normal[mask],g[mask],pairs[mask]
    bad[pairs.ravel()]=True
    if not bad.any():
        return v
    _,first,ids=np.unique(raw,axis=0,return_index=True,return_inverse=True)
    f=ids[t]
    zone=np.zeros(len(first),bool)
    for _ in range(2):
        zone[f[bad].ravel()]=True
        bad=zone[f].any(1)
    subset=np.unique(f[bad].ravel())
    tex=np.searchsorted(subset,f[bad])
    movable=zone[subset]
    origin=v[first[subset]]*scale
    terms=[]
    reference=n[bad]*scale**2
    a=a[bad]*scale**2
    q0,q1,q2=(raw[t[bad]]*scale).transpose(1,0,2)
    denom=np.maximum(norm(q1-q0),np.maximum(norm(q2-q0),norm(q2-q1)))
    width=a/np.maximum(denom,1.e-10)
    K=np.minimum(1.,width)**2
    K[a<1.e-8]=0.
    terms.append((unit(reference),a,.56,1.82,.26,K*4.e3))
    if base is not None:
        angle=unit(ref[bad])
        terms.append((angle,a,0.,float('inf'),.14,K*4.e3))
    link=np.searchsorted(subset,f[pairs])
    def objective(flat):
        x=np.zeros_like(origin)
        x[movable]=flat.reshape(-1,3)
        trial=origin+x
        loss=(x*x).sum()
        grad=x.copy()
        for args in terms:
            loss+=penalty(trial,grad,tex,*args)
        loss+=separate(trial,grad,link,normal,g*.18*scale,4.e3)
        return .5*loss,grad[movable].ravel()
    result=minimize(objective,np.zeros(int(movable.sum())*3),jac=True,method='L-BFGS-B',
                    options=dict(maxiter=260,maxcor=12,ftol=1.e-13))
    delta=np.zeros((len(first),3))
    delta[subset[movable]]=result.x.reshape(-1,3)/scale
    return v+delta[ids]
def weld(raw,v,t,h):
    points,first,ids=np.unique(raw,axis=0,return_index=True,return_inverse=True)
    short=cKDTree(points).query_pairs(h*1.e-6,output_type='ndarray')
    near=np.ones(len(short),bool)
    f=ids[t]
    e=f[:,[[0,1],[1,2],[2,0]]].reshape(-1,2)
    tiny=np.linalg.norm(points[e[:,0]]-points[e[:,1]],axis=1)<h*.00004
    take=near&~np.isin(short,np.unique(e[tiny])).any(1)
    graph=csr_matrix((np.ones(take.sum()),short[take].T),shape=(len(points),len(points)))
    groups=connected_components(graph,directed=False)[1][ids]
    _,pick,inv=np.unique(groups,return_index=True,return_inverse=True)
    rep=pick[inv]
    return raw[rep],v[rep],rep



def candidate(raw,neutral,trial,tri,surface,height,fit,J,W,j,w,native=False,crest=False):
    panel = Panel(raw,neutral,trial,tri,surface,height,fit,J,W,j,w,native)
    j,w = smooth_weights(panel)
    j,w = balance(panel,trial,j,w)
    v,F = panel.solve(j,w,crest=crest)
    # Tiny export differences can separate the two sides of a UV cut.
    # Keep the original indices, materials and tangent frames on both sides.
    source,projected,rep = weld(raw,v,tri,height)
    j,w = j[rep],w[rep]
    v = untangle(source,projected,tri,np.empty((0,2),int),F,neutral)
    pairs = overlaps(v,tri,panel.sheets)
    if len(pairs):
        trial = untangle(source,projected,tri,pairs,F,neutral)
        if norm(trial-projected).max() < height*.0006:
            v = trial
    j,w = balance(panel,v,j,w,conditioned=True)
    j,w = balance(panel,v,j,w,conditioned=True,residual=True)
    if native and crest:
        j,w = _collar_check(panel,v,j,w)
    return panel,v,j,w,F,projected


def _collar_check(panel,v,j,w):
    """The deepest clavicle dip in a wave can precede peak arm elevation."""
    repair = False
    for k,local in enumerate(panel.fit.get('creator_collar',())):
        r,m = fk(panel.points,panel.fit['parent'],local)
        garment = skin(v,panel.points,j,w,r,m)
        A = np.einsum('nj,njik->nik',w,r[j])
        severe,negative = _diagnose(v,garment,panel.tri,A)
        if not severe and not negative:
            continue
        body = skin(panel.surface.vertices,panel.points,panel.J,panel.W,r,m)
        panel.probes.append(('clavicle'+str(k),Surface(body,panel.surface.tri),r,m))
        repair = True
    if repair:
        return balance(panel,v,j,w,conditioned=True,residual=True)
    return j,w


def _diagnose(reference,target,tri,rotation=None):
    a,b = faces(reference,tri),faces(target,tri)
    size = norm(a)
    area = norm(b)
    if rotation is not None:
        a = np.einsum('nij,nj->ni',cofactor(rotation[tri].mean(1)),a)
    valid = size>1.e-12
    severe = ((area<.5*size)|(area>2.*size))&valid
    reversed_faces = ((a*b).sum(1)<=0.)&valid
    return int(severe.sum()),int(reversed_faces.sum())


def _shade(jac,old,new,tri):
    """Compose the smooth warp with the small local untangling rotation."""
    before,after = _normals(old,tri),_normals(new,tri)
    dot = (before*after).sum(1)
    cross = np.cross(before,after)
    active = (dot>-.999)&(norm(cross)>1.e-8)
    if not active.any():
        return jac
    matrix = np.zeros((int(active.sum()),3,3))
    matrix[:,[2,0,1],[1,2,0]] = cross[active]
    skew = matrix-matrix.transpose(0,2,1)
    rotation = np.eye(3)+skew+(skew@skew)/(1.+dot[active,None,None])
    jac[active] = rotation@jac[active]
    return jac


def conform(raw,neutral,trial,tri,surface,height,fit,J,W,j,w,native=False):
    """Return a verified candidate, or leave the original clearance untouched."""
    if not (300<=len(raw)<=90000 and 300<=len(tri)<=180000 and height>0.):
        return None
    if np.any(np.ptp(raw,axis=0)>height*np.array([.33,.30,.47])):
        return None
    relative = (raw[:,2]-surface.vertices[:,2].min())/height
    if relative.min()<.36 or relative.max()>.935 or relative.max()<.785:
        return None
    # Try the closer shoulder first. A garment with a narrow armhole or a
    # stiff upper edge can use the roomier fit if strain or contact fails.
    for crest in (True,False):
        result = _validated(raw,neutral,trial,tri,surface,height,fit,J,W,j,w,native,crest)
        if result is not None:
            return result
    return None


def _validated(raw,neutral,trial,tri,surface,height,fit,J,W,j,w,native,crest):
    panel,v,cj,cw,F,projected = candidate(
        raw,neutral.astype('f4').astype(float),trial.astype('f4').astype(float),
        tri,surface,height,fit,J,W,j,w,native,crest)
    v = v.astype('f4').astype(float)
    if not np.isfinite(v).all() or not np.isfinite(F).all() or not np.isfinite(cw).all():
        return None
    if np.any(cw<0.) or np.max(abs(cw.sum(1)-1.))>1.e-5:
        return None
    change = mass_change(j,w,cj,cw)
    if native and change.max()>.40001:
        return None
    movement = norm(v-raw)
    det = np.linalg.det(F)
    if (movement.max()>height*.025 or norm(projected-v).max()>height*.0008 or
            det.min()<.14 or det.max()>2.25):
        return None
    severe,negative = _diagnose(raw,v,tri)
    if negative or severe>max(2,int(len(tri)*.0001)):
        return None
    before = _diagnose(raw,trial,tri)
    max_bad = 0
    peak = None
    lowest = np.inf
    for name,mesh,r,m in panel.probes:
        p = skin(v,panel.points,cj,cw,r,m)
        if penetrates(p,tri,mesh):
            return None
        if name=='rest':
            continue
        A = np.einsum('nj,njik->nik',cw,r[cj])
        bad,flipped = _diagnose(v,p,tri,A)
        if flipped or bad>max(4,int(len(tri)*.001)):
            return None
        max_bad = max(max_bad,bad)
        if name=='reach1.0':
            previous = skin(trial,panel.points,j,w,r,m)
            oldA = np.einsum('nj,njik->nik',w,r[j])
            prior = _diagnose(trial,previous,tri,oldA)
            peak = dict(before=prior[0],after=bad,reversed_before=prior[1],reversed_after=flipped)
        lowest = min(lowest,mesh.project(p)[-1].min())
    z = (raw[:,2]-panel.center[2])/height
    strap = (z>.81)&(abs(raw[:,0]-panel.center[0])>.03*height)
    if not strap.any():
        return None
    rest_surface = panel.probes[0][1]
    gap = rest_surface.project(v)[-1]
    median = np.median(gap[strap])
    prior = np.median(rest_surface.project(trial[strap])[-1])
    if median>prior+height*.0005 or not peak or peak['after']>peak['before']:
        return None
    if median>=prior and peak['after']==peak['before'] and before[0]<=severe and not before[1]:
        return None
    if crest and (severe or max_bad):
        return None
    report = dict(status='Adjusted',rows=int((movement>1.e-6).sum()),
                  peak_mm=round(float(movement.max())*1000,3),
                  min_det=round(float(det.min()),4),max_det=round(float(det.max()),4))
    report['strap_fit'] = dict(method='Motion-constrained fit',probes=len(panel.probes),
        closer_crest=crest,
        strap_before_mm=round(float(prior)*1000,3),strap_after_mm=round(float(median)*1000,3),
        minimum_rest_mm=round(float(gap.min())*1000,3),minimum_posed_mm=round(float(lowest)*1000,3),
        rest_severe=severe,rest_reversed=negative,reach=peak,maximum_posed_severe=max_bad,
        maximum_weight_transfer=round(float(change.max()),5),
        median_weight_transfer=round(float(np.median(change)),5),authored_weights=False)
    return v,_shade(F,projected,v,tri),cj,cw,report
