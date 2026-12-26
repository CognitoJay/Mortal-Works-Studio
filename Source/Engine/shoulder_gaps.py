"""Keep narrow T-junctions closed when a dense shoulder changes direction.

Topology is diagnostic only. Two copies of a texture seam can meet a third
point along an edge without sharing indices. If their deformations diverge,
the resulting triangular opening is visible even when every authored face
stays healthy. Constrain the offset of the middle point from the long edge
in pose space, including the small original offset in the neutral surface.
"""
from copy import copy

import numpy as np
from scipy.sparse import csr_matrix, vstack
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from anatomy04 import length
from shoulder_coupled import Coupled
from shoulder_press import _press
from shoulder_strain import Correction, _dot


def _boundary(surface):
    """Find three-edge holes in a temporary index map of the shoulder skin."""
    q = surface.q
    x, _, z = q.T
    domain = (abs(x) > .026) & (abs(x) < .269) & (z > .579) & (z < .928)
    ids = np.flatnonzero(domain & surface.free)
    if not len(ids):
        return None
    # Reject crowded layers before generating any unbounded list of pairs.
    tree = cKDTree(q[ids])
    radius = .000043
    if tree.count_neighbors(tree, radius) > len(ids)*8:
        return None
    twins = ids[tree.query_pairs(radius, output_type='ndarray')]
    n = len(q)
    graph = csr_matrix((np.ones(len(twins)), twins.T), shape=(n, n))
    _, part = connected_components(graph, directed=False)
    first = np.full(n, n)
    np.minimum.at(first, part, np.arange(n))
    group = first[part]
    t = group[surface.t]
    t = t[domain[t].any(1)]
    edges = np.stack((t, np.roll(t, -1, axis=1)), axis=-1).reshape(-1, 2)
    key = edges.min(1)*n+edges.max(1)
    _, ix, count = np.unique(key, return_index=True, return_counts=True)
    edge = edges[ix[count == 1]]
    edge = edge[edge[:, 0] != edge[:, 1]]
    if not 0 < len(edge) < 80000:
        return None
    adjacent = {}
    for a, b in edge:
        adjacent.setdefault(a, set()).add(b)
    # Reject heavily branched non-manifold boundaries.
    if max(map(len, adjacent.values())) > 12:
        return None
    cycles = []
    for a, b in edge:
        if b <= a:
            continue
        for c in sorted(adjacent.get(b, ())):
            if c > a and a in adjacent.get(c, ()):
                cycles.append((a, b, c))
    tri = np.asarray(cycles, int).reshape(-1, 3)
    if not len(tri):
        return None
    tri = tri[(domain & surface.free)[tri].all(1)]
    # Sort as A, B, C where B projects inside the longer edge AC.
    longest = length(q[tri]-q[np.roll(tri, -1, axis=1)]).argmax(1)
    tri = np.take_along_axis(tri, (longest[:, None]+[0, 2, 1]) % 3, axis=1)
    a, b, c = q[tri].transpose(1, 0, 2)
    width = length(c-a)
    height = length(np.cross(b-a, c-a))/np.maximum(width, 1.e-12)
    t = _dot(b-a, c-a)/np.maximum(width, 1.e-12)**2
    keep = ((width < .005) & (height < width*.21) & (height < .00027)
            & (t > .05) & (t < .95))
    return group, tri[keep]


class EdgeFit(Coupled):
    """Bound the local change with the real adjacent triangles in each pose."""

    def __init__(self, s, j, w, group, gaps):
        selected = np.zeros(len(s.q), bool)
        selected[group[gaps]] = True
        for _ in range(2):
            near = s.t[selected[group[s.t]].any(1)]
            selected[group[near]] = True
        Correction.__init__(self, s, j, w, np.flatnonzero(selected[group]), False)
        self.group = group[self.region.ids]
        self.free &= selected[self.group]
        self.ix = np.searchsorted(self.region.ids, gaps)
        self.reg, self.smoothing = .0002, .0019
        self.axis, self.turn = .258, .18
        self.under, self.signed = 26., 28.
        self.strength, self.stretch, self.fold = 2.5, .03, 2.1

    def prepare(self):
        bounds = super().prepare()
        if not len(bounds):
            return bounds
        f = self.ix
        a, b, c = self.region.v[f].transpose(1, 0, 2)
        t = _dot(b-a, c-a)/_dot(c-a, c-a)
        coeff = np.column_stack((t-1., np.ones(len(t)), -t))
        residual = np.einsum('ni,nij->nj', coeff, self.region.v[f])
        index = np.full(self.scale.shape, -1, int)
        index[self.rows] = self.inv
        cols = np.repeat(index[f][:, :, None, :], 3, axis=2)
        rows = np.broadcast_to(np.arange(len(f)*3).reshape(-1, 1, 3, 1), cols.shape)
        blocks, target = [], []
        keep = cols >= 0
        self.limits = []
        for k, (p, jac, _, f0) in enumerate(self.terms):
            # B's existing blended rotation transports the original offset.
            rot = self.s.poses[k][0]
            offset = np.einsum('ni,nijk->njk', self.mass[f[:, 1]], rot[self.bones[f[:, 1]]])
            rotated = np.einsum('nij,nj->ni', offset, residual)
            error = np.einsum('ni,nij->nj', coeff, p[f])-rotated
            raw = jac[f].transpose(0, 1, 3, 2)*self.scale[f][:, :, None, :]
            derivative = raw*coeff[:, :, None, None]
            scale = 4500.*(1. if k < 8 else .625)
            blocks.append(csr_matrix((scale*derivative[keep], (rows[keep], cols[keep])),
                                     shape=(3*len(f), len(bounds))))
            target.append(scale*error.ravel())
            # Avoid pulling the entire compressed armpit apart to fix a seam.
            area = length(np.cross(f0[::2], f0[1::2]))
            self.limits.append((np.clip(area+.023, .31, .543), np.maximum(area-.03, 1.942)))
        self.G = vstack(blocks, format='csr')
        self.Gt = self.G.T.tocsr()
        self.initial = np.concatenate(target)
        return bounds

    def objective(self, x):
        cost, slope = super().objective(x)
        diff = self.G@x+self.initial
        return cost+(diff@diff), slope+2.*(self.Gt@diff)


def _area(surface, j, w, cycles, pose=None):
    ids, ix = np.unique(cycles, return_inverse=True)
    q = surface.q[ids]
    if pose is not None:
        q = surface.skin(q, j[ids], w[ids], pose)
    a, b, c = q[ix.reshape(-1, 3)].transpose(1, 0, 2)
    return .5*length(np.cross(b-a, c-a))


def align(surface, j, w):
    """Adjust a small affected patch or return the original weights unchanged."""
    result = _boundary(surface)
    if result is None:
        return j, w, {}
    group, cycles = result
    if not 0 < len(cycles) <= 3500:
        return j, w, {}
    rest = _area(surface, j, w, cycles)
    before = _area(surface, j, w, cycles, surface.poses[0])
    active = (before > 2.*rest) & (before > 3.e-8)
    if not 0 < active.sum() <= 180:
        return j, w, {}
    s = copy(surface)
    s.profile = 0.
    s.poses = surface.poses+[
        _press(s, .14, .22, 11., 9., 62.), _press(s, .65, .29, 9., 16., 48.),
        _press(s, -.31, -.04, 17., 8., 71.), _press(s, .47, 1.13, 13., 25., 34.),
        _press(s, -.37, -.108, 17., 6., 71.), _press(s, .50, 1.209, 15., 26., 29.)]
    patch = EdgeFit(s, j, w, group, cycles[active])
    ids = patch.region.ids
    if (not len(ids) or len(ids) > 11000 or np.any(patch.ix >= len(ids))
            or not np.array_equal(ids[patch.ix], cycles[active])):
        return j, w, {}
    j2, w2 = patch.solve()
    if w2 is w or not np.isfinite(w2).all():
        return j, w, {}
    # Reject an increase in compression or stretch on the standard actions
    # and any additional reversal or thin face on either movement set.
    _, start = patch.region.assess(j, w)
    _, end = patch.region.assess(j2, w2)
    after = _area(surface, j2, w2, cycles, surface.poses[0])
    if (np.any(end[:, :2] > start[:, :2]) or np.any(end[:8, 2:4] > start[:8, 2:4])
            or np.any(end[:, 2:4].sum(0) > start[:, 2:4].sum(0))
            or after.max() > before.max() or after.sum() >= before.sum()):
        return j, w, {}
    return j2, w2, dict(cycles=len(cycles), fitted=int(active.sum()),
                        max_area_before_H2=float(before.max()), max_area_after_H2=float(after.max()))
