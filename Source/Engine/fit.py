"""Geometry-only humanoid fitting for standing A-pose meshes with separated arms."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra,connected_components
from scipy.spatial.distance import cdist
from scipy.optimize import linear_sum_assignment
from sections import contours

DIGITS=('index','middle','ring','pinky')
def write(path,data):
    path.write_text(json.dumps(data,indent=2,allow_nan=False),encoding='utf-8')

class Fit:
    def __init__(self,v,t,overrides):
        self.v,self.t,self.overrides=v,t,overrides
        self.base=v[:,2].min()
        self.height=np.ptp(v[:,2])
        self.rows={}
        self.guides={}
        self.issues={}
        self.digit_samples={}
        self.slices={}
        self.hand_frame={}
        # Cache each triangle's vertical range to avoid full mesh gathers per slice.
        levels=v[t,2]
        self.zlo=levels.min(1)
        self.zhi=levels.max(1)
    def slice(self,h):
        if h not in self.slices:
            z=self.base+self.height*h
            self.slices[h]=contours(self.v,self.t[(self.zlo<=z)&(self.zhi>=z)],self.v[:,2],z)
        return self.slices[h]
    def axial(self,h):
        return max(self.slice(h),key=lambda c:np.prod(c['span'][:2]))
    def limb(self,h,sign,arm):
        rows=[c for c in self.slice(h) if sign*c['center'][0]>self.height*(.09 if arm else .012)]
        if not rows: raise ValueError(f'Needs Marker: limb section {h}')
        return max(rows,key=lambda c:sign*c['center'][0]) if arm else min(rows,key=lambda c:abs(c['center'][0]-.06*sign*self.height))
    def add(self,name,parent,point):
        p=np.array(point,float)
        override=self.overrides.get(name)
        if override is not None:
            p=np.asarray(override,float)
            if p.shape!=(3,) or not np.isfinite(p).all(): raise ValueError(f'Invalid locked marker {name}')
        parent_p=self.rows[parent] if parent else np.zeros(3)
        self.rows[name]=p
        self.guides[name]=dict(parent=parent,side=name.split('.')[-1] if '.' in name else 'center',
              source='manual' if override is not None else 'surface section / anthropometric prior',
              requested_world_cm=p.tolist(),applied_world_cm=p.tolist(),
              requested_local_cm=(p-parent_p).tolist(),applied_local_cm=(p-parent_p).tolist(),
              locked=override is not None,residual_cm=0.0)
    def fit(self):
        for name,parent,h in [('pelvis',None,.51),('spine','pelvis',.61),('chest','spine',.705),('neck','chest',.839),('head','neck',.875)]:
            self.add(name,parent,self.axial(h)['center'])
        for side,sign in [('L',1),('R',-1)]:
            def add(n,parent,p):
                self.add(n+'.'+side,parent if parent in ('chest','pelvis') else parent+'.'+side,p)
            hip=self.limb(.42,sign,False)['center'].copy()
            hip[0]*=.85
            hip[2]=self.rows['pelvis'][2]+.012*self.height
            add('thigh','pelvis',hip)
            add('shin','thigh',self.limb(.275,sign,False)['center'])
            ankle=self.limb(.052,sign,False)
            ankle_p=ankle['center'].copy()
            ankle_p[1]+=.12*ankle['span'][1]
            add('foot','shin',ankle_p)
            sole=self.limb(.026,sign,False)
            ball=sole['center'].copy()
            ball[1]-=.28*sole['span'][1]
            add('toe','foot',ball)
            # Find the last independently enclosed upper-arm section. Sample
            # the shoulder cap above it to accommodate different torso lengths.
            arm_sections=[r for h in np.arange(.65,.826,.004) for r in self.slice(h)
                          if sign*r['center'][0]>.072*self.height and .021*self.height<r['span'][0]<.105*self.height]
            if not arm_sections: raise ValueError('Needs Marker: shoulder section '+side)
            cap=arm_sections[-1]
            p=cap['center'].copy()
            p[0]-=sign*.30*cap['span'][0]
            nearby=self.v[(np.abs(self.v[:,0]-p[0])<.009*self.height)&(np.abs(self.v[:,1]-p[1])<.035*self.height)]
            if len(nearby)<4: raise ValueError('Needs Marker: shoulder cap '+side)
            p[2]=np.quantile(nearby[:,2],.98)-.64*cap['span'][0]
            torso=self.axial(.768)
            prior=torso['center'].copy()
            prior[0]+=sign*.377*torso['span'][0]
            prior[1]+=.134*torso['span'][1]
            prior[2]-=.038*cap['span'][0]
            # Use the cap correction when the measured height falls outside
            # the local joint's uncertainty band. This handles long torsos.
            if abs(p[2]-prior[2])<=.024*self.height:
                p=prior
                # A bulkier deltoid puts the joint center deeper beneath its
                # visible cap. Bound both offsets by local rather than global size.
                cap_excess=np.clip(cap['span'][0]-.066*self.height,-.12*cap['span'][0],.12*cap['span'][0])
                p[0]-=sign*.17*cap_excess
                p[2]-=.20*cap_excess
            clav=p.copy()
            clav[0]*=.24
            add('clavicle','chest',clav)
            add('upperarm','clavicle',p)
            wrist=min([self.limb(h,sign,True) for h in np.arange(.515,.537,.002)],key=lambda c:np.prod(c['span'][:2]))
            # Locate the hand fan in the actual pose. A palm facing front has
            # digits spread in X, so depth alone cannot order them.
            fan=None
            for level in np.arange(.54,.38,-.0015):
                sections=[c for c in self.slice(level) if sign*c['center'][0]>.14*self.height and
                          .005*self.height<max(c['span'][:2])<.019*self.height]
                if len(sections)==4:
                    fan=np.ptp([c['center'][:2] for c in sections],axis=0)
                    break
            transverse=fan is not None and fan[0]>1.6*fan[1]
            self.hand_frame[side]=transverse
            if transverse:
                # Find the narrow wrist above the metacarpals, before the thumb web.
                options=[self.limb(h,sign,True) for h in np.arange(level+.046,level+.104,.002)]
                wrist=min(options,key=lambda c:np.prod(c['span'][:2]))
            hand=wrist['center'].copy()
            hand[0]-=sign*.12*wrist['span'][0]
            hand[2]-=.11*wrist['span'][0]
            # A broad wrist masks the visible crease farther along the forearm.
            # Bound the thickness correction to a fraction of the measured section.
            crease=np.clip(.032*self.height-wrist['span'][0],-.16*wrist['span'][0],.16*wrist['span'][0])
            hand[1:]+=1.95*crease
            if transverse:
                hand=wrist['center'].copy()
                crease=0.
            elbow_height=((p[2]+.58*(hand[2]-p[2]))-self.base)/self.height
            elbow=self.limb(elbow_height,sign,True)
            ep=elbow['center'].copy()
            ep[0]+=sign*.053*elbow['span'][0]
            ep[1]+=.031*elbow['span'][1]
            ep[2]+=.75*crease+.025*elbow['span'][1]
            add('forearm','upperarm',ep)
            add('hand','forearm',hand)
            self.fingers(side,sign)
        unknown=set(self.overrides)-self.rows.keys()
        if unknown: raise ValueError(f'Unknown override roles {sorted(unknown)}')
        self.symmetry={}
        for left in [n for n in self.rows if n.endswith('.L')]:
            right=left[:-1]+'R'
            if right not in self.rows: continue
            reflection=np.array([-1.,1.,1.])
            difference=np.linalg.norm(self.rows[left]-self.rows[right]*reflection)
            applied=difference<=self.height*.0045 and left not in self.overrides and right not in self.overrides
            self.symmetry[left[:-2]]=dict(reflected_offset_cm=float(difference),paired=bool(applied))
            if applied:
                left_point=(self.rows[left]+self.rows[right]*reflection)*.5
                self.rows[left]=left_point; self.rows[right]=left_point*reflection
        for n,p in self.rows.items():
            guide=self.guides[n]; parent=guide['parent']
            guide['applied_world_cm']=p.tolist()
            guide['applied_local_cm']=(p-(self.rows[parent] if parent else 0)).tolist()
            guide['residual_cm']=float(np.linalg.norm(p-guide['requested_world_cm']))
    def fingers(self,side,sign):
        # Sweep down the distal arm. Four narrow side-by-side contours identify
        # the long fingers. The separately branching anterior digit is the thumb.
        transverse=self.hand_frame[side]
        levels=np.arange(.595 if transverse else .548,.382,-.0015)
        bands=[]
        for h in levels:
            bands.append([r for r in self.slice(h) if sign*r['center'][0]>.14*self.height
                          and max(r['span'][:2])<.023*self.height])
        five=[i for i,b in enumerate(bands) if len(b)==5]
        pivot=five[len(five)//2] if five else next((i for i,b in enumerate(bands) if len(b)==4 and all(r['span'][0]>.006*self.height for r in b)),None)
        if pivot is None:
            self.issues['digits.'+side]='Needs Marker: four separate long-finger contours unavailable'
            return
        paths={name:[r] for name,r in zip(('thumb',*DIGITS) if five else DIGITS,sorted(bands[pivot],key=lambda r:-sign*r['center'][0] if transverse else r['center'][1]))}
        def follow(paths,indices,reverse=False):
            active=list(paths)
            for k in indices:
                if not active or not bands[k]: break
                slot=0 if reverse else -1
                cost=cdist([paths[n][slot]['center'] for n in active],[r['center'] for r in bands[k]])
                rows,cols=linear_sum_assignment(cost)
                nxt=[]
                for i,j in zip(rows,cols):
                    if cost[i,j]>.009*self.height: continue
                    n=active[i]; r=bands[k][j]
                    if reverse: paths[n].insert(0,r)
                    else: paths[n].append(r)
                    nxt.append(n)
                active=nxt
        follow(paths,range(pivot+1,len(bands)))
        follow(paths,range(pivot-1,-1,-1),True)
        # The thumb can end above the first complete four-finger section.
        base=paths['index'][0]['center']
        thumb=[r for band in bands[:pivot] for r in band if r['center'][1]<base[1]-.001*self.height
               and sign*(r['center'][0]-base[0])<-.012*self.height]
        if transverse and 'thumb' not in paths:
            # Isolated branch between the wrist and knuckles, separated
            # by a gap in the narrow sections from the index shaft.
            first=paths['index'][0]['center'][2]
            candidates=[]
            for band in bands[:pivot]:
                if len(band)!=1:continue
                r=band[0]; c=r['center']
                if first+.009*self.height<c[2]<self.rows['hand.'+side][2] and sign*(c[0]-base[0])>-.006*self.height and c[1]<base[1]:
                    candidates.append(r)
            thumb=candidates if len(candidates)>=4 and np.max(np.linalg.norm(np.diff([r['center'] for r in candidates],axis=0),axis=1))<.008*self.height else []
        if 'thumb' not in paths:
            if thumb: paths['thumb']=sorted(thumb,key=lambda r:-r['center'][2])
            else: self.issues['thumb.'+side]='Needs Marker: no separate thumb path'
        for digit,rows in paths.items():
            if len(rows)<4:
                self.issues[digit+'.'+side]='Needs Marker: too few shaft sections'
                continue
            points=np.array([r['center'] for r in rows])
            length=np.linalg.norm(np.diff(points,axis=0),axis=1)
            s=np.r_[0,np.cumsum(length)]
            palm=self.rows['hand.'+side]
            base=points[0]+(.67 if digit=='thumb' else .185)*(palm-points[0])
            if transverse and digit=='thumb':
                base=points[0]+.38*(palm-points[0])
            points=np.vstack([base,points])
            s=np.r_[0,np.linalg.norm(base-points[1])+s]
            parent='hand.'+side
            for i,f in enumerate([0,.37,.68] if digit=='thumb' else [0,.47,.75]):
                role=f'{digit}{i+1}.{side}'
                self.add(role,parent,[np.interp(f*s[-1],s,points[:,j]) for j in range(3)])
                parent=role
            self.digit_samples[digit+'.'+side]=dict(tip=points[-1],ids=np.unique(np.concatenate([r['ids'] for r in rows[1:]])))
    def bind(self):
        v,t=self.v,self.t
        edge=np.unique(np.sort(np.vstack([t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]]),axis=1),axis=0)
        length=np.linalg.norm(v[edge[:,0]]-v[edge[:,1]],axis=1)
        graph=coo_matrix((length,edge.T),shape=(len(v),len(v))).tocsr()
        graph=graph+graph.T
        names=list(self.rows)
        leads={'pelvis':'spine','chest':'neck','hand':'middle1'}
        distances=[]
        priors=[]
        for n in names:
            start=self.rows[n]
            role,_,side=n.partition('.')
            kids=[k for k in names if self.guides[k]['parent']==n]
            end=None
            if kids:
                child=next((k for k in kids if k.split('.')[0]==leads.get(role)),kids[0])
                end=self.rows[child]
            elif role.endswith('3'): end=self.digit_samples[role[:-1]+'.'+side]['tip']
            elif role=='head': end=start+[0,0,self.height*.11]
            elif role=='toe': end=start+[0,-.038*self.height,-.012*self.height]
            if end is None: end=start+[0,0,-self.height*.01]
            direction=end-start
            if np.linalg.norm(direction)<1e-5: raise ValueError(f'Needs Marker: collapsed segment {n}')
            u=np.clip((v-start)@direction/(direction@direction),.08,.90)
            dist=np.linalg.norm(v-start-u[:,None]*direction,axis=1)
            priors.append(dist)
        priors=np.array(priors)
        winner=np.argmin(priors,axis=0)
        for i,n in enumerate(names):
            domain=winner==i
            if n.split('.')[0][-1:].isdigit():
                k=n[:-3]+n[-2:]
                shaft=self.digit_samples[k]['ids']
                # Keep topological sources on this digit wherever shaft rows exist.
                rivals=np.concatenate([d['ids'] for dn,d in self.digit_samples.items() if dn!=k])
                domain[rivals]=False
            seeds=np.where(domain)[0]
            if not len(seeds):
                self.issues[n]='Needs Marker: no skin support'
                distances.append(np.full(len(v),np.inf)); continue
            geodesic=dijkstra(graph,indices=seeds,min_only=True,directed=False)
            distances.append(np.hypot(priors[i],geodesic))
        dist=np.array(distances).T
        del distances,priors,winner
        # A small Euclidean gap at the waist can put an upper-arm seed on the
        # ribcage. Use the actual arm/torso split in the surface to gate distances.
        # The transition widens near the armpit and stays hard at the lower torso.
        for side,sign in [('L',1),('R',-1)]:
            levels=np.arange(.65,.83,.005)
            separate=[h for h in levels if any(sign*r['center'][0]>.072*self.height
                      and r['span'][0]<.105*self.height for r in self.slice(h))]
            if not separate:
                self.issues['upperarm.'+side]='Needs Marker: no distinct upper-arm cross section'
                continue
            top=max(separate)
            cutoff=self.base+(top-.025)*self.height
            sub=np.flatnonzero(v[:,2]<cutoff)
            _,group=connected_components(graph[sub][:,sub],directed=False)
            elbow=self.rows['forearm.'+side]
            chosen=group[np.argmin(np.linalg.norm(v[sub]-elbow,axis=1))]
            inside=sub[group==chosen]
            outside=sub[group!=chosen]
            if np.ptp(v[inside,0])>.35*self.height:
                self.issues['upperarm.'+side]='Needs Prep: arm and torso share an unresolved bridge'
                continue
            arm_cols=[i for i,n in enumerate(names) if n.endswith('.'+side) and n.split('.')[0]
                      not in ('clavicle','thigh','shin','foot','toe')]
            other_cols=[i for i in range(len(names)) if i not in arm_cols]
            da=dijkstra(graph,indices=inside,directed=False,min_only=True)
            db=dijkstra(graph,indices=outside,directed=False,min_only=True)
            # Limit contamination in the entire connected component, including
            # above the armpit, where neither side has a safe hard edge.
            dist[:,arm_cols]=np.hypot(dist[:,arm_cols],1.3*da[:,None])
            corridor=np.zeros(len(v))
            eligible=np.isfinite(da)&np.isfinite(db)
            corridor[eligible]=np.maximum(db[eligible]-da[eligible],0)
            dist[:,other_cols]=np.hypot(dist[:,other_cols],corridor[:,None])
            dist[np.ix_(outside,arm_cols)]=np.inf
            dist[np.ix_(inside,other_cols)]=np.inf
            # Arm and torso are separated on the cut, but the torso also includes
            # the opposite arm. Its own pass admits that arm to its own full set.
        order=np.argsort(dist,axis=1,kind='stable')[:,:4]
        d=np.take_along_axis(dist,order,axis=1)
        if not np.isfinite(d[:,0]).all(): raise ValueError('Unowned detached component')
        w=(np.maximum(d[:,0:1],.001*self.height)/np.maximum(d,.001*self.height))**5
        w[w<.005]=0
        # Average along actual surface edges near bending joints before capping
        # the influences. A disconnected hand never shares a smoothing edge.
        w/=w.sum(1,keepdims=True)
        dense=np.zeros((len(v),len(names)))
        np.put_along_axis(dense,order,w,axis=1)
        smooth=graph.copy()
        smooth.data=1/np.maximum(smooth.data,.001*self.height)
        smooth=smooth.multiply(1/np.maximum(np.asarray(smooth.sum(1)),1e-15)).tocsr()
        band=np.zeros(len(v),dtype=bool)
        for side in ('L','R'):
            for role,radius in [('upperarm',.12),('forearm',.07),('shin',.08),('thigh',.13)]:
                band|=np.linalg.norm(v-self.rows[role+'.'+side],axis=1)<radius*self.height
        for _ in range(8):
            dense[band]=.4*dense[band]+.6*(smooth[band]@dense)
        # Relax the deltoid-to-chest transition on the skin surface while the
        # lower torso and distal arm remain boundary conditions.
        for side in ('L','R'):
            clav,arm,chest=[names.index(k) for k in ('clavicle.'+side,'upperarm.'+side,'chest')]
            center=self.rows['upperarm.'+side]
            region=(np.linalg.norm(v-center,axis=1)<.105*self.height)&(v[:,2]>self.base+.677*self.height)
            fixed=dense[:,clav]+dense[:,chest]
            total=fixed+dense[:,arm]
            share=np.divide(dense[:,arm],total,out=np.zeros_like(total),where=total>1e-8)
            op=smooth[region]
            for _ in range(64):
                share[region]=.28*share[region]+.72*(op@share)
            gain=total[region]*(1-share[region])
            ratio=np.divide(dense[region,clav],fixed[region],out=np.ones_like(gain),where=fixed[region]>1e-8)
            dense[region,arm]=total[region]-gain
            dense[region,clav]=gain*ratio
            dense[region,chest]=gain*(1-ratio)
        # Use a gradual through-joint transition measured along the limb's
        # bisector. Steep gradients on the inner crease fold at deep flexion.
        for side,sign in [('L',1),('R',-1)]:
            for a,b,c in [('upperarm','forearm','hand'),('thigh','shin','foot')]:
                upper,hinge,lower=(self.rows[role+'.'+side] for role in (a,b,c))
                proximal=hinge-upper; distal=lower-hinge
                axis=proximal/np.linalg.norm(proximal)+distal/np.linalg.norm(distal)
                axis/=np.linalg.norm(axis)
                section=self.limb((hinge[2]-self.base)/self.height,sign,b=='forearm')
                radius=.5*np.sqrt(np.prod(section['span'][:2]))
                s=(v-hinge)@axis
                rad=np.linalg.norm((v-hinge)-s[:,None]*axis,axis=1)
                lo,hi=names.index(a+'.'+side),names.index(b+'.'+side)
                mass=dense[:,lo]+dense[:,hi]
                blend=np.clip((3*radius-abs(s))/radius,0,1)*np.clip(2.4-rad/radius,0,1)
                # The outer skin stretches at flexion and can retain its
                # original volume. Spread the transition into the inner fold.
                inner=np.array([0.,-1. if b=='forearm' else 1.,0.])
                inner-=axis*(inner@axis)
                inside=np.clip((v-hinge)@(inner/np.linalg.norm(inner))/radius,-1.,1.)
                blend*=np.clip(.88+.30*inside,0,1)
                portion=np.clip(.5+s/((4.2+2.2*inside)*radius),0,1)
                portion=portion*portion*(3-2*portion)
                dense[:,hi]=dense[:,hi]*(1-blend)+mass*portion*blend
                dense[:,lo]=mass-dense[:,hi]
        order=np.argsort(-dense,axis=1,kind='stable')[:,:4]
        w=np.take_along_axis(dense,order,axis=1)
        # Confident distal shaft contours belong exclusively to that finger.
        for dg,sample in self.digit_samples.items():
            digit,side=dg.split('.')
            bones=[names.index(f'{digit}{j}.{side}') for j in range(1,4)]
            ids=sample['ids']
            idx=np.argsort(dist[np.ix_(ids,bones)],axis=1)
            nearest=np.array(bones)[idx]
            d=dist[ids[:,None],nearest]
            order[ids,:3]=nearest
            order[ids,3]=nearest[:,0]
            w[ids,:3]=(np.maximum(d[:,0:1],.001*self.height)/np.maximum(d,.001*self.height))**5
            w[ids,3]=0
        w/=w.sum(axis=1,keepdims=True)
        # The palm spans the five metacarpals. A single hand segment aimed at
        # the middle finger leaves its outer edge nearest to a proximal phalanx.
        # Fade each digit at its own knuckle plane and return the removed mass
        # to the hand. Use the actual connected shaft for lateral ownership.
        dense.fill(0.)
        np.add.at(dense,(np.arange(len(v))[:,None],order),w)
        for side in ('L','R'):
            hand=names.index('hand.'+side)
            digits=[dg for dg in (*DIGITS,'thumb') if dg+'.'+side in self.digit_samples]
            proximity=[]
            for dg in digits:
                ids=self.digit_samples[dg+'.'+side]['ids']
                proximity.append(dijkstra(graph,indices=ids,directed=False,min_only=True))
            for ii,dg in enumerate(digits):
                first=self.rows[dg+'1.'+side]
                direction=self.rows[dg+'2.'+side]-first
                along=(v-first)@direction/(direction@direction)
                gate=np.clip((along+.04)/.38,0.,1.)
                if dg=='thumb':
                    # Cap the proximal halo by surface distance to the observed
                    # shaft. Euclidean closeness also picks up the thenar palm.
                    gate*=np.clip(1-proximity[ii]/(.016*self.height),0.,1.)
                if len(digits)>1:
                    other=np.min([g for n,g in enumerate(proximity) if n!=ii],axis=0)
                    supported=np.isfinite(other)&np.isfinite(proximity[ii])
                    lateral=np.zeros(len(v))
                    lateral[supported]=np.clip(.15+(other[supported]-proximity[ii][supported])/(.009*self.height),0.,1.)
                    gate*=lateral
                gate=gate*gate*(3-2*gate)
                ids=[names.index(dg+str(k)+'.'+side) for k in (1,2,3)]
                mass=dense[:,ids].sum(1)
                dense[:,ids]*=gate[:,None]
                dense[:,hand]+=mass*(1-gate)
        # A half-angle support bind splits a 90-degree linear blend into two
        # 45-degree arcs. It preserves the joint center and reduces volume loss.
        for side in ('L','R'):
            for parent,child,helper in [('upperarm','forearm','elbowSupport'),('thigh','shin','kneeSupport'),('clavicle','upperarm','shoulderSupport')]:
                high=names.index(parent+'.'+side);low=names.index(child+'.'+side)
                shared=np.minimum(dense[:,high],dense[:,low])
                dense[:,high]-=shared;dense[:,low]-=shared
                dense=np.column_stack([dense,2*shared])
                self.add(helper+'.'+side,parent+'.'+side,self.rows[child+'.'+side])
                self.guides[helper+'.'+side]['source']='derived half-angle bend support'
                if child=='shin':
                    half=dense.shape[1]-1
                    for fraction,neighbor in [('kneeQuarterSupport',high),('kneeThreeQuarterSupport',low)]:
                        shared=np.minimum(dense[:,half],dense[:,neighbor])
                        dense[:,half]-=shared
                        dense[:,neighbor]-=shared
                        dense=np.column_stack([dense,2*shared])
                        self.add(fraction+'.'+side,parent+'.'+side,self.rows[child+'.'+side])
                        self.guides[fraction+'.'+side]['source']='derived subdivided bend support'
        order=np.argsort(-dense,axis=1,kind='stable')[:,:4]
        w=np.take_along_axis(dense,order,axis=1)
        w/=w.sum(1,keepdims=True)
        # Preserve total influence in engines that store UNORM16 weight rows.
        scaled=w*65535
        whole=np.floor(scaled).astype(np.int32)
        remainder=65535-whole.sum(1)
        rank=np.argsort(whole-scaled,axis=1,kind='stable')
        for i in range(4):
            rows=np.flatnonzero(remainder>i)
            whole[rows,rank[rows,i]]+=1
        # Some readers normalize the Float32 sum a second time before truncating
        # it to UNORM16. Keep the rounded integer total and its float sum exact.
        best=whole.copy()
        unresolved=np.flatnonzero((best/65535.).astype('f4').sum(1)!=1)
        for step in range(1,513):
            for column in (1,2,3):
                for shift in (step,-step):
                    bad=unresolved
                    if not len(bad): break
                    alt=whole[bad].copy()
                    alt[:,0]+=shift; alt[:,column]-=shift
                    valid=(whole[bad,column]>0)&(alt>=0).all(1)&((alt/65535.).astype('f4').sum(1)==1)
                    best[bad[valid]]=alt[valid]
                    unresolved=bad[~valid]
            if not len(unresolved): break
        return order.astype(np.uint16),(best/65535.).astype(np.float32)

def run(geometry,output,overrides=None):
    output.mkdir(exist_ok=True,parents=True)
    with np.load(geometry,allow_pickle=False) as g:
        v,t=g['vertices_cm'],g['triangles']
    center=float((v[:,0].min()+v[:,0].max())/2)
    offset=np.array([center,0.,0.])
    fit=Fit(v-offset,t,{k:np.asarray(p)-offset for k,p in (overrides or {}).items()})
    fit.fit()
    j,w=fit.bind()
    names=list(fit.rows)
    owners={k:v['ids'].tolist() for k,v in fit.digit_samples.items()}
    for role,guide in fit.guides.items():
        for field in ['requested_world_cm','applied_world_cm']:
            guide[field]=(np.asarray(guide[field])+offset).tolist()
        if guide['parent'] is None:
            guide['requested_local_cm']=guide['requested_world_cm']
            guide['applied_local_cm']=guide['applied_world_cm']
    write(output/'landmarks.json',dict(version=1,frame='source world cm',symmetry_plane_x_cm=center,
          symmetry=fit.symmetry,roles=fit.guides,issues=fit.issues))
    write(output/'digit-owners.json',owners)
    with geometry.open('rb') as stream: identity=hashlib.file_digest(stream,'sha256').hexdigest()
    parents=[names.index(p) if p else -1 for p in [fit.guides[k]['parent'] for k in names]]
    np.savez_compressed(output/'skin.npz',geometry_sha256=identity,roles=names,parent=parents,world_cm=np.array(list(fit.rows.values()))+offset,
                        joints=j,weights=w)
    print(output,len(names),'joints',len(j),'rows',fit.issues)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('geometry',type=Path); ap.add_argument('output',type=Path); ap.add_argument('--locks',type=Path)
    args=ap.parse_args()
    run(args.geometry,args.output,json.loads(args.locks.read_text()) if args.locks else None)
