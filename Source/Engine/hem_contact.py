"""Limit self-contact where a single sheet bridges the thighs.

Find locally overlapping triangles in several joint configurations, excluding
contacts present on the source. Use these pairs as short-range elastic links.
The solver changes only mass among the existing bone slots. The links do
not join garment layers or require extra bones at playback.
"""
import numpy as np
from scipy.spatial import cKDTree
from garment_contact import overlaps
from pose_strain import pack,solve


def contact_search(q,t,center,poses,j,w):
    mid=q[t].mean(1)
    keep=(abs(mid[:,0]-center)<.047)&(mid[:,2]>.194)&(mid[:,2]<.431)
    if not keep.any():return
    ids,back=np.unique(t[keep].ravel(),return_inverse=True)
    tri=back.reshape(-1,3)
    p=q[ids]
    labels=np.zeros(len(ids),dtype='i4')
    base=overlaps(p,tri,labels)
    # Avoid large ambiguous scans on layered or nonmanifold geometry.
    if len(base)>96:return
    side=(mid[keep,0]>center)
    rest=set(map(tuple,base))
    idx=np.flatnonzero(keep)
    def observe(j,w):
        rows=[]
        js,ws=j[ids],w[ids]
        for r,d in poses:
            v=np.einsum('nj,njk->nk',ws,np.einsum('nbkj,nj->nbk',r[js],p)+d[js])
            pairs=overlaps(v,tri,labels)
            if len(pairs)>280:return None
            if not len(pairs):continue
            pairs=pairs[side[pairs[:,0]]!=side[pairs[:,1]]]
            fresh=[row for row in pairs if tuple(row) not in rest]
            if len(fresh):rows.append(idx[np.asarray(fresh)])
        return np.vstack(rows) if rows else np.empty((0,2),dtype=int)
    rows=observe(j,w)
    if rows is None or not len(rows):return
    affected=np.unique(rows,axis=0)
    offset=mid[affected[:,0]]-mid[affected[:,1]]
    near=np.linalg.norm(offset,axis=1)<.041
    if np.mean(near)<.85:return
    return affected[near],len(rows),observe


def attempt(q,t,j,w,poses,rows,amp):
    hits,other=t[rows[:,0]],t[rows[:,1]]
    ij=np.stack((np.repeat(hits,3,1).ravel(),np.tile(other,(1,3)).ravel()),axis=1)
    pairs=np.unique(np.sort(ij,axis=1),axis=0)
    dist=cKDTree(q[np.unique(pairs)]).query(q)[0]
    free=(dist<.032)&(q[:,2]>.158)&(q[:,2]<.502)&(w[:,1]>0.)
    a,b=pairs.T
    cost=amp*np.minimum(1.,.011/np.maximum(1.e-8,np.linalg.norm(q[a]-q[b],axis=1)))**2
    col=np.where(w>0.,j,j[:,0:1])
    pin=1.+28.*(dist/.032)**2
    result=solve(q,t,col,w,poses,free,scale=.115,pin=pin,keep=.016,steps=76,guard=3,
                 goal=.455,strength=12.,ties=(a,b,cost))
    keys=j.copy()
    keys[free]=col[free]
    pack(keys,result,free)
    return keys,result


def guide(pts,names,parent,clips):
    from pose_fit import _world,_stance
    samples=[clips[label][1][2] for label in ('Stride','Knees','Body check') if label in clips]
    if 'Walk' in clips:samples.extend(clips['Walk'][1][::3])
    samples.extend(_stance(names,pts,side) for side in (0,1,-1))
    return [_world(pts,parent,m) for m in samples]

def refine(q,t,names,pts,parent,clips,j,w):
    # Limit work to shells that share material across the midline.
    # Use this local pass on sparse shells. The dense deformation path
    # retains more local detail than a proximity link can represent.
    if len(q)>66000:return 0
    x=q[:,0]-pts[0,0]
    if not np.any((abs(x)<.018)&(q[:,2]>.194)&(q[:,2]<.42)):return 0
    poses=guide(pts,names,parent,clips)
    result=contact_search(q,t,pts[0,0],poses,j,w)
    if result is None:return 0
    pairs,count,observe=result
    best=count
    better=None
    for amp in (.04,3.):
        keys,weights=attempt(q,t,j,w,poses,pairs,amp)
        after=observe(keys,weights)
        if after is None or len(after)>=best:continue
        # Reject small gains. The firmer links are only used for panels
        # with many additional contacts after the softer correction.
        if len(after)>.52*count:continue
        best=len(after)
        better=keys,weights
        if best<.32*count:break
    if better is None:return 0
    j[:],w[:]=better
    gain=count-best
    # For short hems, check every frame of the walk.
    if np.min(q[t[pairs],2])>.31 and 'Walk' in clips:
        from pose_fit import _world
        dense=[_world(pts,parent,m) for m in clips['Walk'][1]]
        gain+=short_seam(q,t,pts[0,0],dense+poses[-3:],j,w)
    return gain

def short_seam(q,t,center,poses,j,w):
    # A narrow folded hem may only collide between the sampled extremes
    # of opposite steps. Re-test the inner seam with the whole stride.
    mid=q[t].mean(1)
    sub=np.flatnonzero((np.abs(mid[:,0]-center)<.046)&(mid[:,2]>.316)&(mid[:,2]<.413))
    short=t[sub]
    if not len(short):return 0
    result=contact_search(q,short,center,poses,j,w)
    if result is None:return 0
    pairs,count,observe=result
    best=count
    better=None
    for amp in (.04,.22,.80):
        keys,weights=attempt(q,t,j,w,poses,sub[pairs],amp)
        after=observe(keys,weights)
        if after is None or len(after)>=best or len(after)>.43*count:continue
        best=len(after)
        better=keys,weights
        if best==0:break
    if better is None:return 0
    j[:],w[:]=better
    return count-best
