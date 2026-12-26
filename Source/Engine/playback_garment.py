"""Adjust fitted top weights in a separate playback asset.

Select a small, diverse set of shoulder configurations from the actual takes.
The original character and body fit never change. Authored skins and fused
surfaces stay intact. Compare the candidate to the old weights in the same
poses before substituting any accessors.
"""
import json,hashlib
import numpy as np
from numba import njit
from scipy.spatial.transform import Rotation
import garment_fit as gf, garment_layers as gl, garment_motion as gm
from motion import fk, skin, BASIS

def meshes(actor,indices):
    data=[];idx=0
    for k in indices:
        for p in actor.doc['meshes'][k]['primitives']:
            attr=p['attributes']
            v=(actor.array(attr['POSITION'])@BASIS).astype('f8')
            j=actor.array(attr['JOINTS_0']).astype('i4')
            w=actor.array(attr['WEIGHTS_0']).astype('f8')
            t=actor.array(p['indices']).reshape(-1,3).astype('i4')+idx
            idx+=len(v)
            data.append((v,t,j,w))
    return [np.vstack(a) for a in zip(*data)]

def angles(actor,fit,limit=12):
    joints=actor.doc['skins'][0]['joints']
    names=list(fit['roles'])
    keep=np.array([i for i,n in enumerate(names) if n.startswith(('chest','neck','clavicle','shoulderSupport','upperarm','spine'))])
    aim=np.array([.55 if names[i].startswith('upperarm') else 1.45 if names[i].startswith('clavicle') else 1.0 for i in keep])
    samples=[]
    for clip in actor.doc['animations']:
        length=actor.doc['accessors'][clip['samplers'][0]['input']]['count']
        pick=np.arange(0,length,3) if limit else np.linspace(0,length-1,max(7,int(np.ceil(length/14)))).round().astype(int)
        m=np.broadcast_to(np.eye(3),(len(pick),len(names),3,3)).copy()
        for channel in clip['channels']:
            target=channel['target']
            if target['path']!='rotation':continue
            i=joints.index(target['node'])
            arr=actor.array(clip['samplers'][channel['sampler']]['output'])
            if len(arr)!=length:raise ValueError('Requires common sampling')
            m[:,i]=BASIS.T@Rotation.from_quat(arr[pick]).as_matrix()@BASIS
        samples.append(m)
    m=np.vstack(samples)
    if not limit:return m
    x=((m[:,keep]-np.eye(3))*aim[None,:,None,None]).reshape(len(m),-1)
    score=(x*x).sum(1)
    out=[]
    for _ in range(limit):
        i=int(np.argmax(score))
        if score[i]<.075:break
        out.append(m[i])
        score=np.minimum(score,np.sum((x-x[i])**2,axis=1))
    # Heavy forward reaches can fold a neck opening even though the arms
    # remain near the relaxed shoulder configuration. Probe extremes in the
    # collar and torso separately from whole-body pose coverage.
    for name,axes in [('neck',((0,1),(0,-1),(1,1),(1,-1))),('spine',((0,1),(0,-1)))]:
        idx=names.index(name)
        rot=Rotation.from_matrix(m[:,idx]).as_rotvec()
        for axis,sgn in axes:
            x1=sgn*rot[:,axis]
            i=np.argmin(abs(x1-np.quantile(x1,.998)))
            if score[i]<.035:continue
            out.append(m[i])
            score=np.minimum(score,np.sum((x-x[i])**2,axis=1))
    return out

class PlaybackPanel(gm.Panel):
    def configs(self):
        yield 'rest',np.broadcast_to(np.eye(3),(len(self.points),3,3)),self.points
        for i,pose in enumerate(self.fit['recorded']):
            yield 'play'+str(i),*fk(self.points,self.fit['parent'],pose)

def candidate(actor,fit,body,top,*,sigma=.006,count=22):
    bv,bt,bj,bw=meshes(actor,body)
    v,t,j,w=meshes(actor,[top])
    h=np.ptp(bv[:,2])
    surface=gf.Surface(bv,bt)
    n=len(fit['roles'])
    tri,bary,_,_,_=surface.project(v)
    J,W=gf._transfer(bj,bw,tri,bary,n)
    if sigma:J,W=gl.blur(v,J,W,h,sigma=sigma)
    # Collision constraints apply only to the material under the shirt.
    # Protect against hand collisions in the gesture solve, not by drawing
    # cloth vertices out to a moving hand.
    main=np.array([name in ('pelvis','spine','chest','neck') or name.startswith(('upperarm','shoulder','clavicle')) for name in fit['roles']])
    mask=main[bj[:,0]]
    surface=gf.Surface(bv,bt[mask[bt].all(1)])
    poses=angles(actor,fit,count)
    if len(poses)<3:return None
    panel=PlaybackPanel(v,v,v,t,surface,h,dict(fit,recorded=poses),bj,bw,J,W,False)
    J,W=gm.balance(panel,v,J,W,conditioned=True,playback=True)
    J,W=gm.balance(panel,v,J,W,conditioned=True,playback=True,residual=True,library=True)
    return panel,J,W,j,w

def quality(panel,j,w):
    from garment_contact import penetrates
    t=panel.tri
    n=gm.faces(panel.v,t)
    size=gm.norm(n)
    valid=size>1.e-12
    hits=bad=flipped=peak=0
    for label,mesh,r,m in panel.probes[1:]:
        p=skin(panel.v,panel.points,j,w,r,m)
        transformed=gm.faces(p,t)
        area=gm.norm(transformed)
        severe=valid&((area<.5*size)|(area>2.*size))
        M=np.einsum('nb,nbij->nij',w,r[j])[t].mean(1)
        pred=np.einsum('nij,nj->ni',gm.cofactor(M),n)
        flips=valid&(np.sum(pred*transformed,axis=1)<0.)
        hits+=int(penetrates(p,t,mesh))
        bad+=int(severe.sum())
        peak=max(peak,int(severe.sum()))
        flipped+=int(flips.sum())
    return dict(crossing_poses=hits,severe=bad,reversed=flipped,peak_severe=peak)

def refine(actor,fit,folder):
    """Only fitted, separately identified, single-primitive tank tops qualify."""
    if not {'neck','spine'}<=set(fit['roles']):return {}
    if not (folder/'surfaces.json').is_file() or not (folder/'fit.json').is_file():
        return {}
    surfaces=json.loads((folder/'surfaces.json').read_text(encoding='utf-8'))
    if not isinstance(surfaces,list) or not all(isinstance(r,dict) for r in surfaces):return {}
    body=[row['mesh'] for row in surfaces if row.get('method')=='Body correspondence']
    tops=[row for row in surfaces if row.get('method')=='Motion-constrained skin transfer']
    if not body or len(tops)!=1:return {}
    report=json.loads((folder/'fit.json').read_text(encoding='utf-8'))
    top=tops[0]
    label=top['name']
    row=next((r for r in report.get('garments',{}).get('surfaces',[]) if r.get('name')==label),{})
    if row.get('kind')!='top' or row.get('clearance',{}).get('status')!='Adjusted':return {}
    with (folder/'Body.glb').open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=report.get('body_sha256'):return {}
    idx=top['mesh']
    meshes=actor.doc['meshes']
    if any(not isinstance(i,int) or i<0 or i>=len(meshes) for i in body+[idx]):return {}
    if len(body)!=len(set(body)) or idx in body or any(len(meshes[i]['primitives'])!=1 for i in body+[idx]):return {}
    prim=meshes[idx]['primitives'][0]
    if 'targets' in prim or actor.doc['accessors'][prim['attributes']['POSITION']]['count']>90000:return {}
    print('  Testing the top against sampled gestures. The saved fit is unchanged.',flush=True)
    result=candidate(actor,fit,body,idx)
    if result is None:return {}
    panel,J,W,j,w=result
    if J.shape!=j.shape or W.shape!=w.shape or np.any(J<0) or np.any(J>=len(fit['roles'])):return {}
    if not np.isfinite(W).all() or W.min()<0 or np.max(abs(W.sum(1)-1))>1.e-5:return {}
    before=quality(panel,j,w)
    after=quality(panel,J,W)
    active=after['crossing_poses']<before['crossing_poses'] and after['reversed']<=before['reversed'] and after['severe']<=before['severe'] and after['peak_severe']<=before['peak_severe']

    # A good aggregate can still conceal a local fold between the first
    # sample poses. Rank residuals only if the initial panel shows strain.
    extra={}
    if active and (after['severe'] or after['reversed']) and len(panel.probes)>=20:
        aJ=J.astype('i4')
        aW=W.astype('f4').astype(float)
        additions=extra_poses(actor,fit,panel,aJ,aW)
        if additions:
            poses=additions+panel.fit['recorded']
            extended=PlaybackPanel(panel.v,panel.v,panel.v,panel.tri,panel.surface,panel.h,
                                   dict(fit,recorded=poses),panel.J,panel.W,aJ,aW,False)
            previous=quality(extended,aJ,aW)
            k,l=gm.balance(extended,panel.v,aJ,aW,conditioned=True,playback=True,residual=True,library=True)
            if (np.isfinite(l).all() and l.min()>=0 and np.max(abs(l.sum(1)-1.))<=1.e-5
                    and k.min()>=0 and k.max()<len(fit['roles'])):
                proposal=quality(extended,k,l)
                primary=quality(panel,k,l)
                accept=(all(proposal[t]<=previous[t] for t in previous)
                        and all(primary[t]<=after[t] for t in after)
                        and proposal!=previous)
                extra=dict(samples=len(poses),applied=accept,before=previous,after=proposal)
                if accept:J,W,after=k,l,primary
    if active:
        joint_index=actor.add_array(J.astype('u2'),'VEC4')
        weight_index=actor.add_array(W.astype('f4'),'VEC4')
        prim['attributes'].update(JOINTS_0=joint_index,WEIGHTS_0=weight_index)
    print('  '+('Adjusted playback weights for ' if active else 'Kept original weights for ')+label,flush=True)
    return dict(applied=active,surface=label,samples=len(panel.probes)-1,before=before,after=after,extended=extra)

@njit(cache=True)
def trace_risk(q,indices,weights,points,frames,tri,ref,top,bary,bnorm):
    # Deform only the upper layer and its body anchors. All 4 influences
    # of the selected rows are retained, including the seam duplicates.
    result=np.zeros((len(frames),4))
    count=len(top)
    out=q.copy()
    for f in range(len(frames)):
        R,m=frames[f,:,:,:3],frames[f,:,:,3]
        for i in range(len(q)):
            for k in range(3):
                out[i,k]=0.
            for b in range(4):
                w=weights[i,b]
                if w<1.e-8:continue
                j=indices[i,b]
                x=q[i,0]-points[j,0];y=q[i,1]-points[j,1];z=q[i,2]-points[j,2]
                for k in range(3):
                    out[i,k]+=w*(R[j,k,0]*x+R[j,k,1]*y+R[j,k,2]*z+m[j,k])
        for i in range(len(tri)):
            a,b,c=tri[i]
            dx=out[b,0]-out[a,0];dy=out[b,1]-out[a,1];dz=out[b,2]-out[a,2]
            ex=out[c,0]-out[a,0];ey=out[c,1]-out[a,1];ez=out[c,2]-out[a,2]
            x=dy*ez-dz*ey;y=dz*ex-dx*ez;z=dx*ey-dy*ex
            ratio=(x*x+y*y+z*z)/ref[i]
            if ratio<.30:result[f,0]+=1.
            if ratio>3.6:result[f,1]+=1.
        # Normal-distance estimate for early ranking only. The actual
        # triangle contact test still decides whether a change is accepted.
        for i in range(count):
            gap=0.
            for k in range(3):
                normal=0.
                for b in range(4):
                    w=weights[i,b]
                    if w<1.e-8:continue
                    j=indices[i,b]
                    normal+=w*(R[j,k,0]*bnorm[i,0]+R[j,k,1]*bnorm[i,1]+R[j,k,2]*bnorm[i,2])
                dif=out[i,k]
                for b in range(3):
                    dif-=bary[i,b]*out[top[i,b],k]
                gap+=dif*normal
            if gap<.0004:
                result[f,2]+=1.
                result[f,3]+=max(0.,.0004-gap)
    return result

def extra_poses(actor,fit,panel,J,W,limit=16):
    v,t=panel.v,panel.tri
    surface=panel.surface
    # Sample frequently enough to locate both isolated impacts and
    # sustained bends without storing an array of full meshes.
    mats=angles(actor,fit,0)
    frames=[]
    for rot in mats:
        r,m=fk(panel.points,fit['parent'],rot)
        frames.append(np.concatenate((r,m[:,:,None]),axis=2))
    frames=np.array(frames)
    _,ids,back=np.unique(v,axis=0,return_index=True,return_inverse=True)
    tri=back[t]
    q=v[ids]
    size=gm.norm(gm.faces(q,tri))
    mask=(size>1.e-12)&(np.max(W[ids][tri,1],axis=1)>1.e-6)
    # Subsample the moving triangles for ranking. Verify all triangles later.
    active=np.flatnonzero(mask)
    if not len(active):return []
    sel=active[::max(1,(len(active)+38999)//39000)]
    tri=tri[sel]
    points=np.unique(tri)
    patch=q[points]
    a,bary,_,normal,_=surface.project(patch)
    keep,top=np.unique(a,return_inverse=True)
    x=np.vstack([patch,surface.vertices[keep]])
    j=np.vstack([J[ids[points]],panel.J[keep]]).astype('i4')
    w=np.vstack([W[ids[points]],panel.W[keep]]).astype(float)
    scores=trace_risk(x,j,w,panel.points,frames,np.searchsorted(points,tri),size[sel]**2,
                      top.reshape(-1,3)+len(points),bary,normal)
    roles=fit['roles'].tolist()
    joints=[i for i,n in enumerate(roles) if n.startswith(('neck','chest','spine','clavicle','upperarm','shoulderSupport'))]
    vec=mats[:,joints].reshape(len(mats),-1)
    chosen=[]
    for k in range(limit):
        axis=k%4
        i=int(np.argmax(scores[:,axis]))
        if scores[i,axis]<=0:continue
        chosen.append(mats[i])
        scores[np.sum((vec-vec[i])**2,axis=1)<.31]=0.
    return chosen
