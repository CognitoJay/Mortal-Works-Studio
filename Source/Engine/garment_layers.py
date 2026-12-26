"""Transfer separately authored sleeves, layered tops and their attached trim."""
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial.transform import Rotation
from garment_fit import Surface, _transfer, _long_edges, _move_layer
from garment_motion import Panel, balance, smooth_weights, _diagnose, _shade, norm
from garment_contact import overlaps, penetrates
from motion import skin, fk


def sleeve_transfer(v,surface,h,fit,J,W,threshold=.53):
    """Reject torso and opposite-arm donors in the narrow armpit gap."""
    names = fit['roles'].tolist()
    x = v[:,0]-.01*fit['world_cm'][names.index('pelvis'),0]
    if not len(v) or abs(np.median(x))<.055*h:
        return None
    sign = 1 if np.median(x)>0 else -1
    if np.min(x*sign)<.025*h:
        return None
    suffix = '.L' if sign>0 else '.R'
    roles = [key+suffix for key in ('upperarm','forearm','elbowSupport','shoulderSupport','hand')]
    active = np.isin(names,roles)
    mass = (W*active[J]).sum(1)
    keep = mass[surface.tri].mean(1)>threshold
    if not keep.any():
        return None
    arm = Surface(surface.vertices,surface.tri[keep])
    t,b,anchor,_,_ = arm.project(v)
    dist = norm(v-anchor)
    if np.quantile(dist,.95)>.045*h or dist.max()>.08*h:
        return None
    return _transfer(J,W,t,b,len(names))


def blur(v,j,w,h,sigma=.018):
    """A smooth arm field carries the whole circumference through flexion."""
    from bind04 import reduce_cols
    grid_size = .004*h
    dims = np.ptp(v,axis=0)/grid_size
    if np.prod(dims+2)>2.e6:
        return j,w
    x = ((v-v.min(0))/grid_size).T
    cell = tuple(np.rint(x).astype(int))
    shape = tuple(np.max(cell,axis=1)+1)
    channels = {}
    for bone in np.unique(j[w>0]):
        grid = np.zeros(shape)
        np.add.at(grid,cell,(w*(j==bone)).sum(1))
        field = gaussian_filter(grid,sigma/.004)
        channels[bone] = map_coordinates(field,x,order=1,mode='nearest')
    total = np.maximum(1.e-12,np.sum(list(channels.values()),axis=0))
    return reduce_cols({k:t/total for k,t in channels.items()},len(v))[:2]


class Layer(Panel):
    """On low-resolution patterns a cuff or lapel can bridge the body even
    with its corners outside. Sample edges and triangle interiors as well.
    """
    sleeve = False
    joined = False

    def configs(self):
        for name,r,m in super().configs():
            if self.sleeve and not self.joined and name.startswith(('turn','twist','bend')):
                continue
            yield name,r,m
        if self.sleeve:
            peak = self.clips['Elbows'][1][2]
            axis = Rotation.from_matrix(peak).as_rotvec()
            amounts = (1.,.8,.6,.4) if self.joined else (1.,.8,.6,.4,.2)
            for amount in amounts:
                R = Rotation.from_rotvec(axis*amount).as_matrix()
                yield 'elbow'+str(amount),*fk(self.points,self.fit['parent'],R)
        if 'Walk in place' in self.clips:
            walk = self.clips['Walk in place'][1]
            for i in (0,len(walk)//2):
                yield 'walk'+str(i),*fk(self.points,self.fit['parent'],walk[i])

    def setup(self):
        self.edges = _long_edges(self.raw,self.tri,self.h,.003)
        self.wide = _long_edges(self.raw,self.tri,self.h,.006)
        a,b,c = self.raw[self.tri].transpose(1,0,2)
        longest = np.maximum(np.maximum(norm(a-b),norm(b-c)),norm(a-c))
        self.extra = self.tri[longest>.006*self.h]

    def projections(self,v,j,w):
        if not hasattr(self,'edges'):
            self.setup()
        samples = []
        for name,mesh,r,m in self.probes:
            p = skin(v,self.points,j,w,r,m)
            R = np.einsum('nj,njik->nik',w,r[j])
            _,_,_,n,g = mesh.project(p)
            normal = np.einsum('nij,ni->nj',R,n)
            samples.append((name,g*self.scale-.28,normal,None))
            for rows,factors in ((self.edges,(.5,.5)),(self.wide,(.25,.75)),
                                 (self.wide,(.75,.25)),(self.extra,(1./3,)*3)):
                if not len(rows):
                    continue
                q = np.einsum('nij,i->nj',p[rows],factors)
                _,_,_,n,g = mesh.project(q)
                for ix in rows.T:
                    grad = np.einsum('nij,ni->nj',R[ix],n)
                    samples.append(('edge',g*self.scale-.33,grad,ix))
        return samples


class Sleeve(Layer):
    sleeve = True


class Sewn(Sleeve):
    joined = True

    def swing_peaks(self):
        # Peak sleeve travel can be out of phase with the planted foot.
        if 'Walk in place' not in self.clips:
            return
        walk = self.clips['Walk in place'][1]
        roles = self.fit['roles'].tolist()
        peaks = [np.argmax(norm(Rotation.from_matrix(walk[:,roles.index(j)]).as_rotvec()))
                 for j in ('forearm.L','forearm.R') if j in roles]
        for i in sorted(set(peaks)-{0,len(walk)//2}):
            r,m = fk(self.points,self.fit['parent'],walk[i])
            body = skin(self.surface.vertices,self.points,self.J,self.W,r,m)
            self.probes.append(('swing'+str(i),Surface(body,self.surface.tri),r,m))
        for amount in (.83,.90,.96):
            r,m = self.raised(amount)
            body = skin(self.surface.vertices,self.points,self.J,self.W,r,m)
            self.probes.append(('lift'+str(amount),Surface(body,self.surface.tri),r,m))


def _check(panel,v,j,w):
    maximum = 0
    minimum = np.inf
    for name,mesh,r,m in panel.probes:
        p = skin(v,panel.points,j,w,r,m)
        if name=='rest':
            severe,rev = _diagnose(panel.raw,v,panel.tri)
        else:
            A = np.einsum('nj,njik->nik',w,r[j])
            severe,rev = _diagnose(v,p,panel.tri,A)
        if rev or severe>max(2,len(panel.tri)//1000) or penetrates(p,panel.tri,mesh):
            return None
        if len(overlaps(p,panel.tri,panel.sheets,include_adjacent=panel.joined)):
            return None
        minimum = min(minimum,float(mesh.project(p)[-1].min()))
        maximum = max(maximum,severe)
    return dict(probes=len(panel.probes),maximum_posed_severe=maximum,
                minimum_mm=round(minimum*1000.,3))


def fit_layer(raw,tri,surface,h,fit,J,W,j,w,sleeve,joined=False):
    if len(raw)>60000 or len(raw)<100 or not len(tri):
        return None
    if np.any(np.ptp(raw,axis=0)>h*np.array([.43,.34,.53])):
        return None
    model = Sleeve if sleeve else Layer
    if joined:
        from garment_stitch import diffuse,relax,seam_limits
        if len(raw)>28000:
            return None
        model = Sewn
        j,w = diffuse(raw,tri,j,w,h)
    elif sleeve:
        j,w = blur(raw,j,w,h)
    panel = model(raw,raw,raw,tri,surface,h,fit,J,W,j,w,False)
    if not sleeve:
        j,w = smooth_weights(panel)
    j,w = balance(panel,raw,j,w)
    step = 12. if sleeve and not joined else 14.
    v,F = panel.solve(j,w,step=step,pull=0.,smooth=.14,contact=180.,
                      area=180.,pressure=45.,outer=5,iters=90)
    j,w = balance(panel,v,j,w,conditioned=True)
    j,w = balance(panel,v,j,w,conditioned=True,residual=True)
    rounded = v.astype('f4').astype(float)
    proof = None if joined else _check(panel,rounded,j,w)
    if not joined:
        v = rounded
    if not proof:
        panel.v = v
        v,F = panel.solve(j,w,step=step,pull=0.,smooth=.12,contact=180.,
                          area=180.,pressure=45.,outer=3,iters=75)
        j,w = balance(panel,v,j,w,conditioned=True,residual=True)
        if joined:
            panel.swing_peaks()
        rounded = v.astype('f4').astype(float)
        proof = _check(panel,rounded,j,w)
    if joined and not proof:
        previous = v = rounded
        saved = seam_limits(panel,v,j,w)
        for cycle in range(11):
            result = relax(panel,v,j,w,saved,min(24.,.35*2**cycle))
            if result is None:
                break
            v,j,w = result
            rounded = v.astype('f4').astype(float)
            proof = _check(panel,rounded,j,w)
            if proof:
                F = _shade(F,previous,rounded,tri)
                proof['seam_passes'] = cycle+1
                break
    v = rounded
    if joined and proof and _diagnose(raw,v,tri)[0]:
        previous,old_j,old_w = v,j,w
        saved = {}
        for cycle in range(6):
            result = relax(panel,v,j,w,saved,.8*2**cycle,restore=True)
            if result is None:
                break
            v,j,w = result
            rounded = v.astype('f4').astype(float)
            if _diagnose(raw,rounded,tri)!=(0,0):
                continue
            check = _check(panel,rounded,j,w)
            if check and not check['maximum_posed_severe']:
                proof.update(check,rest_passes=cycle+1)
                v = rounded
                F = _shade(F,previous,v,tri)
                break
        if 'rest_passes' not in proof:
            v,j,w = previous,old_j,old_w
    if proof:
        proof['rest_severe'] = _diagnose(raw,v,tri)[0]
    if not proof or not np.isfinite(v).all() or not np.isfinite(F).all():
        return None
    det = np.linalg.det(F)
    if det.min()<.25 or det.max()>2.2 or np.max(norm(v-raw))>.024*h:
        return None
    return v,F,j,w,proof


def _components(items):
    """Keep each multi-material garment together. Join distinct meshes only
    when their patterns share a real cut edge in the supplied geometry.
    """
    owner = np.arange(len(items))
    for i,row in enumerate(items):
        left = row['original']
        for k in range(i):
            right = items[k]['original']
            same = left.get('mesh',row['index'])==right.get('mesh',items[k]['index'])
            if not same:
                a,b = left['position'],right['position']
                if np.any(a.min(0)>b.max(0)) or np.any(b.min(0)>a.max(0)):
                    continue
                xyz = np.vstack([a,b])
                _,labels = np.unique(xyz,axis=0,return_inverse=True)
                common = np.intersect1d(labels[:len(a)],labels[len(a):])
                same = len(common)>=3
            if same:
                owner[owner==owner[i]] = owner[k]
    for key in np.unique(owner):
        yield [items[k] for k in np.flatnonzero(owner==key)]


def _close_seam(group,offsets,raw,j,w,surface,fit,J,W,review):
    """Preserve the supplied rest cut and use a common attachment on it."""
    _,ids = np.unique(raw,axis=0,return_inverse=True)
    sleeve = np.repeat([entry['kind']=='sleeve' for entry in group],np.diff(offsets))
    common = np.isin(ids,np.intersect1d(ids[sleeve],ids[~sleeve]))
    if common.any():
        t,b,*_ = surface.project(raw[common])
        j[common],w[common] = _transfer(J,W,t,b,len(fit['roles']))
    method = 'Body triangle transfer with shared seam'
    for k,row in enumerate(group):
        span = slice(offsets[k],offsets[k+1])
        row['item']['status'] = method
        part = row['original']
        if review:
            part['garment_adjusted'] = False
            row['item']['clearance'] = dict(status='Review',review='Check layered motion and seams')
        yield row['index'],part,j[span],w[span],method


def adjust_groups(items,surface,h,fit,J,W,clearance=True):
    """Return per-primitive edits. Split the answer using the original row
    counts so no material, UV split or accessory changes its exported slot.
    """
    for group in _components(items):
        kinds = {row['kind'] for row in group}
        if kinds=={'trim'}:
            continue
        sleeve = 'sleeve' in kinds
        joined = sleeve and 'top' in kinds
        if not clearance and not joined:
            continue
        offsets = np.cumsum([0]+[len(row['j']) for row in group])
        if offsets[-1]>60000:
            continue
        raw = np.vstack([row['original']['position'] for row in group])
        tri = np.vstack([row['original']['triangles'].astype('i4')+offsets[k] for k,row in enumerate(group)])
        j,w = (np.vstack([row[key] for row in group]) for key in ('j','w'))
        if not clearance:
            yield from _close_seam(group,offsets,raw,j,w,surface,fit,J,W,False)
            continue
        if joined:
            for k,row in enumerate(group):
                if row['kind']!='sleeve':
                    continue
                r = slice(offsets[k],offsets[k+1])
                # The seam also touches the torso. Favour donors on the
                # moving side before diffusing across that cut edge.
                donor = sleeve_transfer(raw[r],surface,h,fit,J,W,threshold=.55)
                if donor:
                    j[r],w[r] = donor
        result = fit_layer(raw,tri,surface,h,fit,J,W,j,w,sleeve,joined)
        if not result:
            if joined:
                yield from _close_seam(group,offsets,raw,j,w,surface,fit,J,W,True)
                continue
            for row in group:
                row['item']['clearance']['review'] = 'Check layered motion and seams'
            continue
        v,F,j,w,proof = result
        for k,row in enumerate(group):
            r = slice(offsets[k],offsets[k+1])
            part = row['original']
            delta = norm(v[r]-part['position'])
            _move_layer(part,v[r],F[r])
            method = 'Motion-constrained sleeve transfer' if sleeve else 'Motion-constrained pattern transfer'
            if joined:
                method = 'Motion-constrained sewn sleeve and bodice'
            report = dict(status='Adjusted',rows=int((delta>1.e-6).sum()),
                          peak_mm=round(float(delta.max())*1000,3),motion_clearance=proof)
            row['item'].update(status=method,clearance=report)
            yield row['index'],part,j[r],w[r],method
