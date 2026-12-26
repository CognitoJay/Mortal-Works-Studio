"""Import and export both physical Studio controls and detailed expressions."""
import performance
from studio_format import recipes

def studio_info(meta):
    if not meta.get('channels'):return {}
    original=meta.get('compactControls',meta.get('controls',[]))
    rows=recipes(meta['channels'])
    controls=[name for name in original if name in rows]
    if not controls or len(controls)!=len(set(controls)):return {}
    return {'controls':controls,'recipes':{k:rows[k] for k in controls}}

def compose(values):
    w=dict(values)
    vowels=[k for k in ('JawAh','JawLower','EE','OO') if k in w]
    amount=(1.-w.get('MBP',0.))/max(1.,sum(w[k] for k in vowels))
    for k in vowels:w[k]*=amount
    if 'GazeL' in w and 'GazeR' in w:
        net=w['GazeL']-w['GazeR']
        # Match Studio's JSON number types as well as its gaze weights.
        w['GazeL']=max(net,0);w['GazeR']=max(-net,0)
    return w

def detailed(values,info,controls):
    """An editable description. Studio preview/export uses the actual physical keys
    directly, including inherited shapes and overlapping high-intensity poses.
    """
    result={k:0. for k in controls}
    for name,amount in compose(values).items():
        for k,v in info['recipes'].get(name,{name:1.}).items():result[k]=min(1.,result[k]+amount*v)
    return result

def panel(values,info,controls,bindings=None):
    """Validate a Studio panel, retaining its ordered detailed extensions.

    A character exported on a detailed pose carries just the additional
    physical keys needed by that pose. A Studio animator can keep these
    controls active while changing the compact ones.
    """
    if not isinstance(values,dict) or not info.get('controls'):
        raise ValueError('This character does not have a Studio control panel.')
    lookup={v:k for k,v in (bindings or {}).items()}
    raw={lookup.get(k,k):v for k,v in values.items()}
    if len(raw)!=len(values):raise ValueError('The pose includes two names for the same control.')
    compact=info['controls']
    extra=[k for k in raw if k not in compact and k in controls]
    return performance.checked(raw,[*compact,*extra])

def physical(values,meta):
    """Convert editable channel labels to their actual target names."""
    info=studio_info(meta)
    bindings=meta.get('bindings',{})
    logical=panel(values,info,meta['channels'],bindings)
    request={bindings.get(k,k):v for k,v in logical.items()}
    if len(request)>len(info['controls']):
        meta['compactControls']=list(info['controls'])
        meta['controls']=list(request)
    return request

def decode(record,project,digest=None):
    if not isinstance(record,dict):raise ValueError('Choose a saved pose file.')
    if digest is not None and record.get('export_sha256',digest)!=digest:
        raise ValueError('This pose was saved for a different GLB. Open the matching model first.')
    info=project.get('studio',{})
    values=record.get('controls',record)
    if not isinstance(values,dict) or not values:raise ValueError('No control values in this pose.')
    lookup={v:k for k,v in project.get('bindings',{}).items()}
    remapped={lookup.get(k,k):v for k,v in values.items()}
    if len(remapped)!=len(values):raise ValueError('The pose includes two names for the same control.')
    keys=set(remapped)
    controls=project['controls']
    if keys.issubset(controls):
        return dict(values=performance.checked(remapped,controls),mixed_pose=bool(record.get('mixed_pose',False)),studio_values={})
    if info and keys.intersection(info['controls']):
        raw=panel(remapped,info,controls)
        return dict(studio_values=raw,values=detailed(raw,info,controls),mixed_pose=True)
    raise ValueError('This pose contains controls that are unavailable on this character.')

def from_glb(saved,p):
    if not saved:return {}
    if saved.get('faceChannels'):
        return decode({'controls':saved['faceChannels'],'mixed_pose':saved.get('faceMixed',False)},p)
    req=saved.get('requested',{})
    if not req:return {}
    if set(req).issubset(p['controls']):
        mixed=req==saved.get('applied') and req!=performance.composed(req)
        return decode({'controls':req,'mixed_pose':mixed},p)
    return decode({'controls':req,'mixed_pose':True},p)
