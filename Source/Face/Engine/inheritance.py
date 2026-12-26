"""Separate a character's own animation from the newly fitted performance."""
import numpy as np
from export_face import target_names,write_sparse
from solve import Field
from surface import length

def normalize(name):
    return ''.join(c for c in name.casefold() if c.isalnum())

OPENINGS=('jawopen','jawah','mouthopen','openmouth','visemeaa','visemeah','aah','ah','aa')

def is_opening(name):
    return normalize(name) in OPENINGS

def live_on_face(a,targets,key,axes):
    """A blend shape name can exist with no movement on any skin vertex."""
    out=set()
    tolerance=np.min(np.linalg.norm(axes,axis=1))*.001
    for k,refs in targets.items():
        if key not in refs:continue
        position=refs[key].get('POSITION')
        if position is not None and np.max(np.abs(a.array(position)),initial=0.)>tolerance:out.add(k)
    return out

def aperture_keys(a,main,axes,v,f):
    """Report measured lower-lip displacement of existing mouth-opening keys."""
    m=a.doc['meshes'][main.mi]
    prim=m['primitives'][main.pi]
    names=target_names(m)
    if not any(map(is_opening,names)):return []
    trace=np.asarray(f['curve'])
    mx,my,half=f['mouth']
    x,y,z=v.T
    h=y-np.interp(x,trace[:,0],trace[:,1])
    zone=(abs(x-mx)<.7*half)&(abs(h)<6.)&(z>f['nose'][2]-39.)
    if not zone.any():return []
    zone&=z>np.percentile(z[zone],94.)-10.5
    inverse=np.linalg.inv(axes)
    found=[]
    for i,label in enumerate(names):
        if not is_opening(label):continue
        ref=prim['targets'][i]
        if 'POSITION' not in ref:continue
        displacement=a.array(ref['POSITION'])[zone]@inverse
        amount=float(np.percentile(-displacement[:,1],94.))
        if not .35<amount<60.:continue
        found.append(dict(label=label,amount=amount,index=i,ref=ref))
    return sorted(found,key=lambda rec:(OPENINGS.index(normalize(rec['label'])),-rec['amount']))

def follow_jaws(a,key,v,axes,plan,found,fields,anatomy):
    """Make pre-existing clips move only the *new* jaw attachments as well.

    Original target data and weights are never rewritten. Fit a ratio using
    lip landmarks in the actual actor's frame, even for small source vowels.
    """
    if not found or not anatomy or not plan or 'primitive' not in anatomy:return []
    helper=anatomy['mesh'],anatomy['primitive']
    jaw=fields.get('jawOpen',{})
    face=jaw.get(key)
    addon=jaw.get(helper)
    if not isinstance(face,Field) or not isinstance(addon,Field):return []
    m=a.doc['meshes'][helper[0]]
    p=a.primitive(*helper)
    if p.get('extras',{}).get('mortalWorksAttachment')!='Dental arch and tongue':return []
    if key[0]!=helper[0]:return []
    lower=np.asarray(plan['below'])
    near=lower[abs(v[lower,0]-plan['cx'])<.5*plan['width']]
    if not len(near):near=lower
    opening=np.quantile(-(face.at(near)@np.linalg.inv(axes))[:,1],.75)
    if opening<.01:return []
    node=next((n for n in a.doc['nodes'] if n.get('mesh')==helper[0]),{})
    weights=node.get('weights',m.get('weights',[0.]*len(p['targets'])))
    links=[]
    for entry in found:
        i=entry['index']
        amplitude=float(np.clip(entry['amount']/opening,.03,1.55))
        values=Field(addon.n,addon.rows,addon.values*amplitude)
        dest=p['targets'][i]
        # Keep the neutral attachment in register even with a nonzero rest key.
        if weights[i]:
            base=a.array(p['attributes']['POSITION']).copy()
            prev=a.array(dest['POSITION']) if 'POSITION' in dest else None
            if prev is not None:base+=weights[i]*prev
            base[values.rows]-=weights[i]*values.values
            p['attributes']['POSITION']=a.add_array(base.astype('f4'),'VEC3',True)
        dest['POSITION']=write_sparse(a,values.n,values)
        links.append(dict(label=entry['label'],source=entry['amount'],scale=amplitude))
    return links

def allocate(a,fields):
    """Use a distinct physical key if adding a generated field would mask an
    artist's existing key. The API and editor continue to use logical names.
    """
    old=[set(target_names(m)) for m in a.doc['meshes']]
    occupied=set(fields).union(*old)
    bindings={}
    for name,refs in fields.items():
        if not any(name in old[mi] and isinstance(field,Field) and len(field.rows)
                   for (mi,pi),field in refs.items()):continue
        # Existing represented slices can be copied along with the generated
        # ones. Every mesh uses the same physical name for a logical channel.
        label='MWFace_'+name
        index=2
        while label in occupied:
            label=f'MWFace{index}_'+name
            index+=1
        occupied.add(label)
        bindings[name]=label
    return bindings


def blink_support(a,targets,key,v,tri,axes,f):
    """Measure a named skin blink in the actor's own dimensions.

    A source morph may close through itself on a dense eyelid. Profile only
    the skin near that eye, not separate sliding covers or rotating eyeballs.
    """
    from surface import area_vectors
    result={}
    if 'globes' in f or f['evidence'].get('eyeless'):return result
    for label,side in (('eyeBlinkLeft','L'),('eyeBlinkRight','R')):
        ref=targets.get(label,{}).get(key,{}).get('POSITION')
        if ref is None:continue
        delta=a.array(ref)@np.linalg.inv(axes)
        if delta.shape!=v.shape:continue
        x,y,z=v.T
        ex,ey,w,h,tilt=f['eyes'][side]
        area=(abs(x-ex)<max(w*1.6,8.))&(abs(y-ey-(x-ex)*tilt)<max(3.*h,6.5))&(z>f['nose'][2]-42.)
        on=area&(length(delta)>.0003)
        if not on.any():
            result[label]=dict(status='Off target',invalid=True,folds=0,reach=0.)
            continue
        sub=tri[on[tri].any(1)]
        before=area_vectors(v,sub)
        ids=np.flatnonzero(length(before)>1.e-7)
        t=sub[ids]
        before=before[ids]
        amount=length(before)
        bad=np.zeros(len(before),bool)
        for k in (.25,.5,.75,1.):
            after=area_vectors(v+k*delta,t)
            bad|=(after*before).sum(1)<0.
        coverage=float(amount[bad].sum()/max(float(amount.sum()),1.e-10))
        reach=float(np.max(abs(delta[on,1])))
        questionable=bad.sum()>=3 and coverage>.000045
        result[label]=dict(status='Self-crossing skin' if questionable else 'Source blink retained',
                           invalid=bool(questionable),folds=int(bad.sum()),area=coverage,reach=reach)
    return result
