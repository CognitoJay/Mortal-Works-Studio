"""Fit paired open eyelid rims and the separate optical layers behind them.

Coordinates are in thousandths of stature. No vertex ordering, actor names or
fixed vertex counts are required. Ambiguous rims use the ordinary surface fit.
"""
from dataclasses import dataclass
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from surface import smooth


def components(n, edges):
    net = coo_matrix((np.ones(len(edges), 'u1'), edges.T), shape=(n, n))
    return connected_components(net, directed=False, return_labels=True)[1]


def arcs(points, edges):
    """Walk both paths between canthi on a simple closed boundary."""
    adj = {}
    for a, b in edges:
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    if not all(len(r) == 2 for r in adj.values()):
        return
    left = min(adj, key=lambda i: points[i, 0])
    right = max(adj, key=lambda i: points[i, 0])
    paths = []
    for start in adj[left]:
        path = [left, start]
        while path[-1] != right:
            a, b = adj[path[-1]]
            path.append(b if path[-2] == a else a)
            if len(path) > len(adj):
                return
        arc = points[path]
        if len(path) < 8 or np.min(np.diff(arc[:, 0])) < -.22:
            return
        paths.append(arc[np.argsort(arc[:, 0])])
    return sorted(paths, key=lambda p: np.interp(.5*(p[0,0]+p[-1,0]), p[:,0], p[:,1]))


@dataclass
class Lid:
    side: str
    lower: np.ndarray
    upper: np.ndarray
    carrier: np.ndarray
    optical: np.ndarray
    fibres: np.ndarray
    iris: np.ndarray

    @property
    def width(self):
        return np.ptp(self.upper[:, 0])

    def profile(self, x):
        def sample(arc):
            return np.interp(x, arc[:,0], arc[:,1]), np.interp(x, arc[:,0], arc[:,2])
        return *sample(self.lower), *sample(self.upper)

    def blink(self, points, lash=False, strands=None):
        x, y, z = points.T
        ly, lz, uy, uz = self.profile(x)
        opening = uy - ly
        upper = y >= (uy + ly) * .5
        if strands is not None:
            # A swept hair's tip can lie beyond the canthus. Use its root for
            # the whole strand instead of stretching it across different arcs.
            order = np.argsort(strands)
            dist = np.minimum(np.hypot(y-ly,z-lz),np.hypot(y-uy,z-uz))
            dist += np.maximum(0.,np.maximum(self.upper[0,0]-x,x-self.upper[-1,0]))
            for group in np.split(order, np.flatnonzero(np.diff(strands[order]))+1):
                if np.ptp(x[group]) > .42*self.width:
                    continue  # Continuous lash strip. Follow the entire edge.
                root = group[dist[group].argmin()]
                for arr in (ly,lz,uy,uz,opening,upper):
                    arr[group] = arr[root]
        rim_y = np.where(upper, uy, ly)
        rim_z = np.where(upper, uz, lz)
        # A shared curved line keeps both rims together, including at the corners.
        contact = ly + .24*opening
        depth = np.maximum(lz, uz) + .44*smooth(opening / 2.)
        # A very short overlap seals independently sampled lid rims, including
        # the corners. The upper lash line passes just in front of the lower.
        seal=np.minimum(.088,.0046*self.width)*smooth(opening/.58)
        contact+=np.where(upper,-seal,seal)
        depth+=np.where(upper,.82*seal,0.)
        dy, dz = contact - rim_y, depth - rim_z
        if lash:
            # Rotate upper lashes at the root as the lid falls. Preserve strand
            # length rather than flattening the hairs against the closing lid.
            angle = .84*upper*smooth(opening / 2.)
            c, s = np.cos(angle), np.sin(angle)
            dy += (c-1)*(y-rim_y) - s*(z-rim_z)
            dz += s*(y-rim_y) + (c-1)*(z-rim_z)
        else:
            # Spread the stretch into the folds. Leave cheeks and brows at rest.
            weight = smooth(1.-np.abs(y-rim_y)/np.where(upper, 8., 6.))
            weight *= smooth((10.-np.abs(z-rim_z))/6.)
            dy *= weight
            dz *= weight
        return np.column_stack((np.zeros_like(x), dy, dz))

    def follow(self, v, field, points):
        """Apply the same expression displacement to the two contact edges.

        GlTF morphs add linearly. Without matched motion, smiling can reopen a
        closed blink and a squint can drive the lower rim through the upper.
        """
        if not hasattr(self, '_rows'):
            tree = cKDTree(v[self.carrier])
            self._rows = [self.carrier[tree.query(arc)[1]] for arc in (self.lower,self.upper)]
        move = []
        for arc, ids in zip((self.lower,self.upper), self._rows):
            changes = field.at(ids)
            move.append(np.column_stack([np.interp(points[:,0],arc[:,0],d) for d in changes.T]))
        return .5*(move[0]+move[1])

    def skin_weights(self, points):
        x,y,z = points.T
        ly,lz,uy,uz = self.profile(x)
        gap = np.minimum(np.hypot(y-ly,z-lz),np.hypot(y-uy,z-uz))
        outside = np.maximum(self.lower[0,0]-x,x-self.lower[-1,0])
        return smooth(1.-np.hypot(gap,np.maximum(outside,0.))/4.)


def detect(v, triangles, features, side, skin_count=None):
    """Require a complete skin boundary and a matching separate eye surface."""
    ex, ey, w, h, slope = features['eyes'][side]
    h=max(h,w*.40)
    x, y, z = v.T
    near = ((abs(x-ex)<w*1.9) & (abs(y-ey)<h*3.7) &
            (z>features['nose'][2]-43.) & (abs(x-ex)<23.))
    local = triangles[near[triangles].all(1)]
    if len(local) < 100:
        return
    rows, inv = np.unique(local, return_inverse=True)
    # Reunite UV splits for *analysis only*, never change source connectivity.
    _, first, weld = np.unique(np.round(v[rows], 4), axis=0, return_index=True, return_inverse=True)
    points = v[rows[first]]
    tri = weld[inv.reshape(-1,3)]
    edges, count = np.unique(np.sort(tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2), axis=1),
                             axis=0, return_counts=True)
    body = components(len(points), edges)
    main = np.bincount(body if skin_count is None else body[rows[first]<skin_count]).argmax()
    boundary = edges[(count==1) & (body[edges[:,0]]==main)]
    if not len(boundary):
        return
    ring = components(len(points), boundary)[boundary[:,0]]
    candidates = []
    for label, n in zip(*np.unique(ring, return_counts=True)):
        if not 24 <= n <= 1500:
            continue
        e = boundary[ring==label]
        p = points[np.unique(e)]
        center = .5*(p.min(0)+p.max(0))
        span = np.ptp(p,axis=0)
        if not (w < span[0] < 2.65*w and .55*h < span[1] < 2.8*h and
                abs(center[0]-ex)<.54*w and abs(center[1]-ey)<1.1*h):
            continue
        pair = arcs(points, e)
        if not pair:
            continue
        lo, hi = pair
        sample = np.linspace(lo[0,0], lo[-1,0], 25)
        gap = np.interp(sample,hi[:,0],hi[:,1])-np.interp(sample,lo[:,0],lo[:,1])
        if np.min(gap[2:-2]) > .04 and .55*h < gap.max() < 2.4*h:
            candidates.append((lo,hi,center,span))
    if len(candidates) != 1:
        return
    lo,hi,center,span = candidates[0]
    groups = body[weld]
    optical, disc, fibres = [], [], []
    for label, n in zip(*np.unique(groups, return_counts=True)):
        if label == main:
            continue
        ids = rows[groups==label]
        p = v[ids]
        offset = abs(.5*(p.min(0)+p.max(0))-center)
        size = np.ptp(p,axis=0)/span[0]
        if n>=24 and offset[0]<.21*span[0] and offset[1]<.6*span[1] and offset[2]<5.:
            if .8<size[0]<1.25 and .12<size[1]<.70 and size[2]<.74:
                optical.append(ids)
            elif .25<size[0]<.68 and .66<size[1]/size[0]<1.35:
                disc.append(ids)
        elif 3<=n<=24 and size[0]<.14 and size[1]<.22 and size[2]<.25:
            # Some assets place fine lash hairs in the same material as Skin.
            uy = np.interp(p[:,0],hi[:,0],hi[:,1])
            uz = np.interp(p[:,0],hi[:,0],hi[:,2])
            if (p[:,0].min()>=lo[0,0] and p[:,0].max()<=lo[-1,0]
                    and np.min(np.hypot(p[:,1]-uy,p[:,2]-uz))<.49):
                fibres.extend(ids)
    if len(optical)!=1 or len(disc)>1:
        return
    iris = disc[0] if disc else np.empty(0,dtype=int)
    return Lid(side,lo,hi,rows[groups==main],np.r_[optical[0],iris],
               np.asarray(fibres,dtype=int),iris)



def track_layers(lid,eye,disc,dx,dy):
    """Translate the iris across the cornea without pulling on the socket.

    The optical sheets have independent boundaries. Compressing the outside
    of both sheets to keep the corners fixed also squashes a round pupil.
    Keep the sclera seated at the canthi while the iris travels. Fit
    a curved support in the actor's own face frame to transport its depth.
    """
    iris=eye[disc]
    x,y,z=iris.T
    center=.5*(iris.min(0)+iris.max(0))
    x=x-center[0];y=y-center[1]
    ly,lz,uy,uz=lid.profile(np.array([center[0]]))
    travel=np.array([dx*lid.width*.09,dy*max(.4,uy[0]-ly[0])*.203])
    def basis(u,v):return np.column_stack((np.ones_like(u),u,v,u*u,v*v,u*v))
    design=basis(x,y)
    weights=np.linalg.lstsq(design,z,rcond=None)[0]
    depth=(basis(x+travel[0],y+travel[1])-design)@weights
    # Leave a small separation so two adjacent sheets cannot clip across
    # one another as the pupil passes over a polygonal, shallow socket.
    low,lo,high,hi=lid.profile(iris[:,0]+travel[0])
    extreme=iris[:,1]+travel[1]
    near=np.maximum(low-extreme,extreme-high)
    height=np.where(extreme>(high+low)*.5,hi,lo)
    depth=np.minimum(depth,height-z+.78-.97*smooth((near+1.33)/1.73))
    result=np.zeros_like(eye)
    sink=.278 if dy<0 else .074
    depth-=sink
    limit=abs(eye[~disc,0]-center[0])/lid.width
    result[~disc,2]=-(.46+sink)*smooth((.67-limit)/.388)
    result[disc,:2]=travel
    result[disc,2]=np.clip(depth,-2.6,2.6)
    return result
