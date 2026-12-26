"""Redistribute extreme arm motion across a connected sleeve.

A fused armpit can join the ribs to the elbow with only a few edges. Here
the fitting variables are skin weights alone. Bone positions, range of
motion, triangle indices and rest positions remain unchanged.
"""
import numpy as np
from scipy.sparse import csr_matrix, diags
from scipy.sparse.csgraph import dijkstra
from scipy.sparse.linalg import spsolve
from scipy.spatial.transform import Rotation

import motion
from anatomy04 import length
from shoulder_fit import _ramp
from shoulder_strain import Correction


def _swings(surface):
    """Additional forward, diagonal and lateral swings with a folded elbow."""
    s = surface
    local = np.broadcast_to(np.eye(3), (3, len(s.names), 3, 3)).copy()
    for side, sign in [('L', 1.), ('R', -1.)]:
        for role, angles in [
                ('upperarm', [[-90., -90., -20.], [-100., 0., 0.], [0., -115., -25.]]),
                ('forearm', [[-65., -35., -30.], [-90., -30., -10.], [-90., -20., 0.]])]:
            vectors = np.asarray(angles)*[1., sign, sign]
            local[:, s.names.index(role+'.'+side)] = Rotation.from_rotvec(
                np.deg2rad(vectors)).as_matrix()
    motion.drive_supports(local, s.names)
    return [motion.fk(s.points, s.parent, pose) for pose in local]


def _edges(t):
    e = np.column_stack((t.ravel(), np.roll(t, -1, axis=1).ravel()))
    return np.unique(np.sort(e, axis=1), axis=0)


class Sleeve:
    def __init__(self, s):
        self.s = s
        self.poses = [s.poses[i] for i in (0, 2, 5)]+_swings(s)
        x, _, z = s.q.T
        keep = (abs(x) > .045) & (abs(x) < .32) & (z > .50) & (z < .864) & s.free
        self.ids, t = np.unique(s.t[keep[s.t].any(1)], return_inverse=True)
        self.v = s.q[self.ids]
        self.edge = _edges(t.reshape(-1, 3))
        a, b = self.edge.T
        self.rest = length(self.v[a]-self.v[b])

    def growth(self, j, w):
        a, b = self.edge.T
        change = np.zeros(len(a))
        for pose in self.poses:
            p = self.s.skin(self.v, j[self.ids], w[self.ids], pose)
            change = np.maximum(change, length(p[a]-p[b])-self.rest)
        return change

    def selected(self, growth, cutoff):
        return self.ids[self.edge[growth > cutoff]]

    def project(self, palette, w, ids):
        """Reduce the diffused field to four roles with minimal pose error.

        The inverse Gram matrix is restricted to changes of zero summed
        mass. Eliminating one role at a time then has a closed-form cost.
        """
        n, roles = w.shape
        gram = np.zeros((n, roles, roles))
        poses = self.s.poses+self.poses
        for pose in poses:
            d = self.s.deltas(self.s.q[ids], palette, pose)
            gram += d@d.transpose(0, 2, 1)
        h = np.linalg.inv(gram/len(poses)+.012**2*np.eye(roles))
        u = h.sum(1)
        h -= u[:, :, None]*u[:, None, :]/u.sum(1)[:, None, None]
        live = np.ones((n, roles), bool)
        row = np.arange(n)
        for _ in range(roles-4):
            diag = np.maximum(np.diagonal(h, axis1=1, axis2=2), 1.e-14)
            # Remove negative entries first if the projection introduced any.
            score = w*abs(w)/diag
            i = np.argmin(np.where(live, score, np.inf), axis=1)
            d = h[row, i]
            change = d/diag[row, i, None]
            w -= change*w[row, i, None]
            h -= change[:, :, None]*d[:, None, :]
            w[row, i] = 0.
            live[row, i] = False
        cols = np.argsort(-w, axis=1)[:, :4]
        mass = np.maximum(0., np.take_along_axis(w, cols, axis=1))
        mass /= mass.sum(1, keepdims=True)
        return np.take_along_axis(palette, cols, axis=1), mass

    def spread(self, j, w, active):
        """Smooth over the indexed surface only, never through empty air."""
        v = self.s.q
        x, _, z = v.T
        keep = (abs(x) > .045) & (z > .431) & (z < .850) & self.s.free
        e = _edges(self.s.t[keep[self.s.t].all(1)])
        a, b = np.concatenate((e, e[:, ::-1])).T
        distance = length(v[a]-v[b])
        shape = (len(v), len(v))
        graph = csr_matrix((distance, (a, b)), shape=shape)
        dist = dijkstra(graph, indices=np.unique(active), min_only=True, limit=.109)
        blend = 1.-_ramp(dist, .020, .109)
        rows = np.flatnonzero((blend > 0) & keep)
        if not 1 <= len(rows) <= 14000:
            return None
        # A screened surface Laplacian anchors the outer rim of the patch.
        conductance = np.clip((.044/np.maximum(distance, .001))**2, .02, 600.)
        adj = csr_matrix((conductance, (a, b)), shape=shape)
        lap = diags(adj.sum(1).A1+1.)-adj
        palette = self.s.palette[self.s.side]
        old = np.zeros_like(palette, dtype=float)
        for col in range(4):
            old += (palette == j[:, col, None])*w[:, col, None]
        delta = spsolve(lap[rows][:, rows], lap[rows]@old-old[rows])
        mixed = old[rows]-delta*blend[rows, None]
        if not np.isfinite(mixed).all():
            return None
        out_j, out_w = j.copy(), w.copy()
        out_j[rows], out_w[rows] = self.project(palette[rows], mixed, rows)
        out_j[out_w == 0.] = 0
        return out_j, out_w


class Guard(Correction):
    """Include length growth along every incident edge of a changed vertex."""
    def __init__(self, sleeve, j, w, ids, iteration):
        s = sleeve.s
        if iteration == 0:
            around = np.zeros(len(s.q), bool)
            around[ids] = True
            ids = s.t[around[s.t].any(1)]
        super().__init__(s, j, w, ids, False)
        self.poses = sleeve.poses
        self.axis, self.turn = .272, .154
        self.low, self.high = .546, 1.923
        self.reg, self.smoothing, self.delta = .00008, .0003, .40
        self.under, self.stretch = 7., .019
        self.strength, self.fold, self.signed, self.force = [
            (.055, 12., 9., .9), (.084, 20., 18., .6), (.011, 6., 25., .19)][iteration]

    def prepare(self):
        bounds = super().prepare()
        e = _edges(self.region.tri)
        a, b = e.T
        v = self.region.v
        self.rest = length(v[a]-v[b])
        self.diff = csr_matrix((np.tile([1., -1.], len(e)), e.ravel(), 2*np.arange(len(e)+1)),
                               shape=(len(e), len(v)))
        self.reverse = self.diff.T.tocsr()
        self.moves = []
        for pose in self.poses:
            d = self.s.deltas(v, self.bones, pose)
            p = v+np.einsum('nk,nkj->nj', self.mass, d)
            self.moves.append((p, d[:, 1:]-d[:, :1]))
        return bounds

    def objective(self, x):
        cost, gradient = super().objective(x)
        shift = np.zeros_like(self.scale)
        shift[self.rows] = x*self.scale[self.rows]
        g = np.zeros_like(shift)
        for p, jac in self.moves:
            y = p+np.einsum('ni,nij->nj', shift, jac)
            diff = self.diff@y
            dist = np.maximum(length(diff), 1.e-10)
            excess = np.maximum(0., dist-self.rest-.016)
            cost += self.force*np.sum(430.*excess**2+860000.*excess**4)
            adj = diff*(self.force*excess*(860.+3440000.*excess**2)/dist)[:, None]
            g += np.einsum('ni,nji->nj', self.reverse@adj, jac)
        return cost, gradient+g[self.rows]*self.scale[self.rows]


def _quality(stats, growth):
    # Open the sleeve only if the result retains or improves the number
    # of usable tangents. Compare lengths and area among viable candidates.
    reverse, sliver, small, large, long = stats.sum(0)
    return (int(2*reverse+sliver), float(growth.max()+.000002*(small+large+2*long)))


def relieve(zone, source_j, source_w, before):
    s = zone.s
    if not 100 <= len(zone.t) <= 56000 or s.profile > 0.:
        return None
    sleeve = Sleeve(s)
    prior = sleeve.growth(source_j, source_w)
    active = sleeve.selected(prior, .039)
    if not len(active):
        return None
    smoothed = sleeve.spread(source_j, source_w, active)
    if smoothed is None:
        return None
    j, w = smoothed
    touched = np.any((j != source_j) | (w != source_w), 1)[zone.t].any(1)
    best, result = _quality(before, prior), None
    for k in range(3):
        growth = sleeve.growth(j, w)
        severe = np.zeros(len(zone.t), bool)
        for area, normal, lo, hi in zone.measures(j, w):
            severe |= (normal < .127) | (lo < .26)
            if k < 2:
                severe |= ((area < .531) | (area > 1.976)) & touched
        stretched = sleeve.selected(growth, .025) if k < 2 else np.empty(0, int)
        ids = np.unique(np.concatenate((stretched.ravel(), zone.t[severe].ravel())))
        if not len(ids):
            break
        j, w = Guard(sleeve, j, w, ids, k).solve()
        if not np.isfinite(w).all() or np.any(w < 0.) or np.max(abs(w.sum(1)-1.)) > 1.e-6:
            break
        _, stats = zone.assess(j, w)
        growth = sleeve.growth(j, w)
        value = _quality(stats, growth)
        if (value < best and growth.max() < prior.max()
                and stats[:, 0].sum() <= before[:, 0].sum()):
            best = value
            result = j, w, stats, dict(iterations=k+1, affected_edges=len(active),
                                       prior_max_growth_H=float(prior.max()),
                                       fitted_max_growth_H=float(growth.max()))
        if k and not np.any(stats[:, :2]):
            break
    return result


def stabilize(zone, source_j, source_w):
    """Repair a residual isolated fold and check the whole shoulder and elbow.

    Only try this on sparse, highly stressed arms. A broad multi-face failure
    needs the distribution solve above. Isolated failures can use one local
    ring for a pure elbow bend or a wider patch for combined rotations.
    """
    from shoulder_strain import Region
    s = zone.s
    if (s.profile > 0. or np.any(s.lateral) or
            not 100 <= len(zone.t) <= 56000):
        return None
    sleeve = Sleeve(s)
    prior = sleeve.growth(source_j, source_w)
    if not len(prior) or prior.max() < .025:
        return None
    mid = s.q[s.t].mean(1)
    x, _, z = mid.T
    mask = (abs(x) < .24) & (z > .621) & (z < .901)
    for elbow in s.arms[:, 1]:
        mask |= length(mid-elbow) < .106
    expanded = Region(s, s.t[mask & s.free[s.t].any(1)])
    j, w = source_j, source_w
    _, first = expanded.assess(j, w)
    current = first
    passes = []
    for bend in [True, False]:
        if not current[:, :2].any():
            break
        if bend and not current[2, :2].any():
            continue
        affected = np.zeros(len(expanded.t), bool)
        for i, (_, n, lo, _) in enumerate(expanded.measures(j, w)):
            if i in ((2,) if bend else (0, 2, 5, 6, 7)):
                affected |= (n < .01) | (lo < .204)
        if not 0 < np.count_nonzero(affected) <= 8:
            continue
        free = np.zeros(len(s.q), bool)
        free[expanded.t[affected]] = True
        for _ in range(1 if bend else 4):
            free[s.t[free[s.t].any(1)]] = True
        job = Guard(sleeve, j, w, np.flatnonzero(free), 2)
        job.low, job.high = .526, 1.966
        job.smoothing, job.turn = .001, .146
        if bend:
            job.strength, job.fold, job.signed, job.under = .019, 10., 30., 14.
            job.force, job.reg, job.delta, job.axis, job.stretch = .032, .00011, .087, .296, .003
        else:
            job.strength, job.fold, job.signed, job.under = .088, 11., 60., 15.
            job.force, job.reg, job.delta, job.axis, job.stretch = .025, .00008, .182, .31, .016
        j2, w2 = job.solve()
        if not np.isfinite(w2).all() or np.any(w2 < 0.) or np.max(abs(w2.sum(1)-1.)) > 1.e-6:
            continue
        _, new = expanded.assess(j2, w2)
        growth = sleeve.growth(j2, w2)
        if (np.any(new[:, :2] > current[:, :2]) or
                new[:, :2].sum() >= current[:, :2].sum() or
                growth.max() > prior.max()+.0002 or
                np.sum(growth > .04) > np.sum(prior > .04) or
                np.sum(new[:, 2:4]) > np.sum(current[:, 2:4])+6):
            continue
        passes.append('bend' if bend else 'combined')
        j, w, current, prior = j2, w2, new, growth
    if not passes:
        return None
    return j, w, dict(passes=passes, triangles=len(expanded.t),
                      failures_before=first[:, :2].sum(0).tolist(),
                      failures_after=current[:, :2].sum(0).tolist())
