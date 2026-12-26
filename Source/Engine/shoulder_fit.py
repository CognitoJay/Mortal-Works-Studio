"""Pose-aware shoulder and elbow skinning on the existing four-joint palette.

Solve a shared, mirrored field over the two shoulders. Its coefficients are
probability vectors, so their B-spline interpolation is nonnegative with unit
sum. A smaller second solve sees actual individual triangles and their seams.
The source mesh, guide positions, joint hierarchy and clip angles stay fixed.
"""
import numpy as np
from scipy.optimize import minimize
from scipy.sparse import csr_matrix
from scipy.spatial.transform import Rotation

import motion
from anatomy04 import length, smooth, unit


def _ramp(x, a, b):
    return smooth((x-a)/(b-a))


def _dot(a, b):
    return np.einsum('ij,ij->i', a, b)


def _unit(a):
    return a / np.maximum(length(a)[:, None], 1.e-18)


def elbow_width(q, outer, depth, shoulder, elbow, wrist):
    """A thick sleeve needs more distance to turn around the elbow."""
    sample = (abs(depth) < .015) & (outer > .72)
    if np.count_nonzero(sample) < 13:
        return .052
    radii = length(q[sample]-elbow)
    radii = radii[radii < .087]
    if not len(radii):
        return .052
    reach = min(.65*length(elbow-shoulder), .76*length(wrist-elbow), .087)
    return max(.052, min(reach, 1.41*np.quantile(radii, .90)))


def elbow_mix(depth, width, outer):
    # A mostly linear turn with a quadratic ease at both ends. An ordinary
    # smoothstep turns too quickly in the centre on a wide sleeve.
    t = np.clip(.5+.5*depth/width, 0., 1.)
    u = np.minimum(t, 1.-t)
    u = np.where(u < .19, u*u/.38, u-.095)/.81
    return np.where(t < .5, u, 1.-u)*_ramp(outer, .14, .93)


def _poses(names, points, parent):
    """Sample the public rig's rotations without invoking the motion exporter."""
    # Rows are bilateral reach, partial reach, elbows, both head turns,
    # asymmetric reaches with head turns and bent elbows, then Body check.
    local = np.broadcast_to(np.eye(3), (8, len(names), 3, 3)).copy()

    def rotate(role, axis, angles):
        axis = unit(np.asarray(axis, dtype=float))
        local[:, names.index(role)] = Rotation.from_rotvec(
            np.deg2rad(angles)[:, None]*axis).as_matrix()

    for side, sign in [('L', 1), ('R', -1)]:
        suffix = '.'+side
        sh, el, wrist = (points[names.index(role+suffix)] for role in
                         ['upperarm', 'forearm', 'hand'])
        angle = np.rad2deg(np.arctan2(abs(el[0]-sh[0]), sh[2]-el[2]))
        total = np.clip(164.-angle, 49., 150.)
        collar = min(42., total*.38)
        mixed = [1., .70] if sign == 1 else [.70, 1.]
        rise = np.array([1., .54, 0., 0., 0., *mixed, 0.])
        rotate('clavicle'+suffix, [0, -sign, 0], collar*rise)
        rotate('upperarm'+suffix, [0, -sign, 0], (total-collar)*rise)
        hinge = np.cross(wrist-el, [0, -1, 0])
        rotate('forearm'+suffix, hinge, [0, 0, 92, 0, 0, 55.2, 55.2, 0])
        for role, angle in [('upperarm', sign*23), ('forearm', -16)]:
            local[-1, names.index(role+suffix)] = Rotation.from_rotvec(
                [np.deg2rad(angle), 0., 0.]).as_matrix()
    rotate('head', [0, 0, 1], [0, 0, 0, 31, -31, 31, -31, 24])
    rotate('neck', [0, 0, 1], [0, 0, 0, 16, -16, 16, -16, 0])
    rotate('chest', [0, 0, 1], [0, 0, 0, 0, 0, 0, 0, -9])
    local[-1, names.index('neck')] = Rotation.from_rotvec([np.deg2rad(6), 0., 0.]).as_matrix()
    motion.drive_supports(local, names)
    return [motion.fk(points, parent, pose) for pose in local]


def stencil(q, fade):
    """Tensor-product quadratic B-spline stencil with 27 entries per row."""
    coord = q/np.array([.023, .054, .028])
    coord -= coord.min(0)
    near = np.floor(coord+.5).astype('i4')
    delta = coord-near
    size = near.max(0)+3
    cols = np.zeros((len(q), 1), 'i4')
    values = np.ones((len(q), 1))
    for dim, width in enumerate(size):
        d = delta[:, dim]
        w = np.stack([.5*(.5-d)**2, .75-d*d, .5*(.5+d)**2], 1)
        cols = (cols[:, :, None]*width + near[:, None, dim, None]
                + np.arange(3, dtype='i4')).reshape(len(q), -1)
        values = (values[:, :, None]*w[:, None]).reshape(len(q), -1)
    values *= fade[:, None]
    return csr_matrix((values.ravel(), cols.ravel(), np.arange(len(q)+1, dtype='i4')*27),
                      shape=(len(q), int(np.prod(size))))


class ArmSurface:
    def __init__(self, g, names, j, w, widths):
        self.q = g.q
        self.t = g.t
        self.names = names
        self.j, self.w = j, w
        self.points = (np.asarray(list(g.rows.values()))-g.origin)/g.height
        parents = [names.index(g.guides[k]['parent']) if g.guides[k]['parent'] else -1
                   for k in names]
        self.parent = np.asarray(parents)
        self.poses = _poses(names, self.points, parents)
        self.widths = np.asarray(widths)
        self.arms = np.array([g.arms[s] for s in 'LR'])
        self.profile = getattr(g, 'collar_profile', 0.)
        self.lateral = np.array([s in getattr(g, 'lateral', ()) for s in 'LR'])
        self.side = (self.q[:, 0] < 0).astype('i4')
        self.head = self.points[names.index('head')]
        self.neck = self.points[names.index('neck')]
        self.arm_roles = ['clavicle', 'shoulderSupport', 'upperarm', 'elbowSupport', 'forearm']
        palette = [['spine', 'chest', 'neck', 'head']+[r+'.'+s for r in self.arm_roles]+['pelvis']
                   for s in 'LR']
        self.palette = np.array([[names.index(role) for role in row] for row in palette], 'u2')
        # Never retarget a wrist, digit, leg, face attachment or opposite arm.
        allowed = np.zeros((2, len(names)), dtype=bool)
        for i, row in enumerate(self.palette):
            allowed[i, row] = True
        self.free = np.all(allowed[self.side[:, None], j] | (w == 0.), axis=1)

    def deltas(self, v, j, pose):
        rot, moved = pose
        return (np.einsum('nkij,nkj->nki', (rot-np.eye(3))[j], v[:, None]-self.points[j])
                + (moved-self.points)[j])

    def skin(self, v, j, w, pose):
        return v + np.einsum('nk,nkj->nj', w, self.deltas(v, j, pose))


class Collar:
    """Four latent channels for torso, collar, half rotation and arm."""
    def __init__(self, surface):
        self.s = surface
        q = surface.q
        x, y, z = q.T
        shoulder, elbow, _ = surface.arms[surface.side].transpose(1, 0, 2)
        rel = q-shoulder
        along = _dot(rel, _unit(elbow-shoulder))
        rel[:, 0] = abs(x)-abs(shoulder[:, 0])
        fade = (_ramp(abs(x), .019, .047)*_ramp(rel[:, 2], .115, .065)
                *_ramp(z, .599, .686)*_ramp(along, .155, .094)
                *_ramp(abs(rel[:, 1]), .116, .076))
        throat = (abs(x) < .097) & (z > .749) & (z < .904)
        focus = ((fade > 0) | throat) & surface.free
        tri = surface.t[np.any(focus[surface.t], axis=1)]
        ids, inverse = np.unique(tri, return_inverse=True)
        self.ids = ids
        self.active = focus[ids]
        self.local = q[ids]
        self.side = surface.side[ids]
        self.rel = rel[ids]
        self.fade = fade[ids]*surface.free[ids]
        self.tri = inverse.reshape(-1, 3)
        self.j = surface.palette[self.side]
        self.oldj, self.oldw = surface.j[ids], surface.w[ids]
        # Shared controls drive mirrors, but spine, head, wrist and elbow
        # proportions come from the measurements on each individual side.
        self.old = np.zeros_like(self.j, dtype=float)
        for col in range(4):
            self.old += (self.j == self.oldj[:, col, None])*self.oldw[:, col, None]
        self.base = np.column_stack((self.old[:, :4].sum(1)+self.old[:, 9],
                                     self.old[:, 4:6], self.old[:, 6:9].sum(1)))
        if np.any(surface.lateral):
            # Short foreshortened sleeves can overlap the fitting envelope.
            # Let the elbow field own a confirmed forearm in a T stance.
            sh, el, wr = surface.arms[self.side].transpose(1, 0, 2)
            depth = _dot(self.local-el, _unit(_unit(wr-el)+_unit(el-sh)))
            self.fade *= 1.-_ramp(depth, -.043, .0)*_ramp(self.base[:, 3], .72, .999)*surface.lateral[self.side]
            self.active &= (self.fade > 0) | (abs(self.local[:, 0]) < .097)
        self.base[~self.active, 0] += 1.-self.base[~self.active].sum(1)

    def project(self):
        """Reserve the available slots before fitting to avoid snapping at the neck."""
        x, y, z = self.local.T
        x = abs(x)
        head, neck = self.s.head, self.s.neck
        core = self.old[:, :4].copy()
        rowsum = core.sum(1)
        core[rowsum < 1.e-6, 1] = 1.
        core /= core.sum(1, keepdims=True)
        # Start the turn later on the rear neck so it can stretch under a
        # simultaneous collar lift and head turn. Keep the jaw on the head.
        posterior = _ramp(y, -.020, .021)
        throat = _ramp(z, .785, .876)*_ramp(x, .122, .050)*(.47+.53*posterior)
        axial = _ramp(z, .916, .847)
        nbase = neck[2]-.05965
        hbase = min(.818, head[2]-.046)
        n = _ramp(z, nbase, neck[2]+.00335)*(1.-_ramp(x, .045, .0947)*axial)
        d = _ramp(z, head[2]-.046+.015*posterior, head[2]+.009+.019881*posterior)
        d = np.maximum(d, _ramp(z, .818, .861)*_ramp(head[1]-y, .012, .045))
        d *= 1.-_ramp(x, .026, .0732)*axial
        target = np.column_stack((np.zeros(len(z)), (1.-d)*(1.-n), n*(1.-d), d))
        gate = _ramp(x, .173, .135)*_ramp(z, .903, .870)*_ramp(z, .751, .778)
        core += (target-core)*gate[:, None]
        pelvis = self.old[:, 9]/np.maximum(self.old[:, 9]+rowsum, 1.e-12)
        upper = np.maximum(_ramp(x, .0947, .1167)*_ramp(z, .855, .826), _ramp(z, nbase, nbase-.024))
        half = np.maximum(_ramp(x, .0732, .0912)*_ramp(z, .855, .826), _ramp(z, hbase, hbase-.028))
        upper *= np.maximum(_ramp(x, .051, .076), _ramp(z, .754, .778))*_ramp(z, .654, .677)
        half *= np.maximum(_ramp(z, .645, .665), _ramp(x, .098, .118))
        upper = np.maximum(upper, _ramp(x, .098, .118)*_ramp(z, .775, .720))
        switch = np.zeros((len(x), 4, 10))
        switch[:, 0, :4] = core*(1.-pelvis[:, None])
        switch[:, 0, 9] = pelvis
        switch[:, 1, 4] = 1.
        switch[:, 2, 4] = 1.-half
        switch[:, 2, 5] = half
        switch[:, 3] = (1.-upper[:, None])*switch[:, 2]
        switch[:, 3, 6] = upper

        # Reserve the second trunk slot below the chest. Transfer the inner
        # load to the ribcage and the outer load to the half-rotation support.
        contact = _ramp(z, .737, .768)
        side_load = _ramp(x, .021, .098)
        target = (1.-side_load[:, None])*switch[:, 0]
        target[:, 5] = side_load
        for k in [1, 2, 3]:
            transfer = switch[:, k, 4]*(1.-contact)
            switch[:, k, 4] -= transfer
            switch[:, k] += target*transfer[:, None]

        # The elbow inherits its own bend distribution rather than a second
        # shoulder rotation. Keep the original field at its distal boundary.
        sh, el, wr = self.s.arms[self.side].transpose(1, 0, 2)
        axis = _unit(_unit(wr-el)+_unit(el-sh))
        depth = _dot(self.local-el, axis)
        near_elbow = _ramp(depth, -.084, -.052)
        bend = elbow_mix(depth, self.s.widths[self.side], self.base[:, 3])
        elbow = np.column_stack(((1.-bend)**2, 2*bend*(1.-bend), bend*bend))
        body = _ramp(self.base[:, 3], .02, .91)
        target = (1.-body[:, None])*switch[:, 0]
        target[:, 6:9] = body[:, None]*elbow
        for k in [1, 2]:
            switch[:, k] += (target-switch[:, k])*near_elbow[:, None]
        switch[:, 3, 6:9] = switch[:, 3, 6, None]*elbow
        extra = switch[:, 3, 4:6].sum(1)*near_elbow
        switch[:, 3, 4:6] *= 1.-near_elbow[:, None]
        switch[:, 3] += target*extra[:, None]
        switch += (switch[:, :1]-switch)*(.5719*throat)[:, None, None]
        self.switch = switch
        residual = self.old-np.einsum('ni,nij->nj', self.base, switch)
        self.residual = residual*((1.-self.fade)*_ramp(depth, -.106, -.054))[:, None]
        if self.contour is not None:
            shaft = np.zeros_like(switch[:, 0])
            shaft[:, 6:9] = elbow
            switch += (shaft[:, None]-switch)*self.contour.carry[:, None, None]

    def _sample(self):
        from shoulder_strain import differential
        if len(self.tri) < 12 or len(self.local) > 500000:
            return False
        a, b, c = self.local[self.tri].transpose(1, 0, 2)
        u, v = b-a, c-a
        area = length(np.cross(u, v))
        quality = 2.*np.sqrt(3.)*area/np.maximum(_dot(u, u)+_dot(v, v)+_dot(v-u, v-u), 1.e-18)
        # Avoid letting individual needle triangles decide the field for an
        # entire shoulder. The local pass checks them at full resolution.
        good = np.flatnonzero((quality > .25) & (area > 1.e-9))
        if len(good) < 12:
            return False
        rng = np.random.default_rng(45)
        chosen = rng.choice(good, min(len(good), 5500), replace=False)
        vertices, remap = np.unique(self.tri[chosen], return_inverse=True)
        self.sub = vertices
        self.v = self.local[vertices]
        tri = remap.reshape(-1, 3)
        self.M = differential(self.v, tri)
        self.R = self.M.T.tocsr()
        mid = self.rel[vertices][tri].mean(1)
        cap = _ramp(length(mid), .110, .052)
        self.alpha = np.sqrt(area[chosen]/np.median(area[chosen]))*(1.+2.904*cap)
        self.alpha /= self.alpha.sum()
        self.normal = 6.2*(1.+.19*_ramp(mid[:, 2], -.014, .035))
        self.T = stencil(self.rel, self.fade)
        self.B = self.T[vertices].tocsr()
        self.A = self.B.T.tocsr()
        self.ref = self.base[vertices]
        self.edge = self.ref*(1.-self.fade[vertices, None])
        mass = self.T.T@self.base
        total = mass.sum(1, keepdims=True)
        self.prior = (mass+.002*total+.0001)/(total*1.008+.0004)
        self.anchor = .06/len(self.prior)
        self.pull = .00019/max(np.count_nonzero(np.diff(self.A.indptr)), 1)
        self.reg = .272/len(vertices)
        from shoulder_contour import Contour
        self.contour = Contour(self) if self.s.profile > 0. else None
        return True

    def _target(self, index, factor):
        r = self.sub
        pose = self.s.poses[index]
        delta = self.s.deltas(self.v, self.j[r], pose)
        grad = np.einsum('nkj,nji->nki', self.switch[r], delta)
        offset = np.einsum('nj,nji->ni', self.residual[r], delta)
        reference = self.s.skin(self.v, self.oldj[r], self.oldw[r], pose)
        f = self.M@reference
        normals = _unit(np.cross(f[::2], f[1::2]))
        geometry = self.contour.pose(pose) if self.contour is not None else None
        return factor, grad, offset, reference, normals, geometry

    def _probabilities(self, x):
        weights = self.prior*np.exp(np.clip(x.reshape(-1, 4), -14., 14.))
        return weights/weights.sum(1, keepdims=True)

    def _objective(self, x):
        # Symmetric Dirichlet strain on each posed tangent map, with a
        # softened inverse at near-zero area and an orientation penalty.
        knots = self._probabilities(x)
        w = self.edge+self.B@knots
        diff = w-self.ref
        cost = (self.reg*np.sum(diff*diff)+self.pull*np.sum(x*x)
                + self.anchor*np.sum((knots-self.prior)**2))
        gw = 2.*self.reg*diff
        for factor, jac, offset, reference, axes, geometry in self.targets:
            p = self.v+offset+np.einsum('ij,ijk->ik', w, jac)
            change = p-reference
            dist = length(change)
            excess = np.maximum(dist-.025, 0.)
            f = self.M@p
            u, v = f[::2], f[1::2]
            n = np.cross(u, v)
            trace = _dot(u, u)+_dot(v, v)
            a2 = _dot(n, n)
            area = np.sqrt(a2+1.e-12)
            penalty = np.where(area < .67, 7., 1.)*38.48
            boundary = np.minimum(area-.67, 0.)+np.maximum(area-1.561, 0.)
            inv = 1./(a2+.035)
            tilt = np.minimum(0., _dot(n, axes)-.28)
            cosine = _dot(n, axes)/area
            energy = (.5*trace*(1.+inv)-2.+penalty*boundary**2
                      + 4.*tilt**2+self.normal*(1.-cosine))
            cost += factor*(self.alpha@energy
                            + (48.*np.sum(change*change)+37.*np.sum(excess**2))/len(p))

            # Pull derivatives of area, normal and trace back to knot logits.
            ds = self.alpha*(1.+inv)
            da = self.alpha*(2.*penalty*boundary/area-trace*inv**2)
            gn = da[:, None]*n+(8.*self.alpha*tilt)[:, None]*axes
            gn -= (self.normal*self.alpha/area)[:, None]*(axes-(cosine/area)[:, None]*n)
            if geometry is not None:
                extra, gextra, nextra = self.contour.energy(p, n, area, geometry)
                cost += factor*extra
                gn += nextra
            adj = np.empty_like(f)
            adj[::2] = ds[:, None]*u+np.cross(v, gn)
            adj[1::2] = ds[:, None]*v+np.cross(gn, u)
            step = (96.+74.*excess/np.maximum(dist, 1.e-12))/len(p)
            gp = self.R@adj+step[:, None]*change
            if geometry is not None:
                gp += gextra
            gw += factor*np.einsum('ij,ikj->ik', gp, jac)
        gk = self.A@gw+2.*self.anchor*(knots-self.prior)
        grad = knots*(gk-np.sum(gk*knots, axis=1, keepdims=True))
        return cost, grad.ravel()+2.*self.pull*x

    def _pack(self, mapped):
        # Keep the arm/torso fraction when the stencil straddles two
        # transitions. Transfer excess to a nearby link on the same chain.
        rank = np.argsort(-mapped, axis=1, kind='stable')[:, :4]
        packed = np.take_along_axis(mapped, rank, axis=1)
        mass = packed.sum(1)
        rows = np.flatnonzero(mass < .9999999)
        moved = float(np.max(np.maximum(1.-mass[self.active], 0.)))
        if len(rows):
            chain = np.array([1, 2, 3, 4, 11, 12, 13, 14, 15, 0])
            best = rank[rows]
            rem = mapped[rows].copy()
            np.put_along_axis(rem, best, 0., axis=1)
            for col in range(len(chain)):
                nearest = np.argmin(abs(chain[best]-chain[col]), axis=1)
                packed[rows, nearest] += rem[:, col]
            mass[rows] = packed[rows].sum(1)
        if mass[self.active].min() < .01:
            return None
        j, w = self.s.j.copy(), self.s.w.copy()
        ids = self.ids[self.active]
        w[ids] = packed[self.active]/mass[self.active, None]
        j[ids] = np.take_along_axis(self.j, rank, axis=1)[self.active]
        j[w == 0.] = 0
        return j, w, moved

    def solve(self):
        if not self.active.any() or not self._sample():
            return None
        self.project()
        self.targets = [self._target(i, f) for i, f in [(0, 1.), (1, .32), (5, .36), (6, .36)]]
        result = minimize(self._objective, np.zeros(self.B.shape[1]*4),
                          method='L-BFGS-B', jac=True,
                          options={'maxiter': 58, 'ftol': 5.e-8, 'gtol': 1.e-6, 'maxcor': 8})
        if not np.isfinite(result.fun) or not np.isfinite(result.x).all():
            return None
        knots = self._probabilities(result.x)
        field = self.T@knots+self.base*(1.-self.fade[:, None])
        mapped = self.residual+np.einsum('ni,nij->nj', field, self.switch)
        return self._pack(np.maximum(mapped, 0.))


def refine(g, names, j, w, widths):
    from shoulder_strain import finalize
    surface = ArmSurface(g, names, j, w, widths)
    coarse = Collar(surface).solve()
    if coarse is None:
        return j, w, {'method': 'prior', 'reason': 'insufficient usable shoulder surface'}
    return finalize(surface, *coarse)
