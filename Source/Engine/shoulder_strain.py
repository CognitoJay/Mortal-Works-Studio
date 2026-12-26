"""Full-resolution tangent checks and bounded corrections for the arm solver."""
import numpy as np
from scipy.optimize import minimize
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

from anatomy04 import length


def _dot(a, b):
    return np.einsum('ij,ij->i', a, b)


def _unit(a):
    return a / np.maximum(length(a)[:, None], 1.e-18)


def differential(v, t):
    """Sparse operator taking posed positions to paired rest-unit tangents."""
    a, b, c = v[t].transpose(1, 0, 2)
    d, e = b-a, c-a
    scale = length(d)
    along = _dot(d, e)/scale**2
    height = length(np.cross(d, e))/scale
    data = np.column_stack((-1./scale, 1./scale, np.zeros(len(t)),
                            (along-1.)/height, -along/height, 1./height))
    return csr_matrix((data.ravel(), np.tile(t, (1, 2)).ravel(),
                       np.arange(2*len(t)+1, dtype='i4')*3), shape=(2*len(t), len(v)))


def _principal(f):
    """Two singular values of each triangle's 3 by 2 tangent map."""
    u, v = f[::2], f[1::2]
    n = np.cross(u, v)
    area = np.sqrt(_dot(n, n)+1.e-12)
    trace = _dot(u, u)+_dot(v, v)
    spread = np.sqrt(np.maximum(trace**2-4.*area**2, 1.e-16))
    hi = np.sqrt(np.maximum(.5*(trace+spread), 1.e-12))
    lo = area/hi
    return u, v, n, area, spread, hi, lo


def _transport(rot, j, w, tri, normals):
    blend = np.einsum('nk,nkij->nij', w, rot[j])
    return _unit(np.einsum('nij,nj->ni', blend[tri].mean(1), normals))


class Region:
    """Neutral topology shared by all samples and all competing solutions."""
    def __init__(self, surface, t):
        self.s = surface
        a, b, c = surface.q[t].transpose(1, 0, 2)
        n = np.cross(b-a, c-a)
        valid = length(n) > 1.e-10
        self.normals = _unit(n[valid])
        self.t = t[valid]
        ids, ix = np.unique(self.t, return_inverse=True)
        self.ids = ids
        self.tri = ix.reshape(-1, 3)
        self.v = surface.q[ids]
        self.M = differential(self.v, self.tri)

    def measures(self, joints, weights):
        j = joints[self.ids]
        w = weights[self.ids].astype(float)
        w /= w.sum(1, keepdims=True)
        for pose in self.s.poses:
            p = self.s.skin(self.v, j, w, pose)
            _, _, n, area, _, hi, lo = _principal(self.M@p)
            guide = _transport(pose[0], j, w, self.tri, self.normals)
            yield area, _dot(n, guide)/area, lo, hi

    def assess(self, j, w, axis=.31, turn=.32, area_lo=.524, area_hi=1.963):
        flags = np.zeros(len(self.t), dtype=bool)
        metrics = []
        for area, align, lo, hi in self.measures(j, w):
            flags |= ((lo < axis) | (hi > 3.1) | (align < turn)
                      | (area < area_lo) | (area > area_hi))
            metrics.append([np.count_nonzero(m) for m in
                            [align < 0., lo < .20, area < .5, area > 2., hi > 3.]])
        return self.t[flags], np.array(metrics)


class Correction:
    """Move only the current nonzero influences of affected vertices.

    The largest influence compensates for the other three, keeping unit
    mass. The full ring of incident faces constrains each adjustment.
    """
    def __init__(self, surface, j, w, active, rescue):
        self.s = surface
        self.j, self.w = j, w
        self.rescue = rescue
        self.limits = None
        candidates = np.unique(active)
        free = np.zeros(len(surface.q), dtype=bool)
        free[candidates] = True
        # Include independently indexed render seams in the local solve.
        tree = cKDTree(surface.q)
        dist, near = tree.query(surface.q[candidates], k=7, distance_upper_bound=3.5e-5)
        free[near[dist < 3.5e-5]] = True
        if rescue or surface.profile > 0.:
            free[surface.t[free[surface.t].any(1)]] = True
        free &= surface.free
        self.region = Region(surface, surface.t[free[surface.t].any(1)])
        self.free = free[self.region.ids]
        self.axis, self.turn = (.32, .31) if rescue else (.31, .32)
        self.low, self.high = (.36, 2.7) if rescue else (.524, 1.963)
        self.strength = .023 if rescue else .045
        self.fold, self.under, self.stretch, self.signed = 4., 2.5, .14, 0.
        self.reg, self.smoothing, self.delta = .0003, .00015, .16 if rescue else .15
        if not rescue and surface.profile > 0.:
            self.low, self.high, self.strength = .538, 1.916, .18
            self.reg, self.smoothing, self.delta = .000065, .00045, .125

    def prepare(self):
        region = self.region
        idx = region.ids
        j = self.j[idx]
        w = self.w[idx].astype(float)
        order = np.argsort(-w, axis=1)
        self.bones = j = np.take_along_axis(j, order, axis=1)
        w = np.take_along_axis(w, order, axis=1)
        self.mass = w = w/w.sum(1, keepdims=True)
        self.M, self.R = region.M, region.M.T.tocsr()
        self.terms = []
        diag = np.zeros((len(idx), 3))
        for pose in self.s.poses:
            d = self.s.deltas(region.v, j, pose)
            p = region.v+np.einsum('nk,nkj->nj', w, d)
            jac = d[:, 1:]-d[:, :1]
            diag += np.sum(jac**2, axis=-1)
            guide = _transport(pose[0], j, w, region.tri, region.normals)
            self.terms.append((p, jac, guide, self.M@p))
        # A needle triangle can be thousands of times more sensitive to
        # the same weight change than an ordinary face. Scale each variable
        # using its pose Jacobian and the incident rest differentials.
        diag *= np.asarray(self.M.multiply(self.M).sum(0)).ravel()[:, None]
        self.scale = scale = 1./np.sqrt(16.+diag/len(self.terms))
        scale[~self.free] = 0.
        scale[w[:, 1:] < 1.e-10] = 0.
        self.rows = np.nonzero(scale)
        delta = self.delta
        lower = -np.minimum(w[:, 1:], delta)
        upper = np.minimum(np.full_like(lower, delta), .32*w[:, 0, None])
        return np.column_stack((lower[self.rows], upper[self.rows]))/scale[self.rows][:, None]

    def objective(self, x):
        shift = np.zeros_like(self.scale)
        shift[self.rows] = x*self.scale[self.rows]
        grad = np.zeros_like(shift)
        cost = 0.
        for i, (p, jac, guide, f0) in enumerate(self.terms):
            y = p+np.einsum('ni,nij->nj', shift, jac)
            f = self.M@y
            u, v, n, area, spread, hi, lo = _principal(f)
            under = np.minimum(lo-self.axis, 0.)
            over = np.maximum(hi-3.1, 0.)
            backwards = np.minimum(_dot(guide, n)-self.turn*area-.025, 0.)
            lower, upper = self.limits[i] if self.limits is not None else (self.low, self.high)
            low = np.minimum(area-lower, 0.)
            high = np.maximum(area-upper, 0.)
            cost += (self.strength*(self.fold*(low@low)+high@high)
                     + self.smoothing*np.sum((f-f0)**2)+self.under*(under@under)
                     + self.stretch*(over@over)+5.*(backwards@backwards))
            # Derivatives through the larger singular value, trace and area.
            gb = 2.*self.stretch*over-2.*self.under*under*lo/hi
            if self.signed:
                # A signed projected width also gives a useful gradient
                # when an almost edge-on triangle starts to fold back.
                width = _dot(n, guide)/hi
                hinge = np.minimum(0., width-.154)
                cost += self.signed*np.sum(hinge**2)
                gb -= 2.*self.signed*hinge*width/hi
            gs = gb*hi/(2.*spread)
            ga = (2.*self.strength*(self.fold*low+high)+2.*self.under*under/hi
                  - gb*area/(hi*spread)-10.*self.turn*backwards)
            gn = n*(ga/area)[:, None]+guide*(10.*backwards)[:, None]
            if self.signed:
                gn += guide*(2.*self.signed*hinge/hi)[:, None]
            adj = np.empty_like(f)
            adj[::2] = 2.*gs[:, None]*u+np.cross(v, gn)
            adj[1::2] = 2.*gs[:, None]*v+np.cross(gn, u)
            adj += 2.*self.smoothing*(f-f0)
            grad += np.einsum('ni,nji->nj', self.R@adj, jac)
        return cost+self.reg*np.sum(x*x), grad[self.rows]*self.scale[self.rows]+2.*self.reg*x

    def expand(self, x):
        return x

    def solve(self):
        if not self.free.any() or len(self.region.t) > 75000:
            return self.j, self.w
        bounds = self.prepare()
        if not len(bounds):
            return self.j, self.w
        result = minimize(self.objective, np.zeros(len(bounds)), jac=True, method='L-BFGS-B',
                          bounds=bounds, options={'maxiter': 90 if self.rescue else 84,
                                                   'gtol': 1.e-6, 'ftol': 1.e-12, 'maxcor': 8})
        if not np.isfinite(result.fun) or not np.isfinite(result.x).all():
            return self.j, self.w
        change = np.zeros_like(self.scale)
        change[self.rows] = self.expand(result.x)*self.scale[self.rows]
        w = self.mass.copy()
        w[:, 1:] += change
        w[:, 0] -= change.sum(1)
        w = np.maximum(w, 0.)
        w /= w.sum(1, keepdims=True)
        joints, weights = self.j.copy(), self.w.copy()
        idx = self.region.ids[self.free]
        joints[idx] = self.bones[self.free]
        weights[idx] = w[self.free]
        joints[weights == 0.] = 0
        return joints, weights

def _score(stats):
    # First preserve orientation and a usable minimum width. Relative area
    # distortion and extreme elongation break ties across the sampled poses.
    return float(np.sum(stats@[8., 4., .055, .055, .6]))


def _region(surface):
    mid = surface.q[surface.t].mean(1)
    x, y, z = mid.T
    mask = (abs(x) < .24) & (z > .621) & (z < .901)
    for elbow in surface.arms[:, 1]:
        mask |= length(mid-elbow) < .086
    return Region(surface, surface.t[mask])


def finalize(surface, joints, weights, transfer):
    from shoulder_seams import preserve
    zone = _region(surface)
    prior_j, prior_w = surface.j, surface.w
    active, before = zone.assess(prior_j, prior_w)
    best = (prior_j, prior_w, before, 'prior')

    def consider(j, w, report, method):
        nonlocal best
        if (np.isfinite(w).all() and np.all(w >= 0.) and
                np.max(abs(w.sum(1)-1.)) <= 1.e-6 and _score(report) < _score(best[2])):
            best = (j, w, report, method)

    def improve(j, w, problem, method, group=None):
        def solve(j, w, affected, rescue):
            if group is not None:
                from shoulder_coupled import Coupled
                return Coupled(surface, j, w, affected, rescue, group).solve()
            return Correction(surface, j, w, affected, rescue).solve()

        if not len(problem):
            return
        j, w = solve(j, w, problem, False)
        remaining, first = zone.assess(j, w, .32, .31, .36, 2.7)
        consider(j, w, first, method)
        if len(remaining) and np.any(first[:, :2]):
            j, w = solve(j, w, remaining, True)
            _, final = zone.assess(j, w)
            consider(j, w, final, method+' + neighbours')

    group = None
    if surface.profile > 0.:
        from shoulder_coupled import tie
        joints, weights, group = tie(zone, joints, weights)
    problem, field = zone.assess(joints, weights)
    consider(joints, weights, field, 'shared field')
    improve(joints, weights, problem, 'shared field + local', group)
    # A connected poncho or very sparse mesh may not have distinct sleeves.
    # Compare a local correction that retains the original memberships.
    if best[3] == 'prior' or np.sum(best[2][:, :2]) > np.sum(before[:, :2]):
        improve(prior_j, prior_w, active, 'local only')
    j, w, stats, method = best
    # On a resolved shoulder, share the correction across nearby UV copies.
    # Keep the previous fit if the original poses acquire a reversal or a
    # collapsed axis, or if their combined area and stretch score increases.
    if group is not None and method.startswith('shared field') and len(zone.t) > 56000:
        from shoulder_press import refine
        j2, w2 = refine(surface, j, w, group)
        if w2 is not w:
            _, revised = zone.assess(j2, w2)
            if np.all(revised[:, :2] <= stats[:, :2]) and _score(revised) <= _score(stats):
                j, w, stats = j2, w2, revised
                method += ' + forward reach'
    from shoulder_sleeve import relieve, stabilize
    sleeve = {}
    improved = relieve(zone, j, w, stats)
    if improved is not None:
        j, w, stats, sleeve = improved
        method += ' + sleeve'
    seam = {}
    if method != 'prior':
        j, w, seam = preserve(zone, j, w, group is not None and method.startswith('shared field'))
        if seam.get('adjusted'):
            _, stats = zone.assess(j, w)
    final = stabilize(zone, j, w)
    if final is not None:
        j, w, sleeve['local_repair'] = final
        method += ' + isolated repair'
        _, stats = zone.assess(j, w)
    edge_info = {}
    if 'forward reach' in method:
        from shoulder_gaps import align
        j, w, edge_info = align(surface, j, w)
        if edge_info:
            _, stats = zone.assess(j, w)
    report = dict(method=method, max_reassigned_weight=transfer, triangles=len(zone.t),
                  samples=['lift', 'partial', 'elbows', 'look left', 'look right',
                           'lift and turn left', 'lift and turn right', 'body check'],
                  metrics=['reversed', 'min_axis_under_0.2', 'area_under_0.5',
                           'area_over_2', 'max_axis_over_3'],
                  prior=before.tolist(), fitted=stats.tolist(), seams=seam,
                  contour_strength=surface.profile, sleeve=sleeve)
    if edge_info:
        report['edge_alignment'] = edge_info
    return j, w, report
