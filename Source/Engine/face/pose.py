"""Save, open, and bake named facial control values without a DCC."""
import argparse,json,os
from pathlib import Path
from face_sdk import Asset,sha,write_json
from controls import set_weights
from portable_pose import portable_base,restore_authoring

def checked(asset,values):
    available=asset.doc.get('extras',{}).get('mortalWorksFace',{}).get('controls',[])
    if not available: raise ValueError('Choose a fitted Mortal Works face GLB')
    if set(values)-set(available): raise ValueError('Unknown controls: '+str(set(values)-set(available)))
    v={k:float(values.get(k,0)) for k in available}
    if any(not 0<=x<=1 for x in v.values()):raise ValueError('Each dose must be between 0 and 1')
    return v
def read_pose(path,glb_sha):
    r=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if r['export_sha256']!=glb_sha:raise ValueError('Pose was saved for a different fitted export')
    return r['controls']
def store_pose(path,asset,values):
    v=checked(asset,values)
    write_json(path,dict(version=1,export_sha256=asset.source_sha,controls=v))
    if read_pose(path,asset.source_sha)!=v:raise ValueError('Pose reopen mismatch')
def composed(v):
    w=dict(v)
    # Vowels blend within the authored oral pose range; closure takes priority.
    vowels=tuple(k for k in ('JawAh','JawLower','EE','OO') if k in w)
    oral_scale=(1.-w.get('MBP',0.))/max(1.,sum(w[k] for k in vowels))
    for k in vowels:w[k]*=oral_scale
    if 'GazeL' in w and 'GazeR' in w:
        net=w['GazeL']-w['GazeR'];w['GazeL']=max(net,0);w['GazeR']=max(-net,0)
    return w
def bake(glb,values,out):
    asset=Asset(glb);out=Path(out)
    if asset.path.resolve()==out.resolve():raise ValueError('Choose a new output file')
    # Store a stable, complete control vector in the same order as Pose.json.
    # A sparse initial request and its reopened, zero-filled form are identical.
    requested=checked(asset,values)
    w=composed(requested)
    restore_authoring(asset)
    if any(w.values()):
        portable_base(asset,w)
    else:
        set_weights(asset,w)
    asset.doc['extras']['mortalWorksFace']['savedPose']=dict(requested=requested,applied=w)
    temp=out.with_name(out.name+'.partial');asset.save(temp)
    other=Asset(temp)
    if other.doc['extras']['mortalWorksFace']['savedPose']['applied']!=w:
        raise ValueError('Reopened pose metadata differs from requested control values')
    os.replace(temp,out)
    return sha(out)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('glb',type=Path)
    ap.add_argument('--read',type=Path);ap.add_argument('--save',type=Path);ap.add_argument('--export',type=Path)
    ap.add_argument('--set',action='append',default=[],metavar='NAME=DOSE')
    args=ap.parse_args();asset=Asset(args.glb)
    vals=read_pose(args.read,asset.source_sha) if args.read else {}
    vals.update({k:float(v) for k,v in (s.split('=',1) for s in args.set)})
    vals=checked(asset,vals)
    if args.save:store_pose(args.save,asset,vals)
    if args.export:print(bake(args.glb,vals,args.export))
    print(json.dumps(vals))
