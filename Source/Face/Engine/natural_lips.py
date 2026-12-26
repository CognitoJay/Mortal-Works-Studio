"""Recognize opposing folded lip surfaces before proposing a cut.

A head without a jaw key can already have an aperture under a closed lip.
The visible dark line can lie on the underside of the upper lip. Cutting
that line a second time leaves a flap in front of the original mouth.
"""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from surface import welded,edges

def existing(v,tri,s,f):
    mx,my,w=f['mouth']
    curve=np.array(f['curve'])
    region=(abs(v[:,0]-mx)<w)&(abs(v[:,1]-my)<17)&(v[:,2]>f['nose'][2]-46.)
    ids=np.flatnonzero(region)
    if len(ids)<36:return
    x,y,z=v[ids].T
    height=y-np.interp(x,curve[:,0],curve[:,1])
    gap=s.sample(x,y)-z
    local=tri[region[tri].all(1)]
    if not len(local):return
    e=edges(np.searchsorted(ids,local))
    active=(abs(height)<9.1)&(gap<9.4)&(gap>-5.)
    if active.sum()<36:return
    # Drop the corners from the connectivity test. Try a narrower crop
    # only if the two sides first join underneath a commissure.
    for span in (.94,.82,.69):
        keep=active&(abs(x-mx)<w*span)
        subset=np.flatnonzero(keep)
        if len(subset)<28:return
        pairs=e[keep[e].all(1)]
        if not len(pairs):continue
        first,inv=welded(v[ids[subset]],1.e-5)
        u=inv[np.searchsorted(subset,pairs)]
        net=coo_matrix((np.ones(len(u),'u1'),u.T),shape=(len(first),)*2)
        n,groups=connected_components(net,directed=False)
        if n<2:continue
        groups=groups[inv]
        roles=[]
        for sign in [1.,-1.]:
            external=(gap[subset]<.58)&(sign*height[subset]>1.75)&(sign*height[subset]<7.5)
            use=groups[external]
            if len(use)<5:break
            role=int(np.argmax(np.bincount(use)))
            rows=subset[groups==role]
            if np.ptp(x[rows])<1.43*w*span or (use==role).mean()<.7:break
            roles.append(rows)
        if len(roles)!=2 or roles[0][0]==roles[1][0]:continue
        upper,lower=[ids[q[abs(height[q])<3.15]] for q in roles]
        if min(len(upper),len(lower))<7:continue
        distances,match=cKDTree(v[upper]).query(v[lower])
        contacts=np.flatnonzero(distances<.155)
        if len(contacts)<7:continue
        # Only match a nearly closed pair. A large gap needs a different
        # motion, and a zero-width UV seam is not an anatomical aperture.
        step=max(.58,w*.056)
        key=np.rint((v[lower[contacts],0]-mx)/step).astype(int)
        chosen=[];seen=set()
        for station in np.unique(key):
            rows=contacts[key==station]
            score=v[lower[rows],2]-.55*distances[rows]
            for k in rows[np.argsort(-score)]:
                other=upper[match[k]]
                if other not in seen:
                    chosen.append((other,lower[k]));seen.add(other)
                    break
        if len(chosen)<7:continue
        up,down=np.array(chosen).T
        run=v[down,0]
        width=np.ptp(run)
        if (width<1.29*w or min(mx-run[0],run[-1]-mx)<.56*w or
            np.max(np.diff(run))>w*.355 or np.min(np.diff(v[up,0]))<-.04):continue
        # Protect an existing UV chart seam from being mistaken for two
        # lips. A folded lip has visible inner returns behind both margins.
        turnover=[]
        for component in roles:
            near=(abs(x[component]-mx)<w*.62)&(abs(height[component])<3.1)
            turnover.append(np.count_nonzero(near&(gap[component]>1.28)))
        if min(turnover)<3:continue
        from mouth import jaw_support
        gap0=np.linalg.norm(v[up]-v[down],axis=1)
        down[[0,-1]]=up[[0,-1]]
        plan=dict(v=v,tri=tri,up=up,below=down,lower_new=ids[roles[1]],preserve_surface=True,
                  source_a=np.array([],int),source_b=np.array([],int),ratio=np.empty((0,1)),
                  meta=dict(route='Existing folded lips',original_rows=len(v),added_rows=0,stations=len(up),
                            maximum_contact_error=float(np.max(gap0)),opening='Original opposing lip surfaces'))
        try:return jaw_support(v,tri,f,plan)
        except ValueError:continue
