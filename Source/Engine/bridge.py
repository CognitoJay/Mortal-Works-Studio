import numpy as np
def split_bridge(v,tri,data,unit):
    """Separate the tiny closed ring between Her3's lip sheets. Clip each
    triangle on both sides and cover each opening with a recessed cap."""
    from sections import contours
    y=898.04
    near=np.flatnonzero(((abs(v[:,0])<5)&(abs(v[:,1]-y)<4)&(abs(v[:,2]-58)<5))[tri].all(1))
    rows,inv=np.unique(tri[near],return_inverse=True)
    pts,rev=np.unique(np.round(v[rows],5),axis=0,return_inverse=True)
    t=rev[inv.reshape(-1,3)]
    ring,=[c for c in contours(pts,t,pts[:,1],y) if max(c['span'])<3 and abs(c['center'][0])<1 and abs(c['center'][2]-58)<1]
    cut=near[np.isin(t,ring['ids']).all(1)&(pts[t,1].min(1)<y)&(pts[t,1].max(1)>y)]
    if not 12<=len(cut)<=45:raise ValueError('Unexpected local bridge')
    store={k:[] for k in data};extra=[];faces=[]
    def vertex(i,j,f,point):
        for k,d in data.items():
            row=d[i].copy() if k.startswith(('JOINTS','WEIGHTS')) else d[i]+f*(d[j]-d[i])
            if k=='POSITION':row=d[i]+(point-v[i])*unit
            if k in ('NORMAL','TANGENT'):row[:3]/=max(1e-8,np.linalg.norm(row[:3]))
            store[k].append(row)
        extra.append(point)
        return len(v)+len(extra)-1
    for sign in [-1,1]:
        cache={};border=[]
        for row in tri[cut]:
            poly=[]
            for i,j in zip(row,np.roll(row,-1)):
                if sign*(v[i,1]-y)>0:poly.append(i)
                if (v[i,1]-y)*(v[j,1]-y)<0:
                    u,b=sorted((i,j))
                    if (u,b) not in cache:
                        f=(y-v[u,1])/(v[b,1]-v[u,1])
                        pt=v[u]+f*(v[b]-v[u])
                        pt[1]+=sign*.006
                        cache[u,b]=vertex(u,b,f,pt)
                    poly.append(cache[u,b])
            for j in range(2,len(poly)):faces.append([poly[0],poly[j-1],poly[j]])
            border.extend((b,c) for b,c in zip(poly,poly[1:]+poly[:1]) if min(b,c)>=len(v))
        # Back of the crease, use the local material and texture coordinates.
        centre=ring['points'].mean(0);centre[1]+=sign*.034
        anchor=tri[cut[0],0]
        hub=vertex(anchor,anchor,0,centre)
        for i,j in border:faces.append([j,i,hub])
    for k,d in data.items():data[k]=np.vstack((d,np.array(store[k],d.dtype)))
    return np.vstack((v,extra)),np.vstack((np.delete(tri,cut,axis=0),np.asarray(faces,'i4'))),data,len(cut)


