"""Separate wearable layers for the measurement pass, leaving them in the scene.

Evidence is confined to independent material primitives. Never cut a mask out
of the same surface as the face. An optional second pass retains all layers.
"""
import re
import numpy as np
from surface import length

EYEWEAR=re.compile(r'\b((?:sun|eye|reading|safety)?\s*glasses|sunglass|goggles?|spectacles?|visor|eyewear|eyepatch|monocle|eye patch|face shield)\b')
HAIR=re.compile(r'\b(moustache|mustache|goatee|beard|stubble|whiskers)\b')
BRIM=re.compile(r'\b(hat|brim|helmet|hood|hair fringe|bangs|headwear|headgear|head scarf|hair cards|headdress)\b')
PROTECTED=re.compile(r'\b(iris|sclera|eyeball|pupil|cornea|lash(?:es)?|eyelash(?:es)?|eyelid|tongue|tooth|teeth|face|skin|torso|body|groom|browfibres|browfibers)\b')
def words(label):
    return re.sub('[^a-z]+',' ',label.lower()).strip()

def panes(parts,ignored):
    # Look for an independent pane and its frame. Hold on to corneas and
    # mechanical optics even when they contain several concentric layers.
    from assembly import inspect
    use=[(i,p) for i,p in enumerate(parts)
         if i not in ignored and 28<len(p.xyz)<45000 and not PROTECTED.search(words(p.label))]
    if len(use)<2:return set()
    diag=max(length(np.ptp(p.xyz,axis=0)) for p in parts)
    if diag<1.e-9:return set()
    circles=[]
    for obj in inspect([p for i,p in use]):
        i,p=use[obj.part]
        if len(obj.ids)<max(18,len(p.xyz)*.009):continue
        diameter=obj.radius*2.
        if not .017*diag<diameter<.64*diag or obj.flat>.42:continue
        axis=np.linalg.eigh(np.cov(obj.xyz.T))[1]
        xyz=(obj.xyz-obj.mid)@axis
        width=np.ptp(xyz,axis=0)
        height,span=sorted(width[1:])
        if height<.27*span or height<1.95*width[0]:continue
        radius=np.linalg.norm(xyz[:,1:]/width[None,1:],axis=1)
        filled=float(np.mean(radius<.31))
        if np.mean(radius>.55)>.31:continue
        circles.append((i,obj.mid,obj.axis,span,height,filled))
    if len(circles)>150:return set()
    pairings=[]
    for i,pt,axis,w,h,filled in circles:
        if filled<.09:continue
        for j,mid,norm,cw,ch,inside in circles:
            if i==j or inside>.055:continue
            if not (.88<cw/w<1.31 and .88<ch/h<1.36):continue
            if abs(axis@norm)<.92 or length(pt-mid)>.144*w:continue
            pairings.append((pt,axis,w,h,i,j))
    exclude=set()
    for pt,axis,w,h,i,j in pairings:
        if w/h>1.88:
            # A wide visor can have just one frame. Confirm that neither
            # primitive includes the rest of the character or the head.
            if max(length(np.ptp(parts[k].xyz,0)) for k in (i,j))<w*1.85:exclude.update((i,j))
            continue
        for q,n,r,_,k,l in pairings:
            if not .78<r/w<1.29 or abs(axis@n)<.9:continue
            if not .94<length(pt-q)/w<2.29 or abs((q-pt)@axis)>.24*w:continue
            if max(length(np.ptp(parts[m].xyz,0)) for m in (i,j,k,l))>4.3*w:continue
            exclude.update((i,j,k,l))
    return exclude

def isolate(parts,guide=None):
    if guide is not None:
        record=guide.get('features',{}).get('evidence',{}).get('screens',[])
        blocked={(q['mesh'],q['primitive']):q['role'] for q in record}
        return [p for p in parts if p.key not in blocked],record
    if len(parts)<2:return parts,[]
    scale=max(length(np.ptp(p.xyz,axis=0)) for p in parts)
    ignore={}
    for i,p in enumerate(parts):
        label=words(p.label)
        if EYEWEAR.search(label):reason='eyewear'
        elif PROTECTED.search(label):continue
        elif HAIR.search(label):reason='facial hair'
        elif BRIM.search(label):reason='headwear'
        else:continue
        if length(np.ptp(p.xyz,axis=0))>.89*scale and len(p.xyz)>12000:continue
        ignore[i]=reason
    for i in panes(parts,ignore):ignore[i]='framed lens'
    if not ignore:return parts,[]
    visible=[p for i,p in enumerate(parts) if i not in ignore]
    if not visible or sum(len(p.xyz) for p in visible)<350:return parts,[]
    return visible,[dict(mesh=parts[i].mi,primitive=parts[i].pi,role=role) for i,role in sorted(ignore.items())]
def refine(a,parts,s,f):
    """Review anonymous layers around the measured features.

    A dark, independent cluster of strands in front of the upper lip
    can conceal the mouth line. Ask for separate evidence before treating
    adjacent pieces as facial hair. Keep mapped faces and authored lips.
    """
    if f['profile']=='animal' or 'globes' in f or 'assembly' in f:return []
    if len(parts)<2:return []
    from assembly import components
    mx,my,r=f['mouth']
    if r<6:return []
    rows=[];tufts=[];chin=[]
    for i,p in enumerate(parts):
        node=a.doc['nodes'][p.ni]
        if 'skin' in node or 'weights' in node or a.primitive(*p.key).get('targets'):continue
        if len(p.xyz)<16 or len(p.xyz)>50000 or PROTECTED.search(words(p.label)):continue
        xyz=s.frame.local(p.xyz)
        lo,hi=xyz.min(0),xyz.max(0)
        w,h,d=hi-lo
        if max(abs(lo[0]),abs(hi[0]))>122. or abs(.5*(hi[0]+lo[0])-mx)>14.:continue
        if (lo[1]>14. and hi[1]<255. and w>76. and d>65. and hi[2]>26.
             and lo[2]<-39. and w>h*.6):
            rows.append((p,'headwear'))
            continue
        if not (lo[1]>my-53. and hi[1]<my+19. and .69*r<w<3.5*r and hi[2]>-7. and d<30.):continue
        if len(p.tex)!=1 or p.colors is not None or np.mean(p.tex)>113:continue
        if not np.any(s.owners==i):continue
        if lo[1]>my-5. and hi[1]>my+3. and w>1.32*r and h<15.:
            if sum(len(v)>=12 for v in components(p))>=3:tufts.append(p)
        if hi[1]<my-2. and lo[1]<my-19.:chin.append(p)
    if tufts:
        for p in tufts+chin:rows.append((p,'facial hair'))
    return [dict(mesh=p.mi,primitive=p.pi,role=role) for p,role in rows]
