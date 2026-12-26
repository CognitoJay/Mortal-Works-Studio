"""Skin close-fitting garment layers against a separately fitted body."""
import re
import json
import os
from tempfile import NamedTemporaryFile
import numpy as np
from numba import njit
from scipy.spatial import cKDTree


_LABELS = {
    'shoe': 'shoe shoes sneaker sneakers boot boots trainer trainers footwear sandal sandals',
    'bottom': 'bottom bottoms trouser trousers pant pants jeans leggings tights shorts breeches stockings',
    'top': 'top tops shirt shirts tshirt singlet jersey tanktop vest blouse bodice pullover sweater',
    'sleeve': 'sleeve sleeves',
    'skirt': 'skirt skirts',
    'trim': 'trim braidtrim embroidery piping seam seams filigree',
}
_KINDS = {name: kind for kind, words in _LABELS.items() for name in words.split()}
_ANATOMY = frozenset('skin face scalp eye eyes lid lashes hair groom brow beard teeth tongue head hand foot finger jaw'.split())


def garment_kind(part):
    """Recognize explicit garment labels. Never infer clothing from the row count."""
    # "Button face" describes the visible side of a fastener. Strip that
    # material phrase only. The mesh still needs an explicit garment label,
    # and anatomical names on the mesh itself must continue to win.
    material=re.sub(r'(?i)(?<![a-z])button[ _.-]*face(?![a-z])','button',part.get('material') or '')
    label = material+' '+(part.get('name') or '')
    tokens = re.findall('[a-z]+', re.sub('([a-z])([A-Z])', r'\1 \2', label).lower())
    if _ANATOMY.intersection(tokens):
        return None
    for name in tokens:
        if name in _KINDS:
            return _KINDS[name]
    return None


@njit(cache=True)
def _project(points, faces, limits, index):
    """Closest point on a triangle soup. Traverse the nearer child first."""
    stack = np.empty(64, np.int32)
    bary = np.zeros((len(points), 3))
    chosen = np.zeros(len(points), np.int32)
    for row in range(len(points)):
        x, y, z = points[row]
        best = np.inf
        stack[0] = 0
        top = 1
        while top:
            top -= 1
            node = stack[top]
            d2 = 0.
            for axis in range(3):
                d2 += max(0., limits[node, 0, axis] - points[row, axis],
                          points[row, axis] - limits[node, 1, axis])**2
            if d2 >= best:
                continue
            a, b, axis = index[node]
            if axis >= 0:
                if points[row, axis] < (limits[a, 1, axis]+limits[b, 0, axis])*.5:
                    a, b = b, a
                stack[top], stack[top+1] = a, b
                top += 2
                continue
            for i in range(a, b):
                tri = faces[i]
                px, py, pz = x-tri[0,0], y-tri[0,1], z-tri[0,2]
                ux, uy, uz = tri[1,0]-tri[0,0], tri[1,1]-tri[0,1], tri[1,2]-tri[0,2]
                vx, vy, vz = tri[2,0]-tri[0,0], tri[2,1]-tri[0,1], tri[2,2]-tri[0,2]
                uu, vv, uv = ux*ux+uy*uy+uz*uz, vx*vx+vy*vy+vz*vz, ux*vx+uy*vy+uz*vz
                pu, pv = ux*px+uy*py+uz*pz, vx*px+vy*py+vz*pz
                det = uu*vv-uv*uv
                if det <= 1e-16*uu*vv:
                    continue
                s, t = (pu*vv-pv*uv)/det, (pv*uu-pu*uv)/det
                if s < 0 or t < 0 or s+t > 1:
                    # Project only onto edges outside the point's halfspaces.
                    edge = np.inf
                    m, n = 0., 0.
                    if t <= 0.:
                        m = min(1., max(0., pu/uu))
                        edge = m*(m*uu-2*pu)
                    if s <= 0.:
                        q = min(1., max(0., pv/vv))
                        val = q*(q*vv-2*pv)
                        if val < edge:
                            m, n, edge = 0., q, val
                    if s+t >= 1.:
                        ll = uu+vv-2*uv
                        q = min(1., max(0., (pv-pu+uu-uv)/max(ll,1e-30)))
                        if uu-2*pu+q*(q*ll-2*(pv-pu+uu-uv)) < edge:
                            m, n = 1.-q, q
                    s, t = m, n
                d2 = (px-s*ux-t*vx)**2 + (py-s*uy-t*vy)**2 + (pz-s*uz-t*vz)**2
                if d2 < best:
                    best = d2
                    chosen[row] = i
                    bary[row,0], bary[row,1], bary[row,2] = 1.-s-t, s, t
    return chosen, bary


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-15)


def _normals(v, tri):
    n = np.zeros_like(v)
    a, b, c = v[tri].transpose(1,0,2)
    f = np.cross(b-a, c-a)
    for ids in tri.T:
        np.add.at(n, ids, f)
    return _unit(n)


class Surface:
    """Balanced triangle hierarchy for unsampled nearest-surface transfer."""

    def __init__(self, vertices, triangles):
        self.vertices = vertices
        faces = vertices[triangles]
        lo, hi = faces.min(1), faces.max(1)
        centers = (hi+lo)*.5
        order = np.arange(len(faces))
        limits, index = [], []

        def split(a,b):
            node = len(index)
            rows = order[a:b]
            bounds = lo[rows].min(0), hi[rows].max(0)
            limits.append(bounds)
            index.append((a,b,-1))
            if b-a > 16:
                axis = int(np.argmax(bounds[1]-bounds[0]))
                mid = (a+b)//2
                rows[:] = rows[np.argpartition(centers[rows,axis], mid-a)]
                index[node] = split(a,mid), split(mid,b), axis
            return node

        split(0, len(order))
        self.limits = np.asarray(limits)
        self.index = np.asarray(index, dtype=np.int32)
        self.tri = triangles[order]
        self.faces = faces[order]
        self.normals = _normals(vertices, triangles)

    def project(self, points):
        hit, bary = _project(points, self.faces, self.limits, self.index)
        tri = self.tri[hit]
        anchors = np.einsum('ij,ijk->ik', bary, self.vertices[tri])
        normals = _unit(np.einsum('ij,ijk->ik', bary, self.normals[tri]))
        gap = np.einsum('ij,ij->i', points-anchors, normals)
        return tri, bary, anchors, normals, gap


def _transfer(joints, weights, tri, bary, count):
    # Interpolate the body skin at the actual projection, not the nearest
    # vertex. Preserve four slots and use a deterministic tie break at seams.
    from bind04 import reduce_cols
    j = np.empty((len(tri), 4), np.uint16)
    w = np.empty((len(tri), 4), np.float32)
    for start in range(0, len(tri), 16384):
        rows = slice(start, start+16384)
        f = tri[rows]
        mass = np.zeros((len(f), count))
        np.add.at(mass, (np.arange(len(f))[:,None,None], joints[f]),
                  weights[f] * bary[rows,:,None])
        j[rows], w[rows], _ = reduce_cols(dict(enumerate(mass.T)),len(f))
    return j, w


def _smooth_top(v, j, w, height):
    """Smooth a compact top in rest space. Thread, facing and UV splits share
    a field even when their triangle components are disconnected."""
    from bind04 import reduce_cols
    from scipy.ndimage import gaussian_filter, map_coordinates
    xyz = ((v-v.min(0))/(height*.005)).T
    nodes = tuple(np.rint(xyz).astype(int))
    shape = tuple(np.max(nodes,axis=1)+1)
    channels = {}
    for bone in np.unique(j[w>0]):
        mass = np.zeros(shape,np.float32)
        np.add.at(mass,nodes,np.sum(w*(j==bone),axis=1))
        field = gaussian_filter(mass,2.65)
        channels[bone] = map_coordinates(field,xyz,order=1,mode='nearest')
    total = np.sum(list(channels.values()),axis=0)
    for weight in channels.values():
        weight /= total
    return reduce_cols(channels,len(v))[:2]


def _seat_top(part, surface, probes, j, w, height, vertical=False):
    """Take up slack near the straps without pinning trim to the skin.

    A shared spatial field moves the fabric, its seams and its lining. Each
    sampled pose limits how far the field may move along the skin normal.
    """
    from scipy.ndimage import gaussian_filter, map_coordinates
    from motion import skin
    v = part['position']
    gap_floor = height*(.00048 if vertical else .00070)
    _, _, _, normal, gap = surface.project(v)
    center_x = probes[0][2][0,0]
    x = np.abs(v[:,0]-center_x)/height
    z = (v[:,2]-surface.vertices[:,2].min())/height
    blend = np.clip((z-.66)/.06,0.,1.)*np.clip((x-.012)/.024,0.,1.)
    if not np.any(blend):
        return None
    desired = -normal * (blend*np.clip(gap-height*.002,0.,height*.0085))[:,None]
    if vertical:
        desired[:,:2] = 0.
        desired[:,2] = -np.clip((z-.815)/.025,0.,1.)*np.clip(gap-height*.001,0.,height*.0025)
    # Normalize by sample density to avoid pulling the material towards
    # densely tessellated piping or the centres of disconnected components.
    step = height*.005
    xyz = ((v-v.min(0))/step).T
    nodes = tuple(np.rint(xyz).astype(int))
    density = np.zeros(tuple(np.max(nodes,axis=1)+1))
    np.add.at(density,nodes,1.)
    density = np.maximum(gaussian_filter(density,1.5),1.e-12)
    delta = np.empty_like(v)
    jac = np.empty((len(v),3,3))
    for axis in range(3):
        grid = np.zeros_like(density)
        np.add.at(grid,nodes,desired[:,axis])
        field = gaussian_filter(grid,1.5)/density
        delta[:,axis] = map_coordinates(field,xyz,order=1,mode='nearest')
        for k in range(3):
            if field.shape[k] == 1:
                jac[:,axis,k] = 0.
            else:
                derivative = np.gradient(field,step,axis=k)
                jac[:,axis,k] = map_coordinates(derivative,xyz,order=1,mode='nearest')

    # Directional derivative of posed distance with respect to the change
    # in rest position. A point close to the skin reserves space for motion.
    def allowed(distance, gradient, margin=gap_floor):
        inward = -np.einsum('ij,ij->i',gradient,delta)
        return np.divide(np.maximum(0.,distance-margin),inward,
                         out=np.ones(len(v)),where=inward>1.e-8)

    cap = np.minimum(1.,allowed(gap, normal))
    limits = []
    for kinds, mesh, points, rot, moved in probes:
        if not ('top' in kinds or 'strap' in kinds):
            continue
        posed = skin(v,points,j,w,rot,moved)
        _,_,_,n,g = mesh.project(posed)
        gradient = np.einsum('nijk,ni,nj->nk',rot[j],w,n)
        # Leave room for the edges between sampled points where the arm
        # sweeps past the side of the torso, between half and full lift.
        margin = height*(.00056 if vertical else .0012) if 'sweep' in kinds else gap_floor
        cap = np.minimum(cap,allowed(g,gradient,margin))
        limits.append((mesh,points,rot,moved,min(height*.00025,g.min())))

    # Blend the most restrictive contacts into adjacent cloth with a compact
    # C1 kernel. Its derivative is included in the shading-frame transform.
    mask = np.ones(len(v))
    slope = np.zeros_like(v)
    radius = height*(.009 if vertical else .0155)
    tree = cKDTree(v)
    for i in np.argsort(cap,kind='stable'):
        if cap[i]>=.999:
            break
        if mask[i]<=cap[i]+.006:
            continue
        rows = np.asarray(tree.query_ball_point(v[i],radius))
        d = (v[rows]-v[i])/radius
        alpha = 1.-np.sum(d*d,axis=1)
        strength = 1.-cap[i]/mask[i]
        factor = 1.-strength*alpha**2
        slope[rows] = (slope[rows]*factor[:,None]
                       + (mask[rows]*alpha*4.*strength/radius)[:,None]*d)
        mask[rows] *= factor
    matrix = np.eye(3)+jac*mask[:,None,None]+delta[:,:,None]*slope[:,None,:]
    det = np.linalg.det(matrix)
    if det.min()<.35 or det.max()>1.8:
        return None
    target = v+delta*mask[:,None]
    g0 = surface.project(target)[-1]
    if g0.min()<height*.00025:
        return None
    for mesh,points,rot,moved,minimum in limits:
        posed = skin(target,points,j,w,rot,moved)
        if mesh.project(posed)[-1].min()<max(0.,minimum-1.e-7):
            return None
    _move_layer(part,target,matrix)
    return dict(rows=int(np.count_nonzero(np.linalg.norm(target-v,axis=1)>1.e-6)),
                peak_mm=round(float(np.linalg.norm(target-v,axis=1).max())*1000,3),
                minimum_rest_mm=round(float(g0.min())*1000,3))


def _try_smoothing(part, project, probes, j, w, height, surface):
    """Keep the barycentric solution unless smoothing improves a peak reach
    and the projected garment stays outside the torso after correction."""
    from motion import skin
    v = part['position']
    if len(v)<300 or np.any(np.ptp(v,axis=0)>height*np.array([.33,.30,.47])):
        return None
    cj,cw = _smooth_top(v,j,w,height)
    trial = part.copy()
    report = _adjust(trial,project,probes,cj,cw,'top',height)
    if report.get('review') or report['status'] not in ('Adjusted','Clear'):
        return None
    _, posed_body, points, rot, moved = probes[0]
    faces = part['triangles']

    def damage(rest, posed):
        def area(points):
            a,b,c = points[faces].transpose(1,0,2)
            return np.linalg.norm(np.cross(b-a,c-a),axis=1)
        before = area(rest)
        after = area(posed)
        return int(np.count_nonzero((after<.5*before)|(after>2*before)))

    posed = skin(trial['position'],points,cj,cw,rot,moved)
    if damage(trial['position'],posed) >= damage(v,skin(v,points,j,w,rot,moved)):
        return None
    if posed_body.project(posed)[-1].min() < height*.00025:
        return None
    snug = trial.copy()
    adjustment = _seat_top(snug,surface,probes,cj,cw,height)
    if adjustment:
        lifted = skin(snug['position'],points,cj,cw,rot,moved)
        if damage(snug['position'],lifted)<=damage(trial['position'],posed):
            trial = snug
            report['strap_fit'] = adjustment
    part.update(trial)
    return cj,cw,report


def _clearance(v, constraints, height, compact=False):
    # A compact smooth displacement field carries neighbouring trim and
    # inner lining together. Clamping each row would crush the garment.
    delta = np.zeros_like(v)
    jac = np.tile(np.eye(3), (len(v),1,1))
    tree = cKDTree(v)
    margin = height*(.00068 if compact else .0011)
    for ids, normal, gap in constraints:
        near = np.flatnonzero(gap < margin)
        for k in near[np.argsort(gap[near], kind='stable')]:
            i = ids[k]
            need = margin-gap[k]-np.dot(delta[i], normal[k])
            if need <= height*.00005:
                continue
            if need > height*.009:
                return None
            radius = max(height*.019, need*4.) if compact else max(height*.028,need*7.)
            rows = np.asarray(tree.query_ball_point(v[i], radius))
            d = (v[rows]-v[i])/radius
            alpha = 1.-np.sum(d*d, axis=1)
            move = need*normal[k]/max(np.dot(normal[k], normal[k]),.55)
            delta[rows] += (alpha**2)[:,None]*move
            jac[rows] -= (4./radius)*alpha[:,None,None]*move[None,:,None]*d[:,None,:]
    return delta, jac


def _probes(surface, joints, weights, fit, strap=False):
    """Probe a reach and a deep flexion. Pull contact gradients back to rest
    space through each garment row's actual linear blend of joint rotations."""
    from motion import fk, skin, drive_supports
    from rig import motions
    from scipy.spatial.transform import Rotation
    names = fit['roles'].tolist()
    points = fit['world_cm']*.01
    clips = motions(fit)
    both = clips['Reach left'][1][2] @ clips['Reach right'][1][2]
    bend = np.tile(np.eye(3), (len(names),1,1))
    for role, angle in [('spine',26),('chest',24),('thigh.L',-70),('thigh.R',-70),
                        ('shin.L',85),('shin.R',85)]:
        bend[names.index(role)] = Rotation.from_rotvec([np.deg2rad(angle),0,0]).as_matrix()
    for kinds, local in [(('top','trim'),both), (('bottom','shoe'),clips['Knees'][1][2]),
                         (('top','trim','bottom'), drive_supports(bend, names))]:
        rot, moved = fk(points,fit['parent'],local)
        posed = skin(surface.vertices,points,joints,weights,rot,moved)
        yield kinds, Surface(posed, surface.tri), points, rot, moved
    if strap:
        half = clips['Reach left'][1][1] @ clips['Reach right'][1][1]
        sweep = Rotation.from_rotvec(Rotation.from_matrix(both).as_rotvec()*.75).as_matrix()
        for kinds, local in [(('strap',),half), (('strap','sweep'),sweep),
                             (('strap',),clips['Body check'][1][2])]:
            rot, moved = fk(points,fit['parent'],local)
            posed = skin(surface.vertices,points,joints,weights,rot,moved)
            yield kinds, Surface(posed,surface.tri), points, rot, moved


def _adjust(part, project, probes, j, w, kind, height, compact=False):
    from motion import skin
    v = part['position']
    rows = np.arange(len(v))
    tri, bary, anchor, normals, gap = project
    constraints = [(rows,normals,gap)]
    for kinds, mesh, points, rot, moved in probes:
        if kind not in kinds:
            continue
        posed = skin(v,points,j,w,rot,moved)
        _,_,_,n,g = mesh.project(posed)
        near = rows[g < height*.0011]
        grad = np.einsum('nijk,ni,nj->nk',rot[j[near]],w[near],n[near])
        constraints.append((near,grad,g[near]))
    repair = _clearance(v,constraints,height,compact)
    if repair is None:
        if probes:
            result = _adjust(part, project, (), j, w, kind, height)
            result['review'] = 'Pose clearance could not be guaranteed'
            return result
        return dict(status='Review deep intersections')
    delta, jac = repair
    magnitude = np.linalg.norm(delta,axis=1)
    maximum = float(magnitude.max())
    if maximum == 0:
        return dict(status='Clear')
    changed = magnitude > 0
    matrix = jac[changed]
    det = np.linalg.det(matrix)
    report = dict(rows=int(changed.sum()),peak_mm=round(maximum*1000,3),
                  min_det=round(float(det.min()),4), max_det=round(float(det.max()),4))
    if maximum > height*.012 or det.min()<.28 or det.max()>2.2:
        if probes:
            result = _adjust(part, project, (), j, w, kind, height)
            result['review'] = 'Pose clearance exceeded deformation limit'
            return result
        return dict(report,status='Review deformation')
    _move_layer(part,v+delta,jac)
    return dict(report,status='Adjusted')


def _move_layer(part, target, jac):
    # Transform the authored shading frames by the displacement field's
    # differential so hard normals, split UVs and tangent signs stay intact.
    changed = np.any(target!=part['position'],axis=1)
    matrix = jac[changed]
    if 'normal' in part:
        norm = part['normal'].copy()
        norm[changed] = _unit(np.einsum('nij,ni->nj', np.linalg.inv(matrix),norm[changed]))
        part['normal'] = norm
    if 'TANGENT' in part:
        tangent = part['TANGENT'].copy()
        tangent[changed,:3] = _unit(np.einsum('nij,nj->ni',matrix,tangent[changed,:3]))
        part['TANGENT'] = tangent
    part['position'] = target
    part['garment_adjusted'] = True


def _settle_creator_edges(part, surface, probes, fit, J, W, j, w, height):
    """Relax the crest downward and keep the armhole out of the lowered arm."""
    from motion import fk, skin
    from scipy.spatial.transform import Rotation
    state = ('position','normal','TANGENT')

    def crop(rows):
        return {key:part[key][rows] for key in state if key in part}

    def merge(piece, rows):
        for key in state:
            if key in piece:
                part[key][rows] = piece[key]

    # Two bounded steps avoid dragging the outside edge towards the neck.
    points = fit['world_cm']*.01
    rows = part['position'][:,2]>points[0,2]+height*.78
    if rows.any():
        crest = crop(rows)
        for _ in range(2):
            if not _seat_top(crest,surface,probes,j[rows],w[rows],height,vertical=True):
                break
        merge(crest,rows)

    # The original Idle and Greeting start with the upper arms tucked in.
    # Test a conservative bilateral version of that motion as well as lifts.
    names = fit['roles'].tolist()
    local = np.tile(np.eye(3),(len(names),1,1))
    for side,sign in [('L',1),('R',-1)]:
        local[names.index('upperarm.'+side)] = Rotation.from_rotvec(
            np.deg2rad([1.7,14.*sign,4.2*sign])).as_matrix()
    r,m = fk(points,fit['parent'],local)
    mesh = Surface(skin(surface.vertices,points,J,W,r,m),surface.tri)
    probes.insert(0,(('top',),mesh,points,r,m))
    v = part['position']
    relative = v-points[0]
    gaps = mesh.project(skin(v,points,j,w,r,m))[-1]
    contact = (gaps<0)&(relative[:,2]>.67*height)&(relative[:,2]<.79*height)
    if not contact.any():
        return True
    depth = -gaps[contact].min()
    if depth>height*.007:
        return False
    # A compact C1 displacement lowers the opening as the arm meets the
    # ribs. Move the facing and decorative seam with the fabric.
    side = np.sign(relative[:,0])
    relative[:,0] = abs(relative[:,0])
    center = np.median(relative[contact],axis=0)
    radii = height*np.array([.046,.066,.070])
    d = (relative-center)/radii
    rows = np.all(abs(d)<1.55,axis=1)
    arm = crop(rows)
    d = d[rows]
    alpha = np.maximum(0.,1.-np.sum(d*d,axis=1))
    offset = np.zeros_like(d)
    offset[:,0] = -side[rows]*depth*.74
    offset[:,2] = -depth*2.65
    d[:,0] *= side[rows]
    jac = np.eye(3)-4.*alpha[:,None,None]*offset[:,:,None]*(d/radii)[:,None,:]
    _move_layer(arm,arm['position']+offset*(alpha**2)[:,None],jac)
    for _ in range(2):
        project = surface.project(arm['position'])
        result = _adjust(arm,project,probes,j[rows],w[rows],'top',height,compact=True)
        if result.get('review') or result['status'] not in ('Adjusted','Clear'):
            return False
    merge(arm,rows)
    return True


def _long_edges(v,tri,height,fraction):
    e = np.sort(tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1)
    e = e[np.linalg.norm(v[e[:,0]]-v[e[:,1]],axis=1)>fraction*height]
    return np.unique(e,axis=0)


def _lower_motion(part, tri, kind, surface, height, fit, J, W, j, w):
    """Check long boot edges in stride and the folded back of the knee.

    A boot shaft can bridge the ankle with both end points in the clear.
    Carry each midpoint by its two skinned ends, and pull the contact normal
    back through their averaged rotation. Re-project on sharp knee folds.
    """
    from motion import fk, skin
    from rig import motions
    start = part['position']
    if len(start)<12 or len(start)>180000 or not len(tri):
        return None
    clips = motions(fit)
    if kind=='shoe':
        if 'Walk in place' not in clips:
            return None
        walk = clips['Walk in place'][1]
        poses = [walk[k] for k in range(0,len(walk)-1,max(1,(len(walk)-1)//4))]
    else:
        poses = [clips['Knees'][1][2]]
    edges = _long_edges(start,tri,height,.003)
    points = fit['world_cm']*.01
    probes = [(surface,None,None)]
    for local in poses:
        R,m = fk(points,fit['parent'],local)
        body = skin(surface.vertices,points,J,W,R,m)
        probes.append((Surface(body,surface.tri),R,m))

    def samples(v):
        return np.vstack([v,v[edges].mean(1)])

    current = start.copy()
    jac = np.tile(np.eye(3),(len(start),1,1))
    for cycle in range(7):
        constraints = []
        worst = np.inf
        for mesh,R,m in probes:
            v = current if R is None else skin(current,points,j,w,R,m)
            _,_,_,n,g = mesh.project(samples(v))
            worst = min(worst,g.min())
            near = np.flatnonzero(g<height*.0008)
            if not len(near):
                continue
            if R is None:
                gradient = n[near]
            else:
                M = np.einsum('ni,nijk->njk',w,R[j])
                gradient = np.einsum('nij,ni->nj',samples(M)[near],n[near])
            constraints.append((near,gradient,g[near]))
        if worst>=height*(.00006 if cycle else .00025):
            break
        if cycle==6 or worst< -height*.003:
            return None
        repair = _clearance(samples(current),constraints,height)
        if repair is None:
            return None
        delta,F = repair
        current += delta[:len(start)]
        jac = F[:len(start)]@jac
    if not cycle:
        return None
    movement = np.linalg.norm(current-start,axis=1)
    det = np.linalg.det(jac)
    if movement.max()>height*.006 or det.min()<.5 or det.max()>1.8:
        return None

    def area(v):
        a,b,c = v[tri].transpose(1,0,2)
        return np.cross(b-a,c-a)

    ref,trial = area(start),area(current)
    size = np.linalg.norm(ref,axis=1)
    valid = size>height**2*1.e-12
    ratio = np.linalg.norm(trial,axis=1)[valid]/size[valid]
    if (ratio<.5).any() or (ratio>2.).any() or (np.sum(ref*trial,axis=1)[valid]<=0.).any():
        return None
    _move_layer(part,current,jac)
    return dict(rows=int((movement>1.e-6).sum()),peak_mm=round(float(movement.max())*1000,3),
                edge_samples=int(len(edges)),minimum_mm=round(float(worst)*1000,3),
                passes=cycle,weights_changed=False)


def _creator_skin(a, pieces, prim):
    """Read the authored, unextended Create skeleton and body / layer skin."""
    from genesis_bridge import role
    from motion import BASIS
    nodes = a.doc['nodes']
    ordered = a.doc['skins'][0]['joints']
    if len(ordered)!=24:
        return None
    parents = {c:i for i,n in enumerate(nodes) for c in n.get('children',[])}
    parent = [ordered.index(parents[n]) if parents.get(n) in ordered else -1 for n in ordered]
    matrices = np.asarray([a.world_matrix(n) for n in ordered])
    if any(p>=i for i,p in enumerate(parent)) or not np.allclose(matrices[:,:3,:3],np.eye(3)):
        return None
    points = matrices[:,:3,3] @ BASIS
    fit = dict(roles=np.array([role(nodes[n]['name']) for n in ordered]),
               parent=np.array(parent),world_cm=points*100.)
    attrs = [a.primitive(p['mesh'],p['primitive'])['attributes'] for p in pieces]
    at = prim['attributes']
    if any(not {'JOINTS_0','WEIGHTS_0'}.issubset(t) for t in attrs+[at]):
        return None
    J,W = [np.vstack([a.array(t[key]) for t in attrs]) for key in ('JOINTS_0','WEIGHTS_0')]
    j,w = [a.array(at[key]) for key in ('JOINTS_0','WEIGHTS_0')]
    if any(ids.max()>=len(ordered) or not np.allclose(weights.sum(1),1.,atol=1.e-5)
           for ids,weights in ((J,W),(j,w))):
        return None
    return fit,J,W,j,w


def _creator_straps(a, pieces, surface, prim, part, height):
    """Route a fitted Atelier tank past the arms without changing its binding."""
    from motion import skin
    v = part['position'].astype('f4').astype(float)
    if len(v)<300 or np.any(np.ptp(v,axis=0)>height*np.array([.30,.28,.42])):
        return None
    authored = _creator_skin(a,pieces,prim)
    if authored is None:
        return None
    fit,J,W,j,w = authored
    points = fit['world_cm']*.01
    x = (v[:,0]-points[0,0])/height
    z = (v[:,2]-points[0,2])/height
    strap = (abs(x)>.03)&(z>.81)
    if not strap.any() or z.min()<.42 or z.max()>.93:
        return None
    before = surface.project(v)[-1]
    probes = [(('top',)+k,mesh,p,r,m) for k,mesh,p,r,m in _probes(surface,J,W,fit,strap=True)
              if 'top' in k or 'strap' in k]
    _,raised,p,r,m = probes[0]
    initial = skin(v,p,j,w,r,m)
    contact = raised.project(initial)[-1]
    depth = -float(contact[strap].min())
    if depth < height*.001 or depth > height*.009:
        return None

    def ramp(value,lo,hi):
        t = np.clip((value-lo)/(hi-lo),0.,1.)
        return t*t*(3.-2.*t),6.*t*(1.-t)/(hi-lo)

    # Blend from the upper chest into the crest. The differential carries
    # authored normals, hard edges and tangent frames through the same move.
    side,dx = ramp(abs(x),.014,.050)
    up,dz = ramp(z,.79,.86)
    shift = min(.0125,2.*depth/height)
    trial = part.copy()
    q = v.copy()
    q[:,0] -= np.sign(x)*height*shift*side*up
    jac = np.tile(np.eye(3),(len(v),1,1))
    jac[:,0,0] -= shift*dx*up
    jac[:,0,2] -= np.sign(x)*shift*side*dz
    _move_layer(trial,q,jac)
    # Approach high reach through less constrained poses first. Re-project
    # after each pass because the nearest body triangle changes at the neck.
    for tests in (probes[1:],probes,probes):
        project = surface.project(trial['position'])
        result = _adjust(trial,project,tests,j,w,'top',height,compact=True)
        if result.get('review') or result['status'] not in ('Adjusted','Clear'):
            return None
    report = _seat_top(trial,surface,probes,j,w,height)
    if not report:
        return None
    if not _settle_creator_edges(trial,surface,probes,fit,J,W,j,w,height):
        return None
    target = trial['position']
    delta = np.linalg.norm(target-v,axis=1)
    if delta.max()>height*.023:
        return None
    after = surface.project(target)[-1]
    if after.min()<height*.00025 or np.median(after[strap])>=np.median(before[strap]):
        return None
    tri = a.array(prim['indices']).reshape(-1,3)

    def area(mesh):
        u,v,w = mesh[tri].transpose(1,0,2)
        return np.linalg.norm(np.cross(v-u,w-u),axis=1)

    def extreme(rest,pose):
        ratio = area(pose)/np.maximum(area(rest),1.e-12)
        return int(((ratio<.5)|(ratio>2.)).sum())

    lifted = skin(target,p,j,w,r,m)
    if extreme(target,lifted)>extreme(v,initial):
        return None
    ratio = area(target)/np.maximum(area(v),1.e-12)
    if np.quantile(ratio,.01)<.60 or np.quantile(ratio,.99)>1.5:
        return None
    lowest = min(mesh.project(skin(target,pts,j,w,rot,moved))[-1].min()
                 for _,mesh,pts,rot,moved in probes)
    if lowest<height*.00025:
        return None
    part.update(trial)
    report.update(rows=int((delta>1.e-6).sum()),peak_mm=round(float(delta.max())*1000,3),
                  minimum_rest_mm=round(float(after.min())*1000,3),
                  minimum_posed_mm=round(float(lowest)*1000,3),authored_weights=True)
    return report


def clear_creator_garments(a, pieces):
    """Clear supported Atelier layers. Retain the authored skeleton and all
    morphs. A close-fitting top may redistribute weight across its skin when
    the new shape and binding pass the motion and collision tests.
    """
    from motion import BASIS
    report = dict(adjusted=0,surfaces=[])
    tags = [(n['name'],n['mesh']) for n in a.doc['nodes'] if 'mesh' in n and
            n.get('name','').startswith('Atelier_')]
    if not tags:
        return report
    v = np.vstack([p['position'] for p in pieces])
    start = 0
    faces = []
    for p in pieces:
        faces.append(p['triangles']+start)
        start += len(p['position'])
    height = np.ptp(v[:,2])
    surface = Surface(v,np.vstack(faces))
    single_top = sum(garment_kind(dict(name=n)) in ('top','trim') for n,_ in tags)==1
    for name, mesh in tags:
        kind = garment_kind(dict(name=name))
        if kind not in ('top','bottom','shoe'):
            continue
        for prim in a.doc['meshes'][mesh]['primitives']:
            if prim.get('targets'):
                report['surfaces'].append(dict(name=name,status='Preserved authored morphs'))
                continue
            at = prim['attributes']
            pos = a.array(at['POSITION']).astype(float) @ BASIS
            part = dict(position=pos)
            if 'NORMAL' in at:
                part['normal'] = a.array(at['NORMAL']).astype(float) @ BASIS
            if 'TANGENT' in at:
                t = a.array(at['TANGENT']).astype(float)
                t[:,:3] = t[:,:3] @ BASIS
                part['TANGENT'] = t
            original = part.copy()
            project = surface.project(pos)
            item = _adjust(part,project,(),None,None,kind,height)
            if kind=='bottom' and 'indices' in prim and item['status'] in ('Adjusted','Clear'):
                authored = _creator_skin(a,pieces,prim)
                if authored is not None:
                    tri = a.array(prim['indices']).reshape(-1,3)
                    repair = _lower_motion(part,tri,kind,surface,height,*authored)
                    if repair:
                        item.update(status='Adjusted',motion_clearance=repair)
            if (single_top and kind=='top' and 'indices' in prim and
                    len(a.doc['meshes'][mesh]['primitives'])==1 and
                    item['status'] in ('Adjusted','Clear')):
                neutral = part['position']
                straps = (_creator_straps(a,pieces,surface,prim,part,height)
                           if name=='Atelier_Tops-801_main' else None)
                if straps:
                    item.update(status='Adjusted',strap_fit=straps)
                authored = _creator_skin(a,pieces,prim)
                if authored is not None and 'JOINTS_1' not in at:
                    from garment_motion import conform, creator_motion
                    authored[0]['creator_collar'] = []
                    authored[0]['creator_samples'] = creator_motion(a,authored[0]['creator_collar'])
                    tri = a.array(prim['indices']).reshape(-1,3).astype('i4')
                    result = conform(pos,neutral,part['position'],tri,surface,height,*authored,native=True)
                    if result:
                        target,jac,cj,cw,item = result
                        part = original
                        _move_layer(part,target,jac)
                        at['JOINTS_0'] = a.add_array(cj.astype('u2'),'VEC4')
                        at['WEIGHTS_0'] = a.add_array(cw.astype('f4'),'VEC4')
            item.update(name=name,inward_rows=int((project[-1]<0).sum()))
            report['surfaces'].append(item)
            if not part.get('garment_adjusted'):
                continue
            report['adjusted'] += 1
            at['POSITION'] = a.add_array((part['position'] @ BASIS.T).astype('f4'),'VEC3',True)
            if 'NORMAL' in at:
                at['NORMAL'] = a.add_array((part['normal'] @ BASIS.T).astype('f4'),'VEC3')
            if 'TANGENT' in at:
                t = part['TANGENT']
                t[:,:3] = t[:,:3] @ BASIS.T
                at['TANGENT'] = a.add_array(t.astype('f4'),'VEC4')
    return report


def refine_garments(parts, out, frame, clearance=False):
    """Update explicitly named layers from the final body skin.

    Unknown surfaces, fused meshes and unsupported shapes retain Studio's
    existing bindings. Clearance mode also tests separate lower garments in
    motion. Rest-geometry correction is opt-in and skips morphs.
    """
    from pathlib import Path
    out = Path(out)
    report = dict(status='No separate garments',transferred=0,surfaces=[])
    body = frame['main_primitives']
    selected = [(i, garment_kind(p)) for i,p in enumerate(parts) if i not in body and garment_kind(p)]
    if not selected or not body:
        return report
    height = float(frame['height_cm'])*.01
    verts, faces = [], []
    start = 0
    for i in body:
        p = parts[i]
        verts.append(p['position'])
        faces.append(p['triangles']+start)
        start += len(p['position'])
    v = np.vstack(verts)
    if not height > 0 or len(v) < 200 or np.ptp(v[:,2]) < height*.75 or not any(len(f) for f in faces):
        report['status'] = 'Review incomplete body'
        return report
    surface = Surface(v,np.vstack(faces))
    bindings = out/'bindings.npz'
    record = out/'surfaces.json'
    descriptions = json.loads(record.read_text(encoding='utf8'))
    with np.load(bindings) as data:
        data = dict(data)
    with np.load(out/'skin.npz') as fit:
        fit = {k:fit[k] for k in ('world_cm','roles','parent')}
    joints, weights = (np.vstack([data[f'p{i:02d}_'+key] for i in body]) for key in ('joints','weights'))
    probes = None
    single_top = sum(k in ('top','trim','sleeve') for _,k in selected)==1
    layers = []
    lowers = []
    lower_count = sum(k in ('bottom','shoe','skirt') for _,k in selected)
    for i,kind in selected:
        part = parts[i]
        tag = f'p{i:02d}_'
        pos = part['position']
        item = dict(name=part['name'], kind=kind, status='Keep original weights')
        report['surfaces'].append(item)
        if not len(pos):
            continue
        if kind=='skirt':
            item['reason'] = 'Review drape and leg motion'
            if clearance and not part.get('has_morphs'):
                lowers.append(dict(index=i,kind=kind,part=part,item=item,
                                   j=data[tag+'joints'],w=data[tag+'weights']))
            continue
        z = (pos[:,2]-v[:,2].min())/height
        low,high = dict(top=(.31,.94),bottom=(.015,.75),shoe=(-.10,.28),
                        sleeve=(.24,.93),trim=(.03,.91))[kind]
        if z.min()<low or z.max()>high:
            item['reason'] = 'Unexpected height'
            continue
        project = surface.project(pos)
        tri,bary,anchor,n,gap = project
        dist = np.linalg.norm(pos-anchor,axis=1)
        q = float(np.quantile(dist,.95))
        item['distance_p95_mm'] = round(q*1000,3)
        item['inward_rows'] = int((gap<0).sum())
        tolerance = .05 if kind=='shoe' else .024
        if q>tolerance*height or dist.max()>height*.09 or (gap < -.004*height).mean()>.10:
            item['reason'] = 'Loose, inverted or distant surface'
            continue
        if kind=='sleeve':
            from garment_layers import sleeve_transfer
            sleeve = sleeve_transfer(pos,surface,height,fit,joints,weights)
            if sleeve is None:
                item['reason'] = 'Ambiguous sleeve or missing arm surface'
                continue
            j,w = sleeve
        else:
            j,w = _transfer(joints,weights,tri,bary,len(fit['roles']))
        item['status'] = descriptions[i]['method'] = 'Body triangle transfer'
        if kind=='sleeve':
            item['status'] = descriptions[i]['method'] = 'Arm triangle transfer'
        if (kind=='sleeve' or (not single_top and kind in ('top','trim'))) and not part.get('has_morphs'):
            # Even when rest-shape fitting is disabled, the cut edge on
            # either side of a sewn sleeve must receive the same skin.
            layers.append(dict(index=i,kind=kind,original=part.copy(),j=j,w=w,item=item))
        if clearance and not part.get('has_morphs'):
            if probes is None:
                probes = list(_probes(surface,joints,weights,fit,strap=single_top))
            original = part.copy()
            smooth = _try_smoothing(part,project,probes,j,w,height,surface) if single_top and kind=='top' else None
            if smooth:
                j,w,item['clearance'] = smooth
                item['status'] = descriptions[i]['method'] = 'Smoothed body triangle transfer'
            else:
                item['clearance'] = _adjust(part,project,probes,j,w,kind,height)
                if kind=='shoe' and item['clearance']['status'] in ('Adjusted','Clear'):
                    repair = _lower_motion(part,part['triangles'],kind,surface,height,
                                           fit,joints,weights,j,w)
                    if repair:
                        item['clearance'].update(status='Adjusted',motion_clearance=repair)
            if single_top and kind=='top' and item['clearance']['status'] in ('Adjusted','Clear'):
                from garment_motion import conform
                neutral = dict(position=pos)
                _adjust(neutral,project,(),None,None,'top',height)
                result = conform(pos,neutral['position'],part['position'],part['triangles'],
                                 surface,height,fit,joints,weights,j,w)
                if result:
                    target,jac,j,w,item['clearance'] = result
                    _move_layer(original,target,jac)
                    part.update(original)
                    item['status'] = descriptions[i]['method'] = 'Motion-constrained skin transfer'
        elif clearance:
            item['clearance'] = dict(status='Preserved authored morphs')
        if (kind in ('bottom','shoe') and clearance and
                item['clearance']['status'] in ('Clear','Adjusted')):
            lowers.append(dict(index=i,kind=kind,part=part,item=item,j=j,w=w))
        data[tag+'joints'], data[tag+'weights'] = j,w
        report['transferred'] += 1
    if layers:
        from garment_layers import adjust_groups
        for i,original,j,w,method in adjust_groups(layers,surface,height,fit,joints,weights,clearance):
            parts[i].update(original)
            descriptions[i]['method'] = method
            data[f'p{i:02d}_joints'],data[f'p{i:02d}_weights'] = j,w
    if lowers and len(lowers)==lower_count:
        from garment_lower import fit_lower
        for row,j,w,proof in fit_lower(lowers,surface,height,fit,joints,weights) or ():
            i,item = row['index'],row['item']
            if row['kind']=='skirt':
                report['transferred'] += 1
                item.pop('reason',None)
            item['status'] = descriptions[i]['method'] = 'Motion-constrained lower garment'
            item.setdefault('clearance',dict(status='Clear'))['motion_fit'] = proof
            data[f'p{i:02d}_joints'],data[f'p{i:02d}_weights'] = j,w
    if report['transferred']:
        with NamedTemporaryFile(dir=out,suffix='.npz',delete=False) as temp:
            np.savez(temp,**data)
        os.replace(temp.name,bindings)
        record.write_text(json.dumps(descriptions,indent=2),encoding='utf8')
    report['status'] = 'Transferred' if report['transferred']==len(selected) else 'Review unsupported layers'
    return report
