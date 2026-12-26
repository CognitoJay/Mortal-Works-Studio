"""Measure the deltoid centre from continuous transverse sections on coarse sleeves."""
import numpy as np
from sections import contours

def sleeve_cap(g,sign):
    # A coarse sleeve can leave false gaps in a slab of vertices. Intersect
    # actual triangles instead. Discard the torso even if it touches the arm.
    if not hasattr(g,'_sleeve_sections'):
        g._sleeve_sections={}
        q=g.q
        sample=g.t[::max(1,len(g.t)//6000)]
        med=np.median(np.linalg.norm(q[sample[:,0]]-q[sample[:,1]],axis=1))
        if med>.0032:
            z=g.sz
            lo=z[g.t].min(1);hi=z[g.t].max(1)
            for u in np.arange(.562,.768,.006):
                rings=contours(q,g.t[(lo<u)&(hi>=u)],z,u)
                for s in [-1,1]:
                    valid=[a for a in rings if .093<a['center'][0]*s<.295 and
                           .024<a['span'][0]<.119 and .03<a['span'][1]<.14]
                    if not valid:continue
                    section=max(valid,key=lambda a:a['center'][0]*s)
                    g._sleeve_sections.setdefault(s,[]).append((section['center'],section['span']))
    found=g._sleeve_sections.get(sign,[])
    if len(found)<8:return
    rows=np.array(found)
    centers=rows[:,0]
    # Require a persistent shaft rather than a floating piece of trim.
    coherent=np.linalg.norm(np.diff(centers,axis=0),axis=1)<.029
    groups=np.split(rows,np.flatnonzero(~coherent)+1)
    shaft=max(groups,key=lambda a:len(a))
    if len(shaft)<7 or shaft[-1,0,2]<.611:return
    shaft=shaft[-14:]
    pts=shaft[:,0];radius=shaft[:,1,0]*.45
    x=sign*pts[:,0];z=pts[:,2]
    # Robust slope from nonlocal pairs suppresses sleeve cuffs and folds.
    a,b=np.triu_indices(len(z),3)
    slope=np.clip(np.median((x[b]-x[a])/(z[b]-z[a])),-.93,-.13)
    r=np.clip(np.median(radius[-7:]),.024,.047)
    middle=np.median(pts[-6:,1])*.77+.23*g.core_y
    q=g.q
    band=q[(sign*g.sx>.06)&(g.sz>.721)&(g.sz<.856)&(abs(q[:,1]-middle)<.061)]
    if len(band)<28:return
    outer=band[abs(band[:,2]-.777)<.012]
    if len(outer)<10:return
    surface=np.quantile(sign*outer[:,0],.965)
    axis=np.median(x+(.781-z)*slope)
    x0=np.clip(.74*(surface-.87*r)+.26*axis,.078,.14)
    near=band[abs(sign*band[:,0]-x0)<.012]
    if len(near)<7:return
    # Hair, bonnets and turned-up collars above an air gap are not shoulder caps.
    zcap=np.sort(near[:,2])
    gap=np.flatnonzero((np.diff(zcap)>.016)&(zcap[:-1]>.76))
    if len(gap):zcap=zcap[:gap[0]+1]
    z0=np.clip(np.quantile(zcap,.971)-.88*r,.746,.824)
    return np.array([sign*x0,middle,z0]),float(z[-1])
