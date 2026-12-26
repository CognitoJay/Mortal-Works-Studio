"""Fit paired open eyelid rims and the separate optical layers behind them.

Coordinates are in thousandths of stature. No vertex ordering, actor names or
fixed vertex counts are required. Ambiguous rims use the ordinary surface fit.
"""
from dataclasses import dataclass
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from anatomy04 import smooth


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

    def gaze(self, points, direction):
        # Both optical layers carry iris detail. Shift them together, taper the
        # move to zero at the canthi, and follow the curved socket in depth.
        x = points[:, 0]
        u = (x - self.upper[0, 0])/self.width
        dx = direction * self.width * .085 * smooth(np.minimum(u,1.-u)/.30)
        ly, lz, uy, uz = self.profile(x)
        ly2, lz2, uy2, uz2 = self.profile(x+dx)
        dy = .5*(ly2+uy2-ly-uy)
        # Leave clearance for perspective and the curved, overlapping iris
        # sheet. Taper at the corners, which are fixed to the socket.
        dz = .5*(lz2+uz2-lz-uz) - .28*smooth(np.minimum(u,1.-u)/.25)
        return np.column_stack((dx, dy, dz))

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


def detect(v, triangles, features, side):
    """Require a complete skin boundary and a matching separate eye surface."""
    ex, ey, w, h, slope = features['eyes'][side]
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
    main = np.bincount(body).argmax()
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


def fit(a, key, v, axes, d, features, fields, native):
    """Only commit paired fits. Keep supplied shapes and creator profiles authoritative."""
    from portrait04 import SparseField, surface_points
    prim = a.primitive(*key)
    if 'BlinkL' in native or 'BlinkR' in native:
        return
    tri = (a.array(prim['indices']) if 'indices' in prim else np.arange(len(v))).reshape(-1,3)
    pair = [detect(v,tri,features,side) for side in 'LR']
    if not all(pair):
        return
    if np.intersect1d(pair[0].optical,pair[1].optical).size:
        return
    # A detached optical disc may only follow gaze. Never compress it as skin.
    optical = np.concatenate([eye.optical for eye in pair])
    lid_fields = {}
    surfaces = {}
    for idx, node in enumerate(a.doc['nodes']):
        if 'mesh' not in node:
            continue
        m = node['mesh']
        mesh = a.doc['meshes'][m]
        if 'lash' not in (node.get('name','')+' '+mesh.get('name','')).lower():
            continue
        for j,p in enumerate(mesh['primitives']):
            if (m,j)!=key:
                pts,local = surface_points(a,idx,j,d)
                _,labels = np.unique(np.round(pts,4),axis=0,return_inverse=True)
                faces = (a.array(p['indices']) if 'indices' in p else np.arange(len(pts))).reshape(-1,3)
                t = labels[faces]
                edges = np.column_stack((t.ravel(),t[:,[1,2,0]].ravel()))
                groups = components(labels.max()+1,edges)[labels]
                surfaces[m,j] = pts,local,groups
    for eye in pair:
        ids = np.union1d(eye.carrier,eye.fibres)
        delta = eye.blink(v[ids])
        delta[np.isin(ids,eye.fibres)] = eye.blink(v[eye.fibres],lash=True)
        if not np.isfinite(delta).all() or np.max(np.linalg.norm(delta,axis=1))>9.5:
            return
        blink = 'Blink'+eye.side
        lid_fields[blink] = {key:SparseField(len(v),ids,delta@axes)}
        for k,(pts,local,groups) in surfaces.items():
            x, y, z = pts.T
            ly,lz,uy,uz = eye.profile(x)
            near = ((x>=eye.upper[0,0]-6.) & (x<=eye.upper[-1,0]+6.) &
                    (abs(y-.5*(ly+uy))<10.) & (abs(z-.5*(lz+uz))<10.))
            ix = np.flatnonzero(near)
            if len(ix)<4:
                continue
            change = eye.blink(pts[ix],lash=True,strands=groups[ix])
            if np.max(np.linalg.norm(change,axis=1))>12.:
                return
            lid_fields[blink][k] = SparseField(len(pts),ix,change@local)
    # Include the opposite rim even where an expression originally had exactly
    # zero support there. Otherwise combining a squint with a blink can cross it.
    supports = np.concatenate([np.r_[eye.carrier,eye.fibres] for eye in pair])
    frame = np.linalg.inv(axes)
    # All checks succeeded. Install only the affected rows on the original meshes.
    for name, refs in list(fields.items()):
        if name in native or name.startswith('Gaze') or key not in refs or name in lid_fields:
            continue
        field = refs[key]
        ids = np.setdiff1d(np.union1d(field.rows,supports), optical)
        move = field.at(ids)
        def folded(changes):
            if name=='Squint':
                # Lift over the convex disc. Include the margin and nearby
                # lashes, so neither pulls inside the cheek.
                rise = np.maximum(0.,(changes@frame)[:,1])
                changes += (.68*rise)[:,None]*axes[2]
            return changes
        for eye in pair:
            carrier = np.isin(ids,eye.carrier)
            skin = v[ids[carrier]]
            ratio = eye.skin_weights(skin)[:,None]
            move[carrier] += ratio*(eye.follow(v,field,skin)-move[carrier])
            move[carrier] = folded(move[carrier])
            hair = np.isin(ids,eye.fibres)
            move[hair] = folded(eye.follow(v,field,v[ids[hair]]))
        refs[key] = SparseField(len(v),ids,move)
        for k,(pts,local,_) in surfaces.items():
            # Transfer the same blend to independent strips in their own local frame.
            changes = np.zeros_like(pts)
            for eye in pair:
                lash = lid_fields['Blink'+eye.side].get(k)
                if lash is not None:
                    changes[lash.rows] = folded(eye.follow(v,field,pts[lash.rows]))@frame@local
            value = SparseField(len(pts),np.arange(len(pts)),changes)
            if len(value.rows):
                refs[k] = value
    fields.update(lid_fields)
    gaze = all(len(eye.iris) for eye in pair) and not {'GazeL','GazeR'}.intersection(native)
    if gaze:
        for name, direction in (('GazeL',1),('GazeR',-1)):
            delta = np.vstack([eye.gaze(v[eye.optical],direction) for eye in pair])
            order = np.argsort(optical)
            fields[name] = {key:SparseField(len(v),optical[order],delta[order]@axes)}
    return dict(gaze=bool(gaze), sides={eye.side:dict(rim_rows=len(eye.upper)+len(eye.lower)-2,
                 iris_rows=len(eye.iris),optical_rows=len(eye.optical),lash_rows=len(eye.fibres)+sum(
                 len(field.rows) for k,field in lid_fields['Blink'+eye.side].items() if k!=key))
                 for eye in pair})
