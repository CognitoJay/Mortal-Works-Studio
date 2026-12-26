"""R04 guide fitting on an upright Y-up glTF rest mesh. Solver space uses Blender axes.
Coordinates normalized by measured stature for detection, world centimetres for editable guides.
"""
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components,dijkstra
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import linear_sum_assignment
from fit import Fit,DIGITS
from sections import contours

def length(x):
    return np.linalg.norm(x,axis=-1)
def unit(x):
    return x/max(np.linalg.norm(x),1e-10)
def smooth(x):
    a=np.clip(x,0,1)
    return a*a*(3-2*a)
def graph_mesh(v,t):
    e=np.vstack((t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]))
    a,b=e.T
    edge=coo_matrix((np.ones(len(e),dtype='f4'),(a,b)),shape=(len(v),len(v))).tocsr()
    edge=(edge+edge.T).tocsr()
    row,col=edge.nonzero()
    edge.data=np.maximum(length(v[row]-v[col]).astype('f4'),1e-9)
    return edge

def weld(v,t):
    # Join frozen UV duplicates for graph operations. Original rendering rows never merge.
    scaled=np.rint((v-v.min(0))*((2**20-1)/max(np.ptp(v,axis=0)))).astype(np.int64)
    key=(scaled[:,0]<<40)+(scaled[:,1]<<20)+scaled[:,2]
    _,ix,inv=np.unique(key,return_index=True,return_inverse=True)
    inv=inv.ravel().astype('i4')
    tri=inv[t]
    keep=(tri[:,0]!=tri[:,1])&(tri[:,0]!=tri[:,2])&(tri[:,1]!=tri[:,2])
    return v[ix],tri[keep],inv

def geometry(parts):
    # Clothing and hair must not displace bony landmarks on a layered character.
    from surfaces import external_skin
    def relevance(p):
        n=p['name'].lower()
        if not external_skin(p):return False
        if any(t in n for t in ['belt','skirt','braid','sleeve','tunic','chain','tooling','jewel','cloak','mantle','boot','bracer','collar']):return False
        return True
    selected=[i for i,p in enumerate(parts) if relevance(p)]
    if len(parts)==1:selected=[0]
    if len(selected)>1:
        from garment_fit import garment_kind
        # A dense hair or garment layer can overwhelm the torso and arm
        # sections. Only remove layers when there is a full body beneath.
        core=[i for i in selected if 'groom' not in parts[i]['name'].lower()
              and not garment_kind(parts[i])]
        if core:
            span=max(np.ptp(parts[i]['position'][:,2]) for i in selected)
            if any(np.ptp(parts[i]['position'][:,2])>.72*span for i in core):
                selected=core
    explicit=[i for i in selected if ('body' in parts[i]['name'].lower() or 'head' in parts[i]['name'].lower())]
    if explicit and any('body' in parts[i]['name'].lower() and np.ptp(parts[i]['position'][:,2])>.64*max(np.ptp(p['position'][:,2]) for p in parts) for i in explicit):
        selected=explicit
    if not selected:raise ValueError('No identifiable main surface. Review mesh names.')
    scale=max(np.ptp(parts[i]['position'][:,2]) for i in selected)
    selected=[i for i in selected if np.ptp(parts[i]['position'][:,2])>scale*.17 or 'head' in parts[i]['name'].lower()]
    verts=[];faces=[];offsets={};count=0
    for i in selected:
        p=parts[i];pos=p['position']*100.
        offsets[i]=(count,count+len(pos));count+=len(pos)
        verts.append(pos);faces.append(p['triangles']+offsets[i][0])
    v,t,inv=weld(np.vstack(verts),np.vstack(faces))
    return v,t,{i:inv[l:r] for i,(l,r) in offsets.items()}

def group_intervals(q,sep=.013):
    if len(q)<3:return []
    x=q[:,0];idx=x.argsort()
    return [q[k] for k in np.split(idx,np.flatnonzero(np.diff(x[idx])>sep)+1) if len(k)>=3]

def shaft_curves(p,graph,field,maximum,wrist,axis):
    """Follow connected distal surfaces when noisy isolines split a shaft.

    Descend from each fingertip to the first web. Multiple boundary loops
    on the same distal component describe one finger, not extra branches.
    Merged components stay ineligible all the way back into the palm.
    """
    paths=[]
    seeds=[]
    merged=set()
    i,j=graph.nonzero()
    valid=(field[i]>field[j])&(field[j]>=0)
    i,j=i[valid],j[valid]
    labels=np.full(len(p),-1,dtype='i4')
    for h in np.arange(min(.208,maximum-.0006),.031,-.00135):
        rows=np.flatnonzero(field>=h)
        if not len(rows):continue
        _,labels[rows]=connected_components(graph[rows,:][:,rows],directed=False)
        cut=(field[i]>=h)&(field[j]<h)
        a,b=i[cut],j[cut]
        crossing=p[a]+((field[a]-h)/(field[a]-field[b]))[:,None]*(p[b]-p[a])
        owners=labels[seeds]
        for k in np.flatnonzero(np.bincount(labels[rows])>=6):
            roots=np.flatnonzero(owners==k)
            # Ignore transient dents on the same surface that last only
            # a few levels. Genuine shafts persist up to the web.
            mature=[r for r in roots if len(paths[r])>=7]
            if len(mature)>1 or any(r in merged for r in roots):
                merged.update(roots)
                continue
            boundary=labels[a]==k
            if boundary.sum()<4:continue
            pts=crossing[boundary]
            lo,hi=np.quantile(pts,[.015,.985],axis=0)
            center=(lo+hi)*.5
            if max(hi-lo)>.025 or length(center-wrist)>.151 or (center-wrist)@axis<.001:continue
            if not len(roots):
                ids=rows[labels[rows]==k]
                seeds.append(ids[field[ids].argmax()])
                paths.append([])
                r=len(paths)-1
            else:
                r=max(roots,key=lambda u:len(paths[u]))
                if length(paths[r][-1]['center']-center)>.006:continue
            paths[r].append(dict(center=center,span=hi-lo,h=h,ids=np.unique(np.r_[a[boundary],b[boundary]])))
    return paths

class Guides(Fit):
    def __init__(self,v,t,overrides=None):
        super().__init__(v,t,overrides or {})
        # Use the central axis of the neck and torso. Uneven sleeves should not move the spine.
        h=self.height
        if not 1e-5<h<1e7:raise ValueError('Cannot resolve stature')
        self.origin=np.array([(v[:,0].min()+v[:,0].max())*.5,0.,self.base])
        q=(v-self.origin)/h
        centers=[]
        for z in (.615,.67,.71,.845,.886,.938):
            cut=q[(abs(q[:,2]-z)<.004)&(abs(q[:,0])<.14)]
            groups=group_intervals(cut,.018)
            if groups:
                band=min(groups,key=lambda p:abs(p[:,0].min()+p[:,0].max()))
                centers.append(np.mean(np.quantile(band[:,0],[.01,.99])))
        if centers:self.origin[0]+=np.clip(np.median(centers),-.006,.006)*h
        self.q=(self.v-self.origin)/h
        self.arms={};self.legs={};self.hand_notes={};self.notes={};self.support={}
        self.sx=self.q[:,0];self.sz=self.q[:,2]
        self.order=np.argsort(self.sz)
        self.szh=self.sz[self.order]
        self.arm_bounds={};self.islands={};self.lateral=set()
    def band(self,z,width=.005):
        a,b=self.szh.searchsorted([z-width,z+width]);return self.q[self.order[a:b]]
    @staticmethod
    def bbox(p,trim=.015):
        return np.quantile(p,[trim,1-trim],axis=0)
    def center(self,z,limit):
        p=self.band(z,.006)
        p=p[abs(p[:,0])<limit]
        if not len(p):raise ValueError('Cannot locate the torso at %.2f of the height'%z)
        center=self.bbox(p,.04).mean(0)
        center[2]=z
        center[0]=np.clip(center[0],-.008,.008)
        return center
    def record(self,name,parent,q,reason):
        self.add(name,parent,self.origin+q*self.height)
        if name not in self.overrides:self.guides[name]['source']=reason
        return (self.rows[name]-self.origin)/self.height
    def normalized(self,name):
        return (self.rows[name]-self.origin)/self.height
    def axials(self):
        if np.ptp(self.sx)<.205 or np.ptp(self.sx)>1.33 or np.ptp(self.q[:,1])>.68:
            raise ValueError('Expected upright humanoid geometry facing +Z, with no backdrop')
        # Estimate the head pivot at the skull base behind the lower jaw.
        neck=self.center(.842,.046)
        skull=self.center(.915,.052)
        pelvis=self.center(.516,.085)
        torso=self.center(.685,.084)
        self.core_y=torso[1]
        pelvis[1]+=.003
        self.record('pelvis',None,pelvis,'central hip section')
        for k,parent,z in [('spine','pelvis',.603),('chest','spine',.706)]:
            p=self.center(z,.075);p[1]+=.005
            self.record(k,parent,p,'central trunk section')
        neck[1]=.56*neck[1]+.44*skull[1]+.001
        self.record('neck','chest',neck,'neck section')
        head=skull.copy();head[2]=.876;head[1]+=.003
        self.record('head','neck',head,'skull base')
    def arm_sections(self,sgn):
        # Intersect the full resolution surface. Bright trim or an isolated button
        # cannot qualify as an upper arm simply because it is farthest from centre.
        cuts=[]
        for z in np.arange(.425,.822,.005):
            band=self.band(z,.0045)
            if len(band)<6:band=self.band(z,.009)
            g=group_intervals(band,.0125)
            lateral=[]
            for p in g:
                lo,hi=self.bbox(p,.01);mid=(lo+hi)/2
                if .084<sgn*mid[0]<.54 and .006<hi[0]-lo[0]<.127 and .006<hi[1]-lo[1]<.144:
                    lateral.append((mid,hi-lo))
            if lateral:
                a,b=max(lateral,key=lambda item:sgn*item[0][0])
                a[2]=z
                cuts.append((a,b))
        return cuts
    def arm_island(self,sign):
        # Separate the forearm from a cape even if the cape is wider than the hips.
        q=self.q
        for height in [.689,.634,.59]:
            rows=np.flatnonzero((sign*q[:,0]>.073)&(q[:,2]<height)&(q[:,2]>.292))
            compact=np.full(len(q),-1,'i4');compact[rows]=np.arange(len(rows))
            tri=self.t[compact[self.t[:,0]]>=0]
            tri=compact[tri];tri=tri[np.min(tri,axis=1)>=0]
            if len(tri)<50:continue
            net=graph_mesh(q[rows],tri)
            n,cl=connected_components(net,directed=False)
            if n>65 and len(rows)<30000 and np.bincount(cl).max()<.42*len(rows):
                # Fragmented UV islands on a reduced mesh. Use proximity only for
                # arm membership, never to create fingers or alter render vertices.
                e=cKDTree(q[rows]).query_pairs(.0048,output_type='ndarray')
                if len(e):
                    link=coo_matrix((np.ones(len(e),'f4'),e.T),shape=net.shape).tocsr()
                    n,cl=connected_components(net+link+link.T,directed=False)
                    self.notes['patches']='Fragmented source surfaces. Check wrists and clothing seams.'
            candidates=[]
            for k in np.argsort(-np.bincount(cl))[:15]:
                idx=rows[cl==k]
                if len(idx)<80:continue
                p=q[idx]
                lo,hi=p.min(0),p.max(0)
                if lo[2]<.315 or lo[2]>min(.547,height-.075) or hi[2]<height-.038:continue
                outer=(sign*p[:,0]).max()
                if outer<.143 or hi[1]-lo[1]>.195:continue
                candidates.append((outer-.25*(hi[1]-lo[1]),idx,height))
            if candidates:return max(candidates,key=lambda a:a[0])[1:]
        return np.zeros(0,dtype='i4'),0.
    def lateral_arm(self,side,sign):
        """Trace a high open T stance across the body instead of down the sleeve."""
        v=self.q
        x=v[:,0]*sign
        high=(v[:,2]>.56)&(v[:,2]<.88)&(abs(v[:,1]-self.core_y)<.14)
        if np.sum(high&(x>.365))<80:return False
        tip=np.quantile(x[high],.9996)
        if not .39<tip<.59:return False
        def cross(t,width=.006):
            patch=v[high&(abs(x-t)<width)]
            if len(patch)<6:return None
            lo,hi=self.bbox(patch,.025)
            return (lo+hi)*.5,hi-lo
        slices=[cross(t) for t in np.linspace(.15,tip-.085,14)]
        if any(s is None for s in slices):return False
        centers,extent=map(np.asarray,zip(*slices))
        if (np.max(extent[:,1:])>.129 or np.min(extent[:8,2])<.012
                or np.median(centers[:5,2])<.692
                or np.max(length(np.diff(centers,axis=0)))>.055):return False
        # Measure shoulder inside the sleeve and the wrist at the distal
        # narrowing. Keep the axes independent for slightly asymmetric poses.
        torso=v[(abs(v[:,2]-.675)<.018)&(x>0)&(x<.144)]
        if len(torso)<20:return False
        sx=np.clip(np.quantile(sign*torso[:,0],.97)+.018,.086,.132)
        sh=np.median(centers[:3],axis=0)
        sh[0]=sign*sx
        cap=v[(abs(x-sx)<.012)&(abs(v[:,1]-sh[1])<.06)&(v[:,2]>.716)&(v[:,2]<.863)]
        if len(cap)>10:sh[2]=.5*(sh[2]+np.quantile(cap[:,2],.95)-.036)
        candidates=[]
        for t in np.arange(tip-.132,tip-.072,.0025):
            sample=cross(t,.004)
            if sample is None:continue
            c,d=sample
            candidates.append((np.linalg.norm(d[1:])+12.*(tip-t-.106)**2,c))
        if not candidates:return False
        wrist=min(candidates,key=lambda item:item[0])[1]
        section=cross(sx+.535*(abs(wrist[0])-sx),.009)
        if section is None:return False
        elbow=section[0]
        if not (.08<length(elbow-wrist)<.216 and .08<length(elbow-sh)<.23):return False
        clav=np.array([sign*sx*.26,self.core_y-.009,sh[2]-.002])
        self.record('clavicle.'+side,'chest',clav,'lateral clavicle root')
        sh=self.record('upperarm.'+side,'clavicle.'+side,sh,'horizontal shoulder and sleeve')
        elbow=self.record('forearm.'+side,'upperarm.'+side,elbow,'lateral elbow section')
        wrist=self.record('hand.'+side,'forearm.'+side,wrist,'lateral wrist narrowing')
        self.arms[side]=(sh,elbow,wrist)
        self.arm_bounds[side]=float(sh[2])
        self.hand_frame[side]=False
        self.islands[side]=(np.flatnonzero(high&(x>sx+.031)),0.)
        self.lateral.add(side)
        return True
    def arm(self,side,sign):
        if self.lateral_arm(side,sign):return
        from sleeve_guide import sleeve_cap
        cap_fit=sleeve_cap(self,sign)
        rows=self.arm_sections(sign)
        high=[(a,s) for a,s in rows if .65<a[2]<.80 and .09<a[0]*sign<.24 and .017<s[0]<.11]
        ids,cut=self.arm_island(sign)
        self.islands[side]=(ids,cut)
        if not cut:self.notes['contact.'+side]='Arm or hand joins a garment. Separate it before a full-body bind.'
        if cap_fit is not None:
            shoulder,top=cap_fit
        elif len(high)<3:
            if not cut:raise ValueError('Arm and torso are not sufficiently separated on '+side)
            self.notes['arm.'+side]='Upper arm obscured. Check shoulder centre.'
            outer=self.q[ids]
            ring=outer[outer[:,2]>cut-.023]
            c=self.bbox(ring,.03).mean(0)
            c[0]=sign*np.clip(.5*abs(c[0])+.055,.11,.153)
            c[2]=.715
            high=[(c,np.array([.075,.073,.015]))]
        if cap_fit is None:shoulder,top=self.dense_cap(rows,high,side,sign)
        return self.trace_arm(side,sign,shoulder,top,rows,ids,cut)
    def dense_cap(self,rows,high,side,sign):
        # Extrapolate the arm axis into the shoulder from the upper arm shaft.
        cap=np.median([a for a,s in high[-4:]],axis=0)
        top=cap[2];r=np.median([s[0] for a,s in high[-5:]])*.47
        x=np.clip(abs(cap[0])-r*.61,.078,.138)
        v=self.q
        band=v[(abs(sign*v[:,0]-x)<.008)&(abs(v[:,1]-cap[1])<.054)&(v[:,2]>.66)&(v[:,2]<.87)]
        if len(band)<4:raise ValueError('Unable to find a shoulder cap on '+side)
        z0=np.quantile(band[:,2],.96)-np.clip(.91*r,.025,.049)
        z0=np.clip(z0,.746,.838)
        shoulder=np.array([sign*x,.75*cap[1]+.25*self.core_y,z0])
        upper=[a for a,s in rows if top-.11<=a[2]<=top-.025]
        if len(upper)>2:
            highpt=np.mean(upper[-4:],0);lowpt=np.mean(upper[:4],0)
            slope=(lowpt-highpt)/max(highpt[2]-lowpt[2],.013)
            xp=highpt[0]-slope[0]*(z0-highpt[2])
            shoulder[0]=sign*np.clip(x*.58+.42*abs(xp),.078,.139)
        return shoulder,top
    def trace_arm(self,side,sign,shoulder,top,rows,ids,cut):
        v=self.q
        clav=shoulder.copy();clav[0]*=.26;clav[2]-=.002
        clav[1]=self.core_y-.009
        self.record('clavicle.'+side,'chest',clav,'clavicle root')
        shoulder=self.record('upperarm.'+side,'clavicle.'+side,shoulder,'deltoid cap and upper arm axis')
        # Estimate the reach from the distal hand surface. The vertical band
        # that contains a wrist changes with the abduction angle.
        midpts=np.array([a for a,s in rows if .57<a[2]<.69 and .014<s[0]<.118])
        if cut:
            patch=self.q[ids]
            sel=patch[patch[:,2]>cut-.033]
            q0=self.bbox(sel,.055).mean(0)
        elif len(midpts)>=4:q0=np.median(midpts,axis=0)
        else:raise ValueError('Cannot follow the arm shaft on '+side)
        axis=unit(q0-shoulder)
        dist=(v-shoulder)@axis
        lat=length(v-shoulder-dist[:,None]*axis)
        sel=(sign*v[:,0]>.113)&(dist>.068)&(lat<.071)&(v[:,2]>.356)&(v[:,2]<.81)
        if cut:
            sel&=v[:,2]>=cut
            sel[ids]=True
        else:
            # A fragmented coat yields many tiny islands. Use the outer forearm.
            sel&=((sign*v[:,0]>.154)|(dist<.18))&(v[:,2]>.387)
            sel&=sign*v[:,0]>=np.minimum(.18,.12+.195*dist)
            sel&=dist<.445
        q=v[sel]
        if len(q)<15:raise ValueError('No hand surface on '+side)
        radial=length(q-shoulder)
        reach=np.clip(np.quantile(radial,.998),.311,.52)
        # Reject vertices of a long sleeve or skirt outside the forearm corridor.
        guess=reach-.106
        def at_length(x,wide=.005):
            p=q[abs(radial-x)<wide]
            if len(p)<5:p=q[abs(radial-x)<wide*2.2]
            if len(p)<3:return shoulder+axis*x,.09
            p=p[np.argsort(length(p-(shoulder+axis*x)))[:max(8,int(.986*len(p)))]]
            o=self.bbox(p,.035).mean(0)
            return o,float(np.quantile(length(p-o),.87))
        trial=[(d,*at_length(d,.004)) for d in np.arange(guess-.019,guess+.022,.003)]
        d,wrist,rad=min(trial,key=lambda item:item[2]+9*(item[0]-guess)**2)
        elbow,_=at_length(d*.537,.009)
        if length(elbow-shoulder)<.08:elbow=(q0+shoulder+axis*guess*.54)*.5
        # Refine a curved forearm at cross sections normal to its own axis.
        axis=unit(wrist-elbow)
        along=(q-elbow)@axis
        lateral=length(q-elbow-along[:,None]*axis)
        sample=(lateral<.083)&(along>.056)
        if sample.sum()<10:raise ValueError('No separate forearm on '+side)
        peak=np.quantile(along[sample],.9985)
        candidates=[]
        for level in np.arange(peak-.12,peak-.084,.0025):
            section=q[(abs(along-level)<.003)&(lateral<.052)]
            if len(section)<7:continue
            c=self.bbox(section,.025).mean(0)
            radius=np.quantile(length(section-c),.86)
            candidates.append((radius+10*(peak-level-.105)**2,c))
        if candidates:wrist=min(candidates,key=lambda v:v[0])[1]
        if cut:
            # Refit the elbow from the final wrist rather than the initial reach estimate.
            axis=unit(wrist-shoulder)
            dl=length(wrist-shoulder)
            along=(q-shoulder)@axis
            lateral=length(q-shoulder-along[:,None]*axis)
            section=q[(abs(along-.535*dl)<.008)&(lateral<.067)]
            if len(section)>6:elbow=self.bbox(section,.035).mean(0)
        if length(elbow-wrist)<.078 or length(elbow-wrist)>.216 or abs(wrist[0])>.46:
            raise ValueError('Implausible arm proportions on '+side)
        elbow=self.record('forearm.'+side,'upperarm.'+side,elbow,'arm half-length cross section')
        wrist=self.record('hand.'+side,'forearm.'+side,wrist,'distal minimum cross section')
        self.arms[side]=(shoulder,elbow,wrist)
        self.arm_bounds[side]=float(top)
        self.hand_frame[side]=False
    def leg(self,side,sign):
        # Track leg sections from the ankles upward. Long garments can form
        # just one closed contour higher up. Use a bilateral prior there.
        pelvis=self.normalized('pelvis')
        levels=[]
        for z in (.03,.05,.078,.12,.17,.22,.266,.33,.39,.43):
            rows=self.slice(z)
            valid=[r for r in rows if .015<sign*(r['center'][0]-self.origin[0])/self.height<.154
                   and .015<r['span'][0]/self.height<.117 and .022<r['span'][1]/self.height<.222]
            if valid:
                item=min(valid,key=lambda r:abs(sign*(r['center'][0]-self.origin[0])/self.height-.068)+.35*abs((r['center'][1]-self.origin[1])/self.height-self.core_y))
                levels.append((z,(item['center']-self.origin)/self.height,item['span']/self.height))
        if len(levels)<4 or not any(z<.13 for z,p,r in levels):
            self.notes['leg.'+side]='Boot or skirt occlusion. Conservative bilateral placements require review.'
        def measured(lo,hi,prior,tolerance):
            good=[p for z,p,r in levels if lo<=z<=hi and length((p-prior)[:2])<tolerance]
            p=np.array(prior)
            if good:p[:2]=np.median(good,axis=0)[:2]
            return p
        ankle=measured(.05,.12,[sign*.067,pelvis[1]-.001,.048],.064)
        # A wide work boot can sit entirely outside the usual ankle prior.
        # Recover the actual shaft when the prior misses the leg in open space.
        band=self.q[(sign*self.sx>.02)&(self.sz>.078)&(self.sz<.118)]
        if len(band)>=24:
            lo,hi=self.bbox(band,.02)
            outside=ankle[0]<lo[0]-.008 or ankle[0]>hi[0]+.008
            if outside and .014<hi[0]-lo[0]<.115 and .025<hi[1]-lo[1]<.15 and max(abs(lo[0]),abs(hi[0]))<.235:
                ankle[:2]=.5*(lo[:2]+hi[:2])
        ankle[1]+=.004
        knee=measured(.22,.33,[ankle[0]*.89,pelvis[1]-.014,.276],.049)
        thigh=measured(.39,.435,[sign*.055,pelvis[1],.516],.045)
        thigh[0]=sign*np.clip(.87*abs(thigh[0]),.04,.075)
        thigh[1]=.58*pelvis[1]+.42*thigh[1]
        knee[1]=.66*knee[1]+.34*(.5*(thigh[1]+ankle[1])-.016)
        from leg_guide import steer
        steer(self,sign,ankle,knee,thigh)
        ball=measured(.026,.033,[ankle[0],ankle[1]-.04,.025],.052)
        ball[1]=ankle[1]-np.clip(ankle[1]-ball[1]+.029,.042,.081)
        if not any(z>=.25 for z,p,r in levels):self.notes['skirt.'+side]='Inferred knee and hip inside a shared garment.'
        prev='pelvis';points=[]
        for name,p in zip(['thigh','shin','foot','toe'],[thigh,knee,ankle,ball]):
            n=name+'.'+side
            points.append(self.record(n,prev,p,'available leg sections and bilateral proportions'))
            prev=n
        self.legs[side]=points


    def fingers(self,side,sign):
        _,elbow,wrist=self.arms[side]
        axis=unit(wrist-elbow)
        q=self.q
        small_ids=np.flatnonzero((sign*q[:,0]>.088)&(abs(q[:,2]-wrist[2])<.17)&(abs(q[:,0]-wrist[0])<.15))
        hand=q[small_ids]
        s=(hand-wrist)@axis
        radial=length(hand-wrist-axis*s[:,None])
        mask=(s>-.045)&(radial<.102)&(s<.16)
        ids,cut=self.islands[side]
        if cut:
            arm=np.zeros(len(q),bool);arm[ids]=1
            mask&=arm[small_ids]|(hand[:,2]>=cut)
        rows=small_ids[mask];p=q[rows]
        compact=np.full(len(q),-1,dtype='i4')
        compact[rows]=np.arange(len(p))
        t=self.t[compact[self.t[:,0]]>=0]
        t=compact[t];t=t[np.min(t,axis=1)>=0]
        note={"vertices":len(rows),"detected":0,"branches":[]}
        self.hand_notes[side]=note
        def fail(reason):
            note['status']=reason
            self.issues['digits.'+side]=reason
        if len(t)<80:return fail('Too little separate hand geometry')
        graph=graph_mesh(p,t)
        n,cl=connected_components(graph,directed=False)
        s=(p-wrist)@axis
        radial=length(p-wrist-s[:,None]*axis)
        seeds=np.flatnonzero((s<-.014)&(radial<.039))
        if len(seeds)<3:return fail('No separate wrist loop')
        which=np.bincount(cl[seeds]).argmax()
        seeds=np.flatnonzero((s<-.014)&(cl==which))
        distance=dijkstra(graph,indices=seeds,min_only=True,directed=True)
        valid=np.isfinite(distance)
        if valid.sum()<30:return fail('Wrist does not connect to hand')
        maxdist=distance[valid].max()
        note['maximum']=maxdist
        # The level sets of distance from a wrist ring produce a fan even when
        # fingertips have different elevations or turn towards the camera.
        # Only accept persistent branches, not bumps on a closed mitten.
        field=np.where(valid,distance,-1.)
        good=t[valid[t[:,0]]]
        a,b=field[good].min(1),field[good].max(1)
        curves=[];active=[]
        for threshold in np.arange(min(.208,maxdist-.0006),.031,-.00135):
            level=contours(p,good[(a<threshold)&(b>=threshold)],field,threshold)
            if not level:active=[];continue
            paths=[]
            for r in level:
                if max(r['span'])>.025:continue
                if length(r['center']-wrist)>.151:continue
                if (r['center']-wrist)@axis<.001:continue
                r['h']=threshold
                paths.append(r)
            matches=set();nxt=[]
            if active and paths:
                cost=length(np.array([curves[i][-1]['center'] for i in active])[:,None,:]-np.array([r['center'] for r in paths])[None])
                ix,iy=linear_sum_assignment(cost)
                for i,j in zip(ix,iy):
                    if cost[i,j]>.0048:continue
                    prev=curves[active[i]][-1];nextrow=paths[j]
                    if max(nextrow['span'])>.016 and max(nextrow['span'])>1.32*max(prev['span']):continue
                    curves[active[i]].append(nextrow);matches.add(j);nxt.append(active[i])
            for j,r in enumerate(paths):
                if j in matches:continue
                curves.append([r]);nxt.append(len(curves)-1)
            active=nxt
        def qualify(curve):
            if len(curve)<9:return
            # Robust tip / base ends average the last two closed sections.
            xyz=np.array([r['center'] for r in curve])
            span=np.array([max(r['span']) for r in curve])
            width=np.median(span)
            reach=length(xyz[0]-wrist)
            extent=length(xyz[-1]-xyz[0])
            if not (.0032<width<.021 and .0105<extent<.084 and .038<reach<.15):return
            if reach<length(xyz[-1]-wrist):return
            if curve[0]['h']<maxdist*.495:return
            return dict(xyz=xyz,width=width,extent=extent,reach=reach,curve=curve)
        def distinct(paths):
            kept=[]
            valid_paths=[r for c in paths if (r:=qualify(c)) is not None]
            for r in sorted(valid_paths,key=lambda r:-r['extent']):
                if all(length(r['xyz'][0]-e['xyz'][0])>.0065 for e in kept):kept.append(r)
            return kept
        branches=distinct(curves)
        if len(branches)!=5:
            alternate=distinct(shaft_curves(p,graph,field,maxdist,wrist,axis))
            note['contour_count']=len(branches)
            note['shaft_count']=len(alternate)
            if len(alternate)==5 and len(branches)!=6:
                branches=alternate
                note['method']='Connected fingertip surfaces'
        note['branches']=[dict(tip=r['xyz'][0].tolist(),width=float(r['width']),reach=float(r['reach']),length=float(r['extent'])) for r in branches]
        note['detected']=len(branches)
        # Keep an additional complete shaft on generated or fantasy hands.
        # A short spur beside a real fingertip must not create a sixth joint chain.
        extra=(len(branches)==6 and all(b['extent']>.019 and b['reach']>.061 for b in branches))
        if len(branches)!=5 and not extra:
            from handfield import trace
            if trace(self,side,sign,p,graph,field,rows,wrist,axis,note):return
            return fail('%d separate fingertip branches measured. Kept a single hand weight region.'%len(branches))
        # Thumb is the short outlying branch with an earlier palm attachment.
        # Order the remaining fingers along their knuckle line starting near it.
        tips=np.array([r['xyz'][0] for r in branches])
        bases=np.array([r['xyz'][-1] for r in branches])
        gaps=length(bases[:,None]-bases[None,:]);np.fill_diagonal(gaps,1.)
        ranking=np.array([r['curve'][-1]['h'] for r in branches])+.42*length(tips-wrist)-.61*gaps.min(1)
        thumb=ranking.argmin()
        rest=[i for i in range(len(branches)) if i!=thumb]
        pts=.6*bases[rest]+.4*tips[rest]
        line=np.linalg.svd(pts-pts.mean(0),full_matrices=False)[2][0]
        if (tips[thumb]-pts.mean(0))@line<0:line=-line
        ordered=[rest[i] for i in np.argsort(-(pts@line))]
        spacing=np.diff(-(pts@line)[np.argsort(-(pts@line))])
        if spacing.min()<.004 or spacing.max()>.034:
            from handfield import trace
            if trace(self,side,sign,p,graph,field,rows,wrist,axis,note):return
            return fail('Ambiguous finger ordering. Review palm and tip separation.')
        # A spread fan must originate at the palm. Reject false tips on cuffs or contact props.
        if length(tips[thumb]-pts.mean(0))<.010 or np.ptp(length(tips[rest]-wrist))>.046:
            from handfield import trace
            if trace(self,side,sign,p,graph,field,rows,wrist,axis,note):return
            return fail('Unreliable thumb or palm attachment')
        note['status']='Six persistent branches' if extra else 'Five persistent branches'
        if extra:self.notes['extra.'+side]='Six distinct fingertip paths. Check the extra digit before retargeting.'
        note['digit_paths']={}
        self.hand_frame[side]=abs(line[0])>abs(line[1])*.92
        for name,j in zip(('thumb',*DIGITS,'extra'),[thumb,*ordered]):
            r=branches[j]
            curve=r['curve'][::-1]
            points=gaussian_filter1d(r['xyz'][::-1].copy(),.9,axis=0,mode='nearest')
            tip=points[-1]
            direction=unit(points[min(6,len(points)-1)]-points[0])
            reach=length(points[0]-wrist)
            # Set the first knuckle back from its web by the observed
            # shaft width. A fixed long offset can put adjacent pivots
            # inside the same moving palm patch on slender hands.
            back=min(reach*.46,.018) if name=='thumb' else min(.006,.65*r['width'],reach*.23)
            origin=points[0]-back*unit(.55*unit(points[0]-wrist)+.45*direction)
            points=np.vstack([origin,points])
            dist=np.r_[0.,np.cumsum(length(np.diff(points,axis=0)))]
            parent='hand.'+side
            target=[]
            for k,f in enumerate([0,.40,.695] if name=='thumb' else [0,.474,.766]):
                bone=f'{name}{k+1}.{side}'
                c=np.array([np.interp(dist[-1]*f,dist,points[:,a]) for a in range(3)])
                pos=self.record(bone,parent,c,'wrist geodesic branch')
                target.append(pos)
                parent=bone
            ids=np.unique(np.concatenate([r['ids'] for r in curve[2:]]))
            self.digit_samples[name+'.'+side]=dict(tip=self.origin+tip*self.height,ids=rows[ids])
            note['digit_paths'][name]=np.vstack((target,tip)).tolist()
    def fit(self):
        self.axials()
        for side,sign in [('L',1),('R',-1)]:
            self.leg(side,sign)
            self.arm(side,sign)
            self.fingers(side,sign)
            from digit_refine import refine as refine_digits
            refine_digits(self,side)
        self.symmetry={}
        for role in ['upperarm','forearm','hand','thigh','shin','foot','toe']:
            a=self.normalized(role+'.L');b=self.normalized(role+'.R')*[-1.,1.,1.]
            self.symmetry[role]=dict(reflected_offset_cm=float(length(a-b)*self.height),paired=False)
        if not np.isfinite(np.array(list(self.rows.values()))).all():raise ValueError('Non-finite guide')
        return self

