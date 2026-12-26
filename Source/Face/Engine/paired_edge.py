"""Recognize a closed split when the lower lip was appended as a separate edge.

Each position must reappear on a *used* opposing skin row. Require the full
paired edge path, including both shared corners, before using this route.
"""
import numpy as np
from surface import welded

def existing(v,t,f):
    cx,cy,h=f['mouth']
    outer=(abs(v[:,0]-cx)<h*1.39)&(abs(v[:,1]-cy)<7.)&(v[:,2]>f['nose'][2]-34.)
    if not outer[-1]:return
    ids=np.flatnonzero(outer)
    first,w=welded(v[ids],1.e-5)
    prev=ids[first[w]]
    end=len(v)
    for i in range(len(ids)-1,-1,-1):
        if ids[i]!=end-1 or prev[i]==ids[i] or len(v)-end>850:break
        end-=1
    if len(v)-end<9 or len(v)-end>850:return
    local=t[outer[t].all(1)]
    if not len(local):return
    use=np.unique(local)
    label=np.full(len(v),-1,int);label[ids]=w
    low={label[i]:i for i in use if i>=end}
    high={label[i]:i for i in use if i<end}
    if len(low)<9 or not set(low)<=set(high):return
    row=np.array(list(low.values()))
    if np.ptp(v[row,0])<1.12*h:return
    e=local[:,[[0,1],[1,2],[2,0]]].reshape(-1,2)
    edges=e[(e>=end).any(1)]
    raw=label[edges]
    pairs=np.unique(np.sort(raw,axis=1),axis=0)
    orig=label[e[(e<end).all(1)]]
    lookup=set(map(tuple,np.sort(orig,axis=1)))
    links={}
    for i,j in pairs:
        if i==j or (i,j) not in lookup:continue
        links.setdefault(i,set()).add(j)
        links.setdefault(j,set()).add(i)
    ends=[k for k,n in links.items() if len(n)==1]
    if len(ends)!=2 or set(links)-set(low)!=set(ends) or not set(low)<=set(links):return
    if any(len(n)>2 for n in links.values()):return
    left,right=sorted(ends,key=lambda i:v[high[i],0])
    path=[left]
    while path[-1]!=right:
        rest=links[path[-1]]-set(path)
        if len(rest)!=1:return
        path.append(next(iter(rest)))
    if len(path)!=len(links):return
    up=np.array([high[i] for i in path])
    bottom=np.array([low.get(i,high[i]) for i in path])
    x=v[up,0]
    if x[0]>cx-h*.51 or x[-1]<cx+h*.51 or np.sum(abs(np.diff(x)))>1.47*np.ptp(x):return
    from mouth import jaw_support
    choice=dict(v=v,tri=t,up=up,below=bottom,preserve_surface=True,lower_new=np.arange(end,len(v)),
                source_a=np.array([],int),source_b=np.array([],int),ratio=np.empty((0,1)),
                meta=dict(route='Original paired lip edge',original_rows=len(v),added_rows=0,stations=len(up),
                          opening='Separate upper and lower lip edges'))
    try:return jaw_support(v,t,f,choice)
    except ValueError:return
