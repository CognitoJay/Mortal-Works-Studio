"""Frozen paired test settings and local shape/penetration diagnostics in centimeters."""
import numpy as np
from scipy.spatial import ConvexHull,cKDTree

GATES=dict(replay_mm=.001,neutral_reset='bit exact',elbow_wrist_mm=1.,walk_foot_delta_mm=5.,
           knee_foot_delta_mm=5.,reach_wrist_delta_mm=5.,finger_off_digit_mm=1.,
           finger_active_median_mm=3.,new_intersections=0,severe_area_ratio=.5,
           severe_triangle_allowance_over_control=0,normalised_weights_abs=1e-6,
           native_surface_readback_mm=.01)
def crosses(a,b):
    # Strictly interior segment/triangle crossing. Excludes contacts and coplanar overlap.
    hit=np.zeros(len(a),dtype=bool)
    for s,tr in [(a,b),(b,a)]:
        e1=tr[:,1]-tr[:,0];e2=tr[:,2]-tr[:,0]
        for i in range(3):
            d=s[:,(i+1)%3]-s[:,i]; q=s[:,i]-tr[:,0]
            h=np.cross(d,e2); det=np.einsum('ij,ij->i',e1,h); ok=np.abs(det)>1e-10
            inv=np.divide(1.,det,out=np.zeros_like(det),where=ok)
            def dot(x,y): return np.einsum('ij,ij->i',x,y)
            u=dot(q,h)*inv; r=np.cross(q,e1); v=dot(d,r)*inv; t=dot(e2,r)*inv
            eps=1e-7
            hit|=ok&(u>eps)&(v>eps)&(u+v<1-eps)&(t>eps)&(t<1-eps)
    return hit
def contacts(v,t):
    p=v[t]; mid=p.mean(1); radii=np.linalg.norm(p-mid[:,None],axis=2).max(1)
    pairs=cKDTree(mid).query_pairs(2*radii.max(),output_type='ndarray')
    i,j=pairs.T
    keep=(p[i].min(1)<=p[j].max(1)).all(1)&(p[j].min(1)<=p[i].max(1)).all(1)
    i,j=i[keep],j[keep]
    keep=~(t[i,:,None]==t[j,None,:]).any(axis=(1,2))
    i,j=i[keep],j[keep]
    hit=crosses(p[i],p[j])
    return set(zip(i[hit],j[hit]))
def shape(v,posed,t):
    def areas(p):
        q=p[t]; return np.linalg.norm(np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0]),axis=1)
    a=areas(v); b=areas(posed); r=b[a>1e-10]/a[a>1e-10]
    ids=np.unique(t)
    return dict(severe_triangles=int((r<GATES['severe_area_ratio']).sum()),area_ratio_p05=float(np.quantile(r,.05)),
                hull_volume_ratio=float(ConvexHull(posed[ids]).volume/ConvexHull(v[ids]).volume))

def masks(v,t,points,lookup):
    out={}
    for role,radius in [('forearm',6.5),('shin',7.),('upperarm',9.)]:
        for side in ('L','R'):
            center=points[lookup(role+'.'+side)]
            select=t[np.linalg.norm(v[t].mean(1)-center,axis=1)<radius]
            out[(role,side)]=(select,contacts(v,select))
    return out
