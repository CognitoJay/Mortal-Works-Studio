"""Preserve a continuous skin field on densely tessellated render seams."""
import numpy as np
from scipy.optimize import minimize
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

import motion
from anatomy04 import length
from shoulder_strain import Correction


def tie(zone, j, w):
    """Share weight variables, never stored vertices or texture coordinates."""
    s = zone.s
    if s.profile <= 0.:
        return j, w, None
    v = zone.v
    dist, ix = cKDTree(v).query(v, k=7, distance_upper_bound=8.e-5)
    a, k = np.nonzero((dist < 8.e-5) & (ix > np.arange(len(v))[:, None]))
    if not len(a):
        return j, w, None
    e = zone.ids[np.column_stack((a, ix[a, k]))]
    e = e[s.free[e].all(1)]
    a, b = e.T
    n = len(s.q)
    graph = csr_matrix((np.ones(len(e)), (a, b)), shape=(n, n))
    _, part = connected_components(graph, directed=False)
    sizes = np.bincount(part)
    rows = np.flatnonzero((sizes[part] > 1) & (sizes[part] <= 7))
    if not len(rows):
        return j, w, None
    groups, inv = np.unique(part[rows], return_inverse=True)
    dense = np.zeros((len(groups), len(s.names)))
    np.add.at(dense, (inv[:, None], j[rows]), w[rows])
    dense /= sizes[groups, None]
    # Reject large clusters and near contact across different bones.
    # Such surfaces can be physically distinct despite close vertices.
    match = np.sum(np.minimum(w[rows], np.take_along_axis(dense[inv], j[rows], 1)), 1)
    exclude = np.zeros(len(groups), bool)
    exclude[inv[match < .85]] = True
    keep = ~exclude[inv]
    if not keep.any():
        return j, w, None
    rows, inv = rows[keep], inv[keep]
    roles = np.argsort(-dense, axis=1)[:, :4]
    mass = np.take_along_axis(dense, roles, 1)
    mass /= mass.sum(1, keepdims=True)
    out_j, out_w = j.copy(), w.copy()
    out_j[rows], out_w[rows] = roles[inv], mass[inv]
    out_j[out_w == 0.] = 0
    # Every point outside the selected groups has its own variables.
    group = np.arange(n)
    first = np.full(len(groups), n)
    np.minimum.at(first, inv, rows)
    group[rows] = first[inv]
    return out_j, out_w, group


class Coupled(Correction):
    """Optimise once per shared degree of freedom with summed gradients."""
    def __init__(self, s, j, w, active, rescue, group):
        selection = np.zeros(len(s.q), bool)
        selection[group[active]] = True
        near = s.t[selection[group[s.t]].any(1)]
        selection[group[near]] = True
        super().__init__(s, j, w, np.flatnonzero(selection[group]), rescue)
        self.group = group[self.region.ids]
        self.free &= selection[self.group]

    def prepare(self):
        bounds = super().prepare()
        row, col = self.rows
        keys, inv = np.unique(3*self.group[row]+col, return_inverse=True)
        self.inv = inv
        scale = self.scale[self.rows]
        # Pick the smallest step allowed by any incident triangle.
        minimum = np.full(len(keys), np.inf)
        np.minimum.at(minimum, inv, scale)
        low, high = (bounds*scale[:, None]).T
        a, b = np.full(len(keys), -np.inf), np.full(len(keys), np.inf)
        np.maximum.at(a, inv, low)
        np.minimum.at(b, inv, high)
        self.scale[self.rows] = minimum[inv]
        return np.column_stack((a, b))/minimum[:, None]

    def expand(self, x):
        return x[self.inv]

    def objective(self, x):
        cost, grad = super().objective(self.expand(x))
        return cost, np.bincount(self.inv, weights=grad, minlength=len(x))

def _planes(a, b):
    """Select one separating direction for each crossing triangle pair."""
    u = a-np.roll(a, 1, axis=1)
    v = b-np.roll(b, 1, axis=1)
    # A triangle pair separates on a face normal or two crossed edges.
    side = np.cross(u[:, :, None], v[:, None, :]).reshape(-1, 9, 3)
    axes = np.concatenate((np.cross(u[:, :1], u[:, 1:2]),
                           np.cross(v[:, :1], v[:, 1:2]), side), axis=1)
    axes = np.concatenate((axes, -axes), axis=1)
    extent = length(axes)
    axes /= np.maximum(extent[:, :, None], 1.e-12)
    left, right = a@axes.transpose(0, 2, 1), b@axes.transpose(0, 2, 1)
    gap = right.min(1)-left.max(1)
    gap[extent < 1.e-12] = -np.inf
    return axes[np.arange(len(a)), gap.argmax(1)]


def _separate(s, joints, weights, jobs):
    """Resolve local half-space inequalities using only existing influences."""
    ids = np.unique(np.concatenate([tri.ravel() for _, tri in jobs]))
    v = s.q[ids]
    j, w = joints[ids], weights[ids].astype(float)
    order = np.argsort(-w, axis=1)
    j, w = np.take_along_axis(j, order, 1), np.take_along_axis(w, order, 1)
    w /= w.sum(1, keepdims=True)
    gram = np.zeros((len(ids), 3, 3))
    value, row, col, rhs = [], [], [], []
    start = 0
    for pose, tri in jobs:
        d = s.deltas(v, j, pose)
        jac = d[:, 1:]-d[:, :1]
        gram += jac@jac.transpose(0, 2, 1)
        if not len(tri):
            continue
        p = v+np.einsum('ni,nij->nj', w, d)
        a, b = np.searchsorted(ids, tri).transpose(1, 0, 2)
        n = _planes(p[a], p[b])
        ia, ib = np.repeat(a, 3, axis=1), np.tile(b, (1, 3))
        error = 3.2e-7+np.einsum('nki,ni->nk', p[ia]-p[ib], n)
        near = np.nonzero(error > -3.5e-5)
        a, b = ia[near], ib[near]
        ia, ib = 3*a[:, None]+np.arange(3), 3*b[:, None]+np.arange(3)
        value.append(np.column_stack((np.einsum('nij,nj->ni', jac[a], n[near[0]]),
                                     -np.einsum('nij,nj->ni', jac[b], n[near[0]]))))
        row.append(np.repeat(start+np.arange(len(a)), 6))
        col.append(np.column_stack((ia, ib)).ravel())
        rhs.append(error[near])
        start += len(a)
    operator = csr_matrix((np.concatenate(value).ravel(),
                           (np.concatenate(row), np.concatenate(col))), shape=(start, len(ids)*3))
    reverse, rhs = operator.T.tocsr(), np.concatenate(rhs)
    gram *= .001/len(jobs)
    gram += np.eye(3)[None, :, :]*1.e-7
    diagonal = operator.multiply(operator).sum(0).A1+np.diagonal(gram, axis1=1, axis2=2).ravel()
    live = np.flatnonzero(((w[:, 1:] > 0) & s.free[ids, None]).ravel() & (diagonal > 1.e-10))
    if not len(live):
        return joints, weights
    scale = 1.e-6/np.sqrt(diagonal[live])
    lower = np.minimum(.00019, w[:, 1:].ravel()[live])
    bounds = np.column_stack((-lower, np.full_like(lower, .00019)))/scale[:, None]

    def objective(x):
        step = np.zeros(len(ids)*3)
        step[live] = x*scale
        error = np.maximum(0., operator@step+rhs)
        pull = np.einsum('nji,ni->nj', gram, step.reshape(-1, 3)).ravel()
        return .5e12*(error@error+step@pull), 1.e12*(pull+reverse@error)[live]*scale

    result = minimize(objective, np.zeros(len(live)), jac=True, method='L-BFGS-B', bounds=bounds,
                      options={'gtol': 1.e-7, 'maxiter': 80, 'maxcor': 8})
    if not np.isfinite(result.fun) or not np.isfinite(result.x).all():
        return joints, weights
    step = np.zeros(len(ids)*3)
    step[live] = result.x*scale
    step = step.reshape(-1, 3)
    w[:, 1:] += step
    w[:, 0] -= step.sum(1)
    w = np.maximum(w, 0.)
    w /= w.sum(1, keepdims=True)
    j2, w2 = joints.copy(), weights.copy()
    change = np.any(abs(step) > 1.e-10, 1)
    j2[ids[change]], w2[ids[change]] = j[change], w[change]
    j2[w2 == 0.] = 0
    return j2, w2


def _limit(s, j0, w0, j, w):
    """Bound accumulated displacement from the coupled solution, in body heights."""
    ids = np.flatnonzero(np.any((w != w0) | (j != j0), axis=1))
    r, c = j0[ids], j[ids]
    mapped = np.zeros_like(w[ids], dtype=float)
    for k in range(4):
        mapped += (r == c[:, k, None])*w[ids, k, None]
    step = np.where(w0[ids] > 0, mapped, 0.)-w0[ids]
    peak = np.zeros(len(ids))
    for pose in s.poses:
        d = s.deltas(s.q[ids], r, pose)
        peak = np.maximum(peak, length(np.einsum('nj,njk->nk', step, d)))
    factor = np.minimum(1., 1.5e-5/np.maximum(peak, 1.e-12))
    out = w0.copy()
    out[ids] += step*factor[:, None]
    np.maximum(out, 0., out=out)
    out[ids] /= out[ids].sum(1, keepdims=True)
    return j0.copy(), out


def _probes(s):
    poses = s.poses.copy()
    for index, dose in [(0, .26), (0, .79), (5, .61), (6, .61), (3, .56), (4, .56), (7, .57)]:
        rot = s.poses[index][0]
        local = rot.copy()
        for j, parent in enumerate(s.parent):
            if parent >= 0:
                local[j] = rot[parent].T@rot[j]
        partial = Rotation.from_rotvec(Rotation.from_matrix(local).as_rotvec()*dose).as_matrix()
        poses.append(motion.fk(s.points, s.parent, partial))
    return poses


def separate(surface, source_j, source_w, pairs, t, rows):
    """Refit each contact plane after correction, retaining the best full result."""
    from copy import copy
    from shoulder_seams import _intersects, _protect
    s = copy(surface)
    s.poses = _probes(s)

    def hits(j, w, mask=None, prior=None):
        result = []
        for i, pose in enumerate(s.poses):
            p = s.skin(s.q[rows], j[rows], w[rows], pose)
            if mask is None:
                current = _intersects(pairs, t, p)
            else:
                current = prior[i].copy()
                current[mask] = _intersects(pairs[mask], t, p)
            result.append(current)
        return np.asarray(result)

    j, w = source_j, source_w
    best = hits(j, w)
    active = best.copy()
    first = int(best.sum())
    if not first or first > 12000:
        return j, w, dict(adjusted=False, probe_contacts=first)
    for iteration in range(6):
        jobs = [(pose, rows[t[pairs[flags]]]) for pose, flags in zip(s.poses, active)]
        candidate = _limit(s, source_j, source_w, *_separate(s, j, w, jobs))
        j2, w2 = _protect(s, j, w, candidate)
        changed = np.any((w2 != w) | (j2 != j), 1)[rows]
        affected = changed[t].any(1)[pairs].any(1)
        if not affected.any():
            break
        current = hits(j2, w2, affected, best)
        active |= current
        if current.sum() < best.sum():
            j, w, best = j2, w2, current
            if not best.any():
                break
        elif iteration > 1:
            break
    return j, w, dict(adjusted=int(best.sum()) < first, shortlist=len(pairs),
                      probes=len(s.poses), probe_contacts_before=first,
                      probe_contacts_after=int(best.sum()))
