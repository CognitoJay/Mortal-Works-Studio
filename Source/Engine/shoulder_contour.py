"""Preserve the top outline and arm radius on a sloping, resolved shoulder."""
import numpy as np
from anatomy04 import length, smooth, unit


def _ramp(x, a, b):
    return smooth((x-a)/(b-a))


def _dot(a, b):
    return np.einsum('ij,ij->i', a, b)


def _unit(v):
    return v/np.maximum(length(v)[:, None], 1.e-18)


def profile(g):
    """A tall shoulder cap needs space between its half-turn and arm pivots.

    Require enough triangles to resolve the crest. A horizontal arm already
    has much less turn left to make and does not need this extra rotation.
    """
    strength = 1.
    for side in 'LR':
        sh, el, _ = g.arms[side]
        drop = g.normalized('neck')[2]-sh[2]
        angle = np.rad2deg(np.arctan2(abs(el[0]-sh[0]), sh[2]-el[2]))
        scale = _ramp(drop, .046, .062)*_ramp(angle, 74., 43.)
        if not scale:
            return 0.
        dx, dy, dz = (g.q-sh).T
        crest = (abs(dx) < .065) & (abs(dy) < .065) & (dz > 0.) & (dz < .065)
        tri = g.t[crest[g.t].all(1)]
        if len(tri) < 24:
            return 0.
        pts = g.q[tri]
        spacing = np.median(length(pts-np.roll(pts, 1, axis=1)))
        strength = min(strength, scale*_ramp(spacing, .005, .0025))
    return float(strength)


def support_offset(g, side):
    # The half-turn helper has a slightly higher centre of rotation than
    # the humerus. Its offset remains expressed in the parent collar frame.
    sign = 1. if side == 'L' else -1.
    return np.array([-.0036*sign, 0., .0235])*g.height*g.collar_profile


class Contour:
    """A smooth upper boundary from collar to moving shaft, evaluated in 3D."""
    def __init__(self, field):
        s = field.s
        self.strength = s.profile
        sh, el, _ = s.arms[field.side].transpose(1, 0, 2)
        axis = _unit(el-sh)
        sign = np.where(field.local[:, 0] < 0., -1., 1.)
        lateral = _unit(np.cross(axis, [0., 1., 0.]))*sign[:, None]
        rel = field.local-sh
        depth = _dot(rel, axis)
        radius = _dot(rel, lateral)
        distance = length(rel-depth[:, None]*axis)
        # Make the exposed arm follow the shaft before its outer surface
        # can cross the rotating centreline. Fade toward the axillary fold.
        self.carry = (.944*self.strength*_ramp(depth, -.0122, .0528)
                      *_ramp(depth, .143, .1066)*_ramp(radius, -.046, -.0013)
                      *_ramp(distance, .075, .038))
        subset = field.sub
        self.axis = axis[subset]
        self.lateral = lateral[subset]
        self.arm = s.palette[field.side[subset], 6]
        self.depth = d = depth[subset]
        self.radius = r = radius[subset]
        y = rel[subset, 1]
        front = _ramp(abs(y), .066, .027)
        self.outer = (6417.*self.strength/len(subset)*front*_ramp(d, -.034, -.002)
                      *_ramp(d, .135, .080)*_ramp(r, -.002, .017))
        self.inner = (660.*self.strength/len(subset)*_ramp(d, .001, .052)
                      *_ramp(d, .145, .112)*_ramp(r, -.065, -.037)
                      *_ramp(r, .019, .002)*_ramp(abs(y), .074, .027))

        # Map triangle normals from upward-facing at the base of the neck
        # to outward-facing along the upper shaft, leaving the front and
        # back of the chest free to follow their own surface curvature.
        self.tri = t = field.M[::2].indices.reshape(-1, 3)
        self.sign = sign[subset][t].mean(1)
        self.along = d[t].mean(1)
        f = field.M@field.v
        n = _unit(np.cross(f[::2], f[1::2]))
        h = _ramp(self.along, -.045, .008)
        outward = self.sign*n[:, 0]*h+n[:, 2]*(1.-h)
        cap = (_ramp(self.along, -.086, -.047)*_ramp(self.along, .087, .04785)
               *_ramp(r[t].mean(1), -.046, -.007))
        self.curve = (5.92*self.strength*field.alpha*cap*_ramp(abs(y[t].mean(1)), .06, .012)
                      *_ramp(outward, .06, .55))

    def pose(self, pose):
        rot, moved = pose
        axis = np.einsum('nij,nj->ni', rot[self.arm], self.axis)
        lat = np.einsum('nij,nj->ni', rot[self.arm], self.lateral)
        shaft = axis[self.tri].mean(1)
        slope = np.arctan2(shaft[:, 2], shaft[:, 0]*self.sign)
        theta = -.225+(slope+.225)*_ramp(self.along, -.0712, .0368)
        tangent = np.column_stack((self.sign*np.cos(theta), np.zeros_like(theta), np.sin(theta)))
        return moved[self.arm], lat, axis, tangent

    def energy(self, points, normal, area, pose):
        center, lat, axis, tangent = pose
        # Penalise inward loss of the outer radius and loss of axial reach.
        radius = _dot(points-center, lat)
        depth = _dot(points-center, axis)
        dr = np.minimum(0., radius-.75*self.radius)
        dz = np.minimum(0., depth-.85*self.depth)
        cost = np.sum(self.outer*(dr**2+.15*dz**2))
        gp = (2.*self.outer)[:, None]*(dr[:, None]*lat+(.15*dz)[:, None]*axis)
        under = np.minimum(0., depth-.78*self.depth+.018)
        width = radius-self.radius
        cost += np.sum(self.inner*(under**2+.08*width**2))
        gp += (2.*self.inner)[:, None]*(under[:, None]*axis+(.08*width)[:, None]*lat)
        # Surface normals should be perpendicular to the moving tangent.
        cosine = _dot(normal, tangent)/area
        excess = cosine-np.clip(cosine, -.04, .04)
        cost += np.sum(self.curve*excess**2)
        gn = (2.*self.curve*excess/area)[:, None]*(tangent-(cosine/area)[:, None]*normal)
        return cost, gp, gn
