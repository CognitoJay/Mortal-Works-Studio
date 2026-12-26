"""Local area constraints for generated deformation fields.

Test the actual eye, expression and speech mixtures in addition to individual
sliders. A small position projection corrects nearly folded triangles at their
source. The base mesh, imported morphs and user animation remain immutable.
"""
import numpy as np
from numba import njit
from surface import welded,area_vectors,length
from solve import Field
from performance import library,composed

@njit(cache=True)
def project(pos,tri,normal,area,mobility,iterations):
    failures=0
    for run in range(iterations):
        count=0
        for ii in range(len(tri)):
            i=ii if run%2==0 else len(tri)-1-ii
            a,b,c=tri[i]
            dx=pos[b,0]-pos[a,0];dy=pos[b,1]-pos[a,1];dz=pos[b,2]-pos[a,2]
            ux=pos[c,0]-pos[a,0];uy=pos[c,1]-pos[a,1];uz=pos[c,2]-pos[a,2]
            nx=normal[i,0];ny=normal[i,1];nz=normal[i,2]
            signed=(dy*uz-dz*uy)*nx+(dz*ux-dx*uz)*ny+(dx*uy-dy*ux)*nz
            if signed>=.115*area[i]:continue
            if signed<0 and run==0:failures+=1
            bx=uy*nz-uz*ny;by=uz*nx-ux*nz;bz=ux*ny-uy*nx
            cx=ny*dz-nz*dy;cy=nz*dx-nx*dz;cz=nx*dy-ny*dx
            ax=-bx-cx;ay=-by-cy;az=-bz-cz
            wa=mobility[a];wb=mobility[b];wc=mobility[c]
            mass=wa*(ax*ax+ay*ay+az*az)+wb*(bx*bx+by*by+bz*bz)+wc*(cx*cx+cy*cy+cz*cz)
            if mass<1.e-13:continue
            scale=min(.96*(.16*area[i]-signed)/mass,.69/np.sqrt(mass))
            pos[a,0]+=scale*wa*ax;pos[a,1]+=scale*wa*ay;pos[a,2]+=scale*wa*az
            pos[b,0]+=scale*wb*bx;pos[b,1]+=scale*wb*by;pos[b,2]+=scale*wb*bz
            pos[c,0]+=scale*wc*cx;pos[c,1]+=scale*wc*cy;pos[c,2]+=scale*wc*cz
            count+=1
        if count==0:break
    return failures

def stabilize(fields,key,v,tri,axes,split=None):
    names=[k for k,refs in fields.items() if key in refs and isinstance(refs[key],Field)]
    if not names:return {}
    active=np.zeros(len(v),bool)
    for name in names:active[fields[name][key].rows]=True
    # Area corrections only affect the deforming one-ring. Retain copies on
    # texture seams as a group. Never merge the two sides of an opened mouth.
    mask=active[tri].any(1)
    rows,loc=np.unique(tri[mask],return_inverse=True)
    if len(rows)<3:return {}
    if len(rows)*len(names)>20000000:
        return dict(skipped='Excessive working set',active_rows=len(rows))
    local=loc.reshape(-1,3)
    weld_data=np.zeros((len(rows),4))
    weld_data[:,:3]=v[rows]
    if split is not None:weld_data[:,3]=np.isin(rows,split['lower_new'])
    first,indices=welded(weld_data,1.e-5)
    area=area_vectors(v[rows],local)
    mag=length(area);ids=np.flatnonzero(mag>1.e-7)
    t=indices[local[ids]].astype('i4')
    normal=area[ids]/mag[ids,None]
    area=mag[ids]
    base=v[rows[first]]
    can_move=np.ones(len(base))
    can_move[~active[rows[first]]]=0.
    if split is not None:
        rails=np.union1d(split['up'],split['below'])
        can_move[np.unique(indices[np.isin(rows,rails)])]=0.
    lut={k:i for i,k in enumerate(names)}
    inv=np.linalg.inv(axes)
    offsets=np.stack([(fields[name][key].at(rows[first])@inv).astype('f4') for name in names])
    # Use a small subset of adjacent rows for repeated projections. Downstream
    # motion and eye closures can conflict, so alternate between mixtures.
    cases=[];unique=set()
    def case(label,values):
        controls=tuple(sorted((lut[k],float(w)) for k,w in values.items() if k in lut and w>.0001))
        if controls and controls not in unique:
            cases.append((label,controls))
            unique.add(controls)
    for name in names:case(name,{name:1.})
    for label,val in library(names).items():case(label,composed(val))
    metrics={};largest=0.
    for iteration in range(9):
        changes=0
        for label,terms in cases:
            pos=base.copy()
            for i,w in terms:pos+=w*offsets[i]
            before=pos.copy()
            failures=project(pos,t,normal,area,can_move,22)
            if iteration==0 and failures:metrics[label]=int(failures)
            diff=pos-before
            rows_changed=np.flatnonzero((abs(diff)>1.e-6).any(1))
            if not len(rows_changed):continue
            changes+=len(rows_changed)
            # Existing rail positions stay exact, even for lip closure. Prefer
            # a specialist shape over changing the shared jaw in a vowel.
            cost=[.05 if names[i]=='jawOpen' and len(terms)>1 else 1. for i,w in terms]
            scale=sum(c*w*w for (i,w),c in zip(terms,cost))
            move=diff[rows_changed]
            norm=length(move);largest=max(largest,float(norm.max()))
            move*=np.minimum(1.,2.2/np.maximum(norm,1.e-9))[:,None]
            for (i,w),c in zip(terms,cost):
                offsets[i,rows_changed]+=move*(c*w/scale)
        if not changes:break
    for i,k in enumerate(names):
        source=fields[k][key]
        before=source.at(rows)
        updated=offsets[i][indices]@axes
        same=np.max(abs(before-updated),axis=1)<1.e-9*np.max(abs(axes))
        updated[same]=before[same]
        # Keep untouched disconnected rows, including material-boundary data.
        ext=~np.isin(source.rows,rows)
        if ext.any():
            orig=source.values[ext];all_rows=np.r_[rows,source.rows[ext]]
            order=np.argsort(all_rows)
            value=np.vstack((updated,orig))[order]
            fields[k][key]=Field(len(v),all_rows[order],value)
        else:fields[k][key]=Field(len(v),rows,updated)
    return dict(cases=len(cases),sample_rows=len(base),projected=metrics,largest_correction=round(largest,5))
