"""Round the rear axillary fold and fit bent-elbow reaches on a dense shoulder.

Preserve the surface slope seen during a lateral lift while allowing tangential
changes. A frontal reach then has room to expand the compressed upper chest.
The source positions, bone pivots, controls and render seams stay fixed.
"""
from copy import copy

import numpy as np
from scipy.spatial.transform import Rotation
from scipy.sparse import csr_matrix

import motion
from anatomy04 import unit
from shoulder_coupled import Coupled
from shoulder_strain import Correction, Region
from shoulder_fit import _ramp, _dot, _unit


def _press(s, x, height, sweep, lift, bend):
    """Bilateral arm reach about the actual shoulder and forearm axes."""
    p = s.points
    pose = np.broadcast_to(np.eye(3), (1, len(p), 3, 3)).copy()
    local = pose[0]
    for side, sign in [('.L', 1.), ('.R', -1.)]:
        collar, arm, fore, hand = [s.names.index(k+side) for k in
                                   ('clavicle', 'upperarm', 'forearm', 'hand')]
        target = unit(np.array([x*sign, -1., height]))
        axis = unit(p[fore]-p[arm])
        normal = np.cross(axis, target)
        angle = np.arctan2(np.linalg.norm(normal), axis@target)
        rotation = Rotation.from_rotvec(unit(normal)*angle).as_matrix()
        local[collar] = Rotation.from_euler('zy', [-sweep*sign, -lift*sign], degrees=True).as_matrix()
        local[arm] = local[collar].T@rotation
        hinge = unit(np.cross(rotation@(p[hand]-p[fore]), [0., 0., 1.]))
        local[fore] = Rotation.from_rotvec(rotation.T@hinge*np.deg2rad(bend)).as_matrix()
    motion.drive_supports(pose, s.names)
    return motion.fk(p, s.parent, pose[0])


def _partial(s, index, dose):
    rot = s.poses[index][0]
    local = rot.copy()
    for i, parent in enumerate(s.parent):
        if parent >= 0:
            local[i] = rot[parent].T@rot[i]
    partial = Rotation.from_rotvec(Rotation.from_matrix(local).as_rotvec()*dose).as_matrix()
    return motion.fk(s.points, s.parent, partial)


def _rear(s, joints, weights, group):
    """Spread the posterior fold over the armpit instead of one pointed tip."""
    shoulder, elbow, _ = s.arms[s.side].transpose(1, 0, 2)
    delta = s.q-shoulder
    along = _dot(delta, _unit(elbow-shoulder))
    x, y, z = delta.T
    x = np.where(s.side, -x, x)
    radius = (((x+.024)/.021)**2 + ((z+.058)/.036)**2 + ((y-.024)/.019)**2)
    blend = (np.exp(-.5*radius)*_ramp(y, -.010, .012)*_ramp(radius, 8., 4.)
             *_ramp(along, .123, .096)*s.free*s.profile)
    # No new influences. Fade out as upper-arm ownership approaches zero.
    arm = (joints == s.palette[s.side, 6, None]) & (weights > 0.)
    fraction = np.where(joints == s.palette[s.side, 5, None], .23,
                        np.where(joints == s.names.index('chest'), .069, 0.))
    blend *= _ramp(np.sum(weights*arm, 1), 0., .052)
    shift = blend[group, None]*fraction*weights
    result = weights-shift+arm*shift.sum(1)[:, None]
    result /= result.sum(1, keepdims=True)
    untouched = ~np.any(shift, axis=1)
    result[untouched] = weights[untouched]
    return result.astype(weights.dtype)


class Press(Coupled):
    """Share one step between all render copies. Keep the original pose set
    in the constraints when fitting the additional reaches."""
    def __init__(self, surface, j, w, active, group, restore=False, pad=0):
        s = copy(surface)
        s.profile = 0.
        selection = np.zeros(len(s.q), bool)
        selection[group[active]] = True
        for _ in range(pad):
            near = s.t[selection[group[s.t]].any(1)]
            selection[group[near]] = True
        Correction.__init__(self, s, j, w, np.flatnonzero(selection[group]), False)
        self.group = group[self.region.ids]
        self.free &= selection[self.group]
        self.restore = restore
        if restore:
            self.keep = .61
            self.smoothing, self.reg, self.delta = .0013, .00012, .056
            self.signed, self.under, self.axis, self.turn = 8., 5., .292, .265
            self.strength, self.fold, self.low, self.high, self.stretch = .105, 4., .535, 1.963, .031
        else:
            self.keep = 2.5
            self.smoothing, self.reg, self.delta = .0011, .00012, .129
            self.signed, self.under, self.axis, self.turn = 3., 4., .289, .25
            self.strength, self.fold, self.low, self.high, self.stretch = .91, 6., .58, 1.94, .046

    def restrict(self):
        """Sparse derivative of the displacement slope normal to the skin.

        Apply the same penalty to full and partial lift. A change parallel to
        the current skin can resolve compression without dimpling the chest.
        """
        mat = self.M.tocoo()
        side = self.s.side[self.region.ids]
        y = self.region.v[:, 1]-self.s.arms[side, 0, 1]
        front = .9+.1*_ramp(y[self.region.tri].mean(1), .012, -.012)
        ids = np.full(self.scale.shape, -1, int)
        ids[self.rows] = self.inv
        col = ids[mat.col]
        mask = col >= 0
        row = np.broadcast_to(mat.row[:, None], col.shape)
        factors = self.scale[mat.col]*mat.data[:, None]
        rows, cols = row[mask], col[mask]
        self.tilt = []
        # Use the same smooth lateral-lift reference at every pass so the
        # small local corrections do not accumulate shading ripples.
        for index, (_, jac, _, f0) in enumerate(self.terms[:2]):
            ids = self.region.ids
            pose = self.s.poses[index]
            reference = self.s.skin(self.region.v, self.s.front_j[ids], self.s.front_w[ids], pose)
            base = self.M@reference
            drift, f0 = f0-base, base
            normal = np.cross(f0[::2], f0[1::2])
            area = np.linalg.norm(normal, axis=1)
            emphasis = front/np.clip(area, .3, 2.)
            normal /= np.maximum(area[:, None], 1.e-12)
            angles = np.einsum('nij,nj->ni', jac[mat.col], normal[mat.row//2])
            delta = csr_matrix(((angles*factors*emphasis[mat.row//2, None])[mask], (rows, cols)),
                               shape=(self.M.shape[0], self.inv.max()+1))
            ref = np.einsum('ij,ij->i', drift, np.repeat(normal*emphasis[:, None], 2, axis=0))
            self.tilt.append((delta, delta.T.tocsr(), ref))

    def prepare(self):
        bounds = super().prepare()
        if not len(bounds):
            return bounds
        self.restrict()
        if self.restore:
            # The eight original motions should keep their safe area margins.
            # Both pose sets use the same degrees of freedom and scale.
            # Charge the slope penalty once per set and the step size once.
            home = copy(self)
            home.restore = False
            home.terms = self.terms[:8]
            home.reg = 0.
            home.strength, home.fold, home.low, home.high, home.stretch = 2.6, 2.4, .535, 1.91, .08
            self.home = home
            self.terms = self.terms[8:]
        return bounds

    def objective(self, x):
        cost, grad = super().objective(x)
        if self.restore:
            prior, slope = self.home.objective(x)
            cost += prior
            grad += slope
        for m, mt, ref in self.tilt:
            v = m@x+ref
            cost += self.keep*(v@v)
            grad += 2.*self.keep*(mt@v)
        return cost, grad


def repair(s, j, w, initial_j, initial_w, group, poses, pad):
    extra = copy(s)
    extra.poses = s.poses+poses
    changed = np.any((initial_j != j) | (initial_w != w), axis=1) & s.free
    touch = s.t[changed[s.t].any(1)]
    if not len(touch):
        return j, w
    zone = Region(extra, touch)
    before = [a for a, *_ in Region(s, zone.t).measures(initial_j, initial_w)]
    affected = np.zeros(len(zone.t), bool)
    for index, (area, normal, lo, _) in enumerate(zone.measures(j, w)):
        affected |= (normal < .12) | (lo < .23)
        if index < len(s.poses):
            rest = before[index]
            affected |= (((rest >= .5) & (area < .507) & (area < rest-.002))
                         | ((rest <= 2.) & (area > 1.986) & (area > rest+.005)))
    if not affected.any():
        return j, w
    return Press(extra, j, w, zone.t[affected], group, True, pad).solve()


class Guard(Press):
    """Protect lateral lifts, the forward reach and the adducted arm separately.

    Rows share their step and objective gradient. The principal-width
    constraint carries more weight than area on the deeply folded armpit.
    """
    def __init__(self, s, j, w, active, group, finish, narrow=False):
        super().__init__(s, j, w, active, group, pad=4 if narrow else 2)
        self.keep = .64 if finish else 1.55
        self.strength = 6.2 if finish else 16.
        self.low, self.high, self.fold = .533, 1.917, 2.4 if finish else 4.
        self.signed, self.turn = (50. if finish else 7.), .28
        self.under, self.axis = (32.5, .281) if finish else (5.4, .286)
        self.stretch = .053
        self.pressure = 1.7 if finish else 3.2
        self.guard = 50. if finish else 34.
        self.delta = .091 if finish else .088
        self.smoothing = .0012 if finish else .0024
        self.reg = .00012
        if narrow:
            self.guard = self.signed = self.under = 100.
            self.turn, self.axis, self.keep, self.pressure = .284, .292, 2.1, 1.8

    def prepare(self):
        bounds = super().prepare()
        if not len(bounds):
            return bounds
        front = copy(self)
        front.terms = self.terms[8:10]
        front.strength, front.low, front.high, front.fold = self.pressure, .571, 1.915, 5.8
        cross = copy(self)
        cross.terms = self.terms[10:]
        cross.signed, cross.turn, cross.under, cross.axis = self.guard, .273, self.guard*.71, .283
        cross.strength, cross.low, cross.high, cross.fold = .36, .46, 2.1, 2.85
        front.reg = cross.reg = 0.
        self.terms = self.terms[:8]
        self.extra = (front, cross)
        return bounds

    def objective(self, x):
        cost, grad = super().objective(x)
        for term in self.extra:
            value, slope = Coupled.objective(term, x)
            cost += value
            grad += slope
        return cost, grad


def _balance(s, j, w, initial_j, initial_w, group, front, reach, adduction):
    probe = copy(s)
    probe.poses = s.poses+front+reach
    changed = np.any((initial_j != j) | (initial_w != w), axis=1) & s.free
    zone = Region(probe, s.t[changed[s.t].any(1)])
    risk = np.zeros(len(zone.t), bool)
    for k, (a, n, lo, _) in enumerate(zone.measures(j, w)):
        risk |= (lo < .225) | (n < .125)
        if k < 8:
            risk |= (a < .51) | (a > 1.97)
        elif k < 10:
            risk |= (a < .52) | (a > 2.)
    if 0 < risk.sum() < 10500:
        j, w = Guard(probe, j, w, zone.t[risk], group, False).solve()
    # Check additional directions between the primary reach constraints.
    # Include the inner back, where the arm, neck and chest share a seam.
    probe.poses += [_press(s, -.29, -.116, 18., 6., 76.),
                    _press(s, .31, -.60, 8., 4., 47.)]
    x, _, z = s.q.T
    domain = (abs(x) < .235) & (z > .628) & (z < .912) & s.free
    zone = Region(probe, s.t[domain[s.t].any(1)])
    for attempt in range(2):
        inner = abs(zone.v[zone.tri].mean(1)[:, 0]) < .16
        risk = np.zeros(len(zone.t), bool)
        for k, (a, n, lo, _) in enumerate(zone.measures(j, w)):
            risk |= (n < .091) | (lo < .224)
            if k < 8:
                risk |= ((a > 1.985) | (a < .507)) & inner
        if not 0 < risk.sum() < 8500:
            break
        j, w = Guard(probe, j, w, zone.t[risk], group, True).solve()
        if attempt == 0:
            zone = Region(probe, s.t[np.isin(s.t, zone.t[risk]).any(1)])
    # Only a narrow residual strip, if any, needs a wider neighbourhood.
    # Give these triangles a stronger minimum-width penalty.
    probe.poses = s.poses+front+adduction+reach[:-1]+probe.poses[-2:]+[
        _press(s, -.42, -.155, 18., 5., 63.), _press(s, .43, .91, 10., 20., 23.)]
    # Check the intermediate width on the raised, bent-elbow reach.
    probe.poses.append(_partial(probe, 11, .71))
    domain = (abs(x) < .235) & (z > .602) & (z < .912) & s.free
    zone = Region(probe, s.t[domain[s.t].any(1)])
    risk = np.zeros(len(zone.t), bool)
    for _, n, lo, _ in zone.measures(j, w):
        risk |= (n < .112) | (lo < .235)
    if 0 < risk.sum() <= 800:
        j, w = Guard(probe, j, w, zone.t[risk], group, True, True).solve()
    return j, w


def refine(s, j, w, group):
    original = w
    w = _rear(s, j, w, group)
    s = copy(s)
    s.front_j, s.front_w = j, w
    press = [_press(s, .14, .22, 11., 9., 62.), _press(s, .65, .29, 9., 16., 48.)]
    bend = [_partial(s, i, dose) for i, dose in [(2, .28), (5, .49), (6, .49),
                                               (5, .795), (6, .795)]]
    extra = copy(s)
    adduct = [_press(s, -.31, -.04, 17., 8., 71.), _press(s, .47, 1.13, 13., 25., 34.)]
    extra.poses = press+adduct+bend
    x, _, z = s.q.T
    domain = (abs(x) > .038) & (z > .59) & (z < .873) & (abs(x) < .235) & s.free
    zone = Region(extra, s.t[domain[s.t].any(1)])
    affected = np.zeros(len(zone.t), bool)
    for index, (area, normal, lo, _) in enumerate(zone.measures(j, w)):
        affected |= (normal < .22) | (lo < .27)
        if index < len(press):
            affected |= (area < .54) | (area > 2.15)
        elif index < len(press)+len(adduct):
            affected |= (area < .34) | (area > 2.38)
    # Bound work on very dense or topologically inseparable surfaces.
    # Keep the original shoulder fit if this is not a local correction.
    if not 0 < affected.sum() <= 12000:
        return j, original
    extra.poses = s.poses+press+adduct+bend
    j2, w2 = Press(extra, j, w, zone.t[affected], group, pad=1).solve()
    verify = press+adduct+[_press(s, .235, .34, 14., 12., 55.)]+bend
    for pad in (0, 4):
        j2, w2 = repair(s, j2, w2, j, original, group, verify, pad)
    crossing = [_press(s, -.37, -.108, 17., 6., 71.),
                _press(s, .50, 1.209, 15., 26., 29.),
                _press(s, -.26, -.009, 19., 9., 73.),
                _press(s, .62, 1.335, 13., 29., 24.),
                _press(s, .235, .34, 14., 12., 55.)]
    j2, w2 = _balance(s, j2, w2, j, original, group, press, crossing, adduct)
    # Reject a numerical failure, any extra reversal or sliver on the
    # reach tests, or an increase in the number of area outliers.
    if (not np.isfinite(w2).all() or np.any(w2 < 0.)
            or np.max(abs(w2.sum(1)-1.)) > 1.e-6):
        return j, original
    extra.poses = verify+crossing[:-1]
    _, before = zone.assess(j, original)
    _, after = zone.assess(j2, w2)
    if np.any(after[:, :2] > before[:, :2]) or after[:, 2:4].sum() > before[:, 2:4].sum():
        return j, original
    return j2, w2
