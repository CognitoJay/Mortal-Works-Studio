"""Mortal Works schema 4. Fit once, address the same GLB in both editors."""
from collections import defaultdict
import numpy as np
from export_face import target_names,control_names,write_sparse,install
from performance import library,paired,look,composed
from surface import bounds
from solve import Field

def recipes(controls):
    p=library(controls)
    jaw={'jawOpen':1.} if 'voice_AH' not in controls else p.get('AH',{})
    layers={'BlinkL':{'eyeBlinkLeft':1.},'BlinkR':{'eyeBlinkRight':1.},
            'GazeL':look(1.),'GazeR':look(-1.),'JawAh':jaw,'MBP':p.get('MBP',{}),
            'EE':p.get('EE',{}),'OO':p.get('OO',{}),'Smile':p.get('Smile',{}),
            'Frown':paired('mouthFrown',.94),
            'BrowUpL':dict(browOuterUpLeft=1.,browInnerUp=.35),
            'BrowUpR':dict(browOuterUpRight=1.,browInnerUp=.35),
            'BrowDown':paired('browDown',.92),
            'Squint':dict(**paired('eyeSquint',.89),**paired('cheekSquint',.20)),
            'Puff':p.get('Puff',{}),'Sneer':paired('noseSneer',.90)}
    return {k:{n:v for n,v in composed(row).items() if n in controls and v}
            for k,row in layers.items() if set(row)&set(controls)}

def offsets(a,idx):
    item=a.doc['accessors'][idx]
    if 'bufferView' not in item:
        if 'sparse' not in item:return
        sparse=item['sparse'];indices=sparse['indices'];values=sparse['values'];size=sparse['count']
        kind={5121:'u1',5123:'<u2',5125:'<u4'}[indices['componentType']]
        ids=a._view(indices['bufferView'],indices.get('byteOffset',0),size,1,kind).ravel()
        vector=a._view(values['bufferView'],values.get('byteOffset',0),size,3,'<f4')
        return ids,vector
    v=a.array(idx)
    ids=np.flatnonzero(np.any(v!=0.,axis=1))
    if len(ids):return ids,v[ids]

def combine(a,targets):
    if len(targets)==1 and targets[0][1]==1.:
        return dict(targets[0][0])
    out={}
    for label in ('POSITION','NORMAL'):
        contributions=[(v[label],w) for v,w in targets if label in v and w]
        if not contributions:continue
        if len(contributions)==1 and contributions[0][1]==1.:
            out[label]=contributions[0][0]
            continue
        count=a.doc['accessors'][contributions[0][0]]['count']
        blend=None
        for idx,weight in contributions:
            data=offsets(a,idx)
            if data is None:continue
            ids,values=data
            new=Field(count,ids,values*weight)
            blend=new if blend is None else blend.plus(new)
        if blend is not None and len(blend.rows):out[label]=write_sparse(a,count,blend,label=='POSITION')
    return out if 'POSITION' in out else None

def compact(a,active,controls,bindings):
    """Append Studio's compact poses. Reuse accessors for identical controls
    and keep earlier Studio channels at their original animation indices.
    """
    groups=recipes(controls)
    fields=defaultdict(dict)
    preserved=set()
    for mi,m in enumerate(a.doc['meshes']):
        names=target_names(m)
        if not names:continue
        for alias,values in groups.items():
            if alias in names:
                preserved.add(alias)
                if alias in ('BlinkL','BlinkR'):
                    # The imported blink already owns its skin. Only bridge
                    # a newly added shell to that existing channel. Retain
                    # authored weights, accessors and all animation indices.
                    slot=names.index(alias)
                    key=next(iter(values))
                    physical=bindings.get(key,key)
                    defaults=m.get('weights',[])
                    rests=[n.get('weights',defaults) for n in a.doc['nodes'] if n.get('mesh')==mi]
                    if physical in names and not any(w and w[slot] for w in rests):
                        for p in m['primitives']:
                            if p.get('extras',{}).get('mortalWorksAttachment')!='Lid '+key[8:]:continue
                            src=p['targets'][names.index(physical)]
                            dst=p['targets'][slot]
                            if 'POSITION' in dst and offsets(a,dst['POSITION']) is not None:continue
                            if 'POSITION' in src and offsets(a,src['POSITION']) is not None:
                                p['targets'][slot]=dict(src)
                continue
            indices=[(names.index(bindings.get(k,k)),w) for k,w in values.items() if bindings.get(k,k) in names]
            if not indices:continue
            for pi,p in enumerate(m['primitives']):
                vals=[(p['targets'][i],w) for i,w in indices]
                entry=combine(a,vals)
                if entry is not None:fields[alias][mi,pi]=entry
    if fields:install(a,fields)
    for ni,(_,enabled) in list(active.items()):
        m=a.doc['meshes'][a.doc['nodes'][ni]['mesh']]
        active[ni]=control_names(m,bindings),enabled
    return dict(controls=[k for k in groups if k in fields or k in preserved],inherited=[k for k in groups if k in preserved],
                recipes=groups)

def markers(a,parts,s,f):
    """Studio's humanoid units are one thousandth of GLB stature. Other
    profiles use the active rig's own normalized head space.
    """
    frame=s.frame
    def xyz(x,y,z=None):
        if z is None:z=float(s.sample(x,y))
        return frame.world([x,y,z])
    mx,my,w=f['mouth']
    body=a.doc.get('extras',{}).get('mortalWorksBody',{})
    profile=body.get('profile','human')
    native=body.get('skeleton',{})
    if profile in ('animal','monster','robot') and 'face_bounds' in native:
        base=np.array([[1.,0,0],[0,0,1],[0,-1,0]])
        axes=np.asarray(native['axes'],float)
        lo,hi=np.asarray(native['face_bounds'],float)
        if axes.shape!=(3,3) or (hi-lo).min()<=1.e-8:return {}
        def where(x,y):
            pos=(xyz(x,y)@base@axes.T-lo)/(hi-lo)
            return np.clip(pos,-.14,1.14).tolist()
        points={'mouth':where(mx,my)}
        for side in ('L','R'):points['eye'+side]=where(*f['eyes'][side][:2])
        return dict(source_sha256=a.source_sha,frame=dict(profile=profile,axes=axes.tolist(),face_bounds=[lo.tolist(),hi.tolist()],
                    units='normalized right, back, up'),face_marks=points)
    lo,hi=bounds(parts)
    unit=(hi[1]-lo[1])*.001
    if unit<=1.e-12:return {}
    anchor=np.array([.5*(lo[0]+hi[0]),lo[1],0.])
    def location(*point):return ((xyz(*point)-anchor)/unit).tolist()
    scale=float(frame.scale/unit)
    eyes={}
    for side in ('L','R'):
        x,y,rx,ry,tilt=f['eyes'][side]
        eyes[side]=location(x,y)[:2]+[rx*scale,ry*scale,tilt]
    return dict(nose=location(*f['nose']),mouth=location(mx,my)[:2]+[w*scale],eyes=eyes,
                scale=scale,confidence=dict(eyes=f['confidence'],lip=f['confidence']),warnings=[])
