"""Connected isolines on the unmodified triangle surface."""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

def contours(v, t, field, level):
    f=field[t]
    cut=t[(f.min(1)<level)&(f.max(1)>=level)]
    if not len(cut): return []
    pairs=cut[:,[[0,1],[1,2],[2,0]]]
    mask=(field[pairs[:,:,0]]<level)!=(field[pairs[:,:,1]]<level)
    edges,idx=np.unique(np.sort(pairs[mask],axis=1),axis=0,return_inverse=True)
    a,b=edges.T
    frac=(level-field[a])/(field[b]-field[a])
    p=v[a]+frac[:,None]*(v[b]-v[a])
    links=idx.reshape(-1,2)
    graph=coo_matrix((np.ones(len(links)),links.T),shape=(len(p),len(p)))
    count,groups=connected_components(graph,directed=False)
    out=[]
    for i in range(count):
        points=p[groups==i]
        if len(points)<3: continue
        lo,hi=points.min(0),points.max(0)
        out.append(dict(center=(lo+hi)/2,span=hi-lo,ids=np.unique(edges[groups==i]),points=points))
    return sorted(out,key=lambda c:c['center'][0])

if __name__=='__main__':
    from pathlib import Path
    for fn in Path('.').glob('*/geometry.npz'):
        g=np.load(fn); v=g['vertices_cm']; t=g['triangles']
        print(fn)
        for h in np.arange(.38,.93,.015):
            rows=contours(v,t,v[:,2],np.ptp(v[:,2])*h)
            print(round(h,3),[(r['center'][:2].round(1).tolist(),r['span'][:2].round(1).tolist()) for r in rows if r['center'][0]>-1])

