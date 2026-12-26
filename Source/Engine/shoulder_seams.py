"""Preserve close, independently indexed seams during shoulder motion.

This is a weight correction. No triangles are cut and no render vertices are
joined or moved at rest. Only nonadjacent, disjoint-at-rest triangle pairs
with near-coincident source points can enter this pass.
"""
import numpy as np
from scipy.optimize import minimize
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

from score import crosses


def _nearby(v, t):
    # Bound memory even on a mesh with many coincident material layers.
    dist, ix = cKDTree(v).query(v, k=7, distance_upper_bound=8.e-5)
    a, k = np.nonzero((dist < 8.e-5) & (np.arange(len(v))[:, None] < ix))
    if not len(a):
        return None
    b = ix[a, k]
    counts = np.bincount(t.ravel(), minlength=len(v))
    first = np.cumsum(counts)-counts
    product = counts[a]*counts[b]
    chosen = (product > 0) & (product < 500)
    if product[chosen].sum() > 600000:
        return None
    order = np.argsort(t.ravel())
    steps = product[chosen]
    a = np.repeat(a[chosen], steps)
    b = np.repeat(b[chosen], steps)
    offset = np.arange(len(a))-np.repeat(np.cumsum(steps)-steps, steps)
    i = order[first[a]+offset//counts[b]]//3
    j = order[first[b]+offset%counts[b]]//3
    nonadjacent = ~(t[i, :, None] == t[j, None, :]).any((1, 2))
    keys = np.unique((np.minimum(i, j)*len(t)+np.maximum(i, j))[nonadjacent])
    return np.column_stack((keys//len(t), keys%len(t)))


def _intersects(pairs, tri, v):
    # Use a fixed one-metre test scale for the library's centimetre epsilon.
    pts = (100.*v)[tri]
    lo, hi = pts.min(1), pts.max(1)
    a, b = pairs.T
    valid = (lo[a] <= hi[b]).all(1) & (lo[b] <= hi[a]).all(1)
    ids = np.flatnonzero(valid)
    out = np.zeros(len(pairs), bool)
    out[ids] = crosses(pts[a[ids]], pts[b[ids]])
    return out


def _project(s, joints, weights, pairs):
    ids, ix = np.unique(pairs, return_inverse=True)
    ix = ix.reshape(-1, 6)
    v = s.q[ids]
    q = v[ix]
    # A shared affine motion cannot introduce an intersection between two
    # disjoint faces. Penalise only the two residual directions outside the
    # span of their homogeneous rest coordinates.
    design = np.concatenate((np.ones_like(q[:, :, :1]), q-q.mean(1, keepdims=True)), 2)
    u = np.linalg.svd(design, full_matrices=True)[0]
    coeff = np.swapaxes(u[:, :, 4:], 1, 2)
    m = csr_matrix((coeff.ravel(), np.repeat(ix, 2, axis=0).ravel(),
                    np.arange(len(ix)*2+1, dtype='i4')*6), shape=(len(ix)*2, len(ids)))
    r = m.T.tocsr()
    j, w = joints[ids], weights[ids].astype(float)
    order = np.argsort(-w, axis=1)
    j = np.take_along_axis(j, order, 1)
    w = np.take_along_axis(w, order, 1)
    w /= w.sum(1, keepdims=True)
    terms = []
    power = np.zeros((len(w), 3))
    for pose in s.poses:
        delta = s.deltas(v, j, pose)
        jac = delta[:, 1:]-delta[:, :1]
        power += np.sum(jac**2, axis=2)
        base = m@(v+np.einsum('nk,nkj->nj', w, delta))
        terms.append((base, jac))
    power *= np.asarray(m.multiply(m).sum(0)).ravel()[:, None]
    reg = .012**2
    scale = 1.e-5/np.sqrt(reg+power)
    live = np.nonzero((w[:, 1:] > 0.) & (power > 1.e-18) & s.free[ids, None])
    if not len(live[0]):
        return joints, weights
    limit = .0009
    bounds = np.column_stack((-np.minimum(w[:, 1:][live], limit),
                              np.full(len(live[0]), limit)))/scale[live][:, None]

    def objective(x):
        step = np.zeros_like(scale)
        step[live] = x*scale[live]
        grad = step*reg
        cost = np.sum(step*step)*reg
        for base, jac in terms:
            residual = base+m@np.einsum('ni,nij->nj', step, jac)
            cost += np.sum(residual*residual)
            grad += np.einsum('ni,nji->nj', r@residual, jac)
        return .5e10*cost, 1.e10*grad[live]*scale[live]

    result = minimize(objective, np.zeros(len(bounds)), jac=True, method='L-BFGS-B',
                      bounds=bounds, options={'gtol': 1.e-7, 'maxiter': 50, 'maxcor': 8})
    if not np.isfinite(result.fun) or not np.isfinite(result.x).all():
        return joints, weights
    step = np.zeros_like(scale)
    step[live] = result.x*scale[live]
    w[:, 1:] += step
    w[:, 0] -= step.sum(1)
    wt = np.maximum(w, 0.)
    wt /= wt.sum(1, keepdims=True)
    j2, w2 = joints.copy(), weights.copy()
    rows = np.any(abs(step) > 1.e-10, 1)
    j2[ids[rows]], w2[ids[rows]] = j[rows], wt[rows]
    j2[w2 == 0.] = 0
    return j2, w2


def _protect(surface, j, w, candidate):
    from shoulder_strain import Region
    j2, w2 = candidate
    changed = np.any(w2 != w, 1) | np.any(j2 != j, 1)
    if not changed.any():
        return j, w
    patch = Region(surface, surface.t[changed[surface.t].any(1)])
    before = list(patch.measures(j, w))
    for _ in range(5):
        conflict = np.zeros(len(patch.t), bool)
        for old, new in zip(before, patch.measures(j2, w2)):
            a0, n0, lo0, hi0 = old
            a, n, lo, hi = new
            conflict |= ((n < np.minimum(.13, n0-.015))
                         | (lo < np.minimum(.23, lo0-.012))
                         | (hi > np.maximum(3.23, hi0+.15))
                         | ((a < .495) & (a < a0-.016))
                         | ((a > 2.1) & (a > a0+.08)))
        if not conflict.any():
            return j2, w2
        ids = patch.t[conflict].ravel()
        j2[ids], w2[ids] = j[ids], w[ids]
    return j, w


def preserve(zone, j, w, coupled=False):
    pairs = _nearby(zone.v, zone.tri)
    if pairs is None or not len(pairs):
        return j, w, {}
    pairs = pairs[~_intersects(pairs, zone.tri, zone.v)]
    if not len(pairs):
        return j, w, {}
    # Re-evaluate only faces in the shortlist on subsequent passes.
    triangles, flat = np.unique(pairs, return_inverse=True)
    pairs = flat.reshape(-1, 2)
    rows, local = np.unique(zone.t[triangles], return_inverse=True)
    t = local.reshape(-1, 3)
    s = zone.s
    if coupled:
        from shoulder_coupled import separate
        return separate(s, j, w, pairs, t, rows)

    def failures(bones, mass):
        active = np.zeros(len(pairs), dtype=bool)
        for pose in s.poses:
            pos = s.skin(s.q[rows], bones[rows], mass[rows], pose)
            active |= _intersects(pairs, t, pos)
        return active

    active = failures(j, w)
    count = int(active.sum())
    if count == 0 or count > 3000:
        return j, w, {}
    best = (j, w)
    start = count
    for _ in range(2):
        candidate = _project(s, j, w, rows[t[pairs[active]]])
        candidate = _protect(s, j, w, candidate)
        fresh = failures(*candidate)
        if fresh.sum() < count:
            best, count = candidate, int(fresh.sum())
        if not (fresh & ~active).any():
            break
        active |= fresh
    return (*best, dict(adjusted=count < start, shortlist=len(pairs),
                        new_before=start, new_after=count))
