"""Bind validated local expression fields to glTF morph controls and editable clips."""
from collections import defaultdict
import numpy as np
from scipy.spatial.transform import Rotation

CORE=('BlinkL','BlinkR','JawAh','MBP')
EXTRA=('GazeL','GazeR','EE','OO')
STAGES=('corrected','cage','raw')

def attach_eye_skeletons(asset):
    if not any(n.get('name','').startswith('MW intake MWQA_Rigify_') for n in asset.doc['nodes']):
        return []
    doc=asset.doc
    head=next(i for i,n in enumerate(doc['nodes']) if n.get('name')=='CC_Base_Head')
    aux=[i for i,n in enumerate(doc['nodes']) if n.get('name','').startswith('MW intake MWQA_Rigify_')]
    receipts=[]
    for i in aux:
        node=doc['nodes'][i]
        prior=asset.world_matrix(i)
        incoming=[p for p,n in enumerate(doc['nodes']) if i in n.get('children',[])]
        if incoming==[head]:continue
        if incoming:raise ValueError(f'Unexpected parent of ocular skeleton {i}')
        local=np.linalg.solve(asset.world_matrix(head),prior)
        for key in ('translation','scale','rotation'):node.pop(key,None)
        node['matrix']=local.T.ravel().tolist()
        for scene in doc['scenes']:
            if i in scene['nodes']:scene['nodes'].remove(i)
        doc['nodes'][head].setdefault('children',[]).append(i)
        error=np.abs(asset.world_matrix(i)-prior).max()
        if error>1e-8:raise ValueError('Changed rest transform while attaching eye skeleton')
        receipts.append(dict(child=i,parent=head,rest_matrix_max_error=float(error)))
    return receipts

def morph_accessor(asset,delta):
    a=np.asarray(delta,dtype='<f4')
    if a.ndim!=2 or a.shape[1]!=3 or not len(a) or not np.isfinite(a).all():
        raise ValueError('Morph requires finite Nx3 positions')
    moved=np.flatnonzero(np.any(a!=0,axis=1))
    if len(moved)>.55*len(a):return asset.add_array(a,'VEC3',True)
    entry=dict(componentType=5126,count=len(a),type='VEC3',min=a.min(0).tolist(),max=a.max(0).tolist())
    if len(moved):
        enc='<u2' if moved[-1]<65536 else '<u4'
        def view(arr):
            asset.blob.extend(b'\0'*(-len(asset.blob)%4))
            v=dict(buffer=0,byteOffset=len(asset.blob),byteLength=arr.nbytes)
            asset.blob.extend(np.ascontiguousarray(arr).tobytes())
            views=asset.doc.setdefault('bufferViews',[]);views.append(v)
            return len(views)-1
        entry['sparse']=dict(count=len(moved),indices=dict(bufferView=view(moved.astype(enc)),componentType=5123 if enc=='<u2' else 5125),
                             values=dict(bufferView=view(a[moved])))
    axs=asset.doc['accessors'];axs.append(entry)
    return len(axs)-1

def map_fields(groups):
    fields={}
    for table in groups:
        for stage,controls in table.items():
            if stage not in STAGES:raise ValueError(f'Unknown evidence stage {stage}')
            for control,rows in controls.items():
                if control not in CORE+EXTRA:raise ValueError(f'Unknown expression control {control}')
                if not rows:continue
                name=control if stage=='corrected' else stage+'_'+control
                if name in fields:raise ValueError(f'Duplicate control provider {name}')
                fields[name]=rows
    return fields

def install(asset,fields):
    doc=asset.doc
    by_mesh=defaultdict(list)
    for name,rows in fields.items():
        for mi in sorted(set(mi for mi,pi in rows)):
            if name not in by_mesh[mi]:by_mesh[mi].append(name)
    active={}
    for mi,names in by_mesh.items():
        mesh=doc['meshes'][mi]
        primitives=mesh['primitives']
        count=len(primitives[0].get('targets',[]))
        if any(len(p.get('targets',[]))!=count for p in primitives):
            raise ValueError('Unequal source morph arity')
        old=mesh.setdefault('extras',{}).get('targetNames',[f'Original {i}' for i in range(count)])
        if len(old)!=count or set(old)&set(names):raise ValueError('Ambiguous morph names')
        names=sorted(names,key=lambda n:(next((i for i,s in enumerate(STAGES) if (s=='corrected' and '_' not in n) or n.startswith(s+'_')),9),
                (CORE+EXTRA).index(n.split('_')[-1])))
        for pi,p in enumerate(primitives):
            n=doc['accessors'][p['attributes']['POSITION']]['count']
            zeros=None
            for name in names:
                delta=fields[name].get((mi,pi))
                if delta is None or not np.any(delta):
                    if zeros is None:zeros=morph_accessor(asset,np.zeros((n,3),'f4'))
                    target=zeros
                else:
                    if np.shape(delta)!=(n,3):raise ValueError(f'{mi}/{pi} {name} has {np.shape(delta)}, expected {(n,3)}')
                    target=morph_accessor(asset,delta)
                p.setdefault('targets',[]).append({'POSITION':target})
        mesh['extras']['targetNames']=list(old)+names
        mesh['weights']=list(mesh.get('weights',[0.]*count))+[0.]*len(names)
        for ni,node in enumerate(doc['nodes']):
            if node.get('mesh')!=mi:continue
            if 'weights' in node:node['weights']=list(node['weights'])+[0.]*len(names)
            active[ni]=(list(old)+names,names)
            # Source animation channels retain their original stride and values.
            for anim in doc.get('animations',[]):
                for ch in anim['channels']:
                    if ch['target'].get('node')!=ni or ch['target']['path']!='weights':continue
                    samp=anim['samplers'][ch['sampler']].copy()
                    original=asset.array(samp['output']).reshape(-1,count)
                    padded=np.pad(original,((0,0),(0,len(names))))
                    samp['output']=asset.add_array(padded.ravel().astype('f4'),'SCALAR')
                    ch['sampler']=len(anim['samplers']);anim['samplers'].append(samp)
    return active

def add_clips(asset,active,enabled):
    doc=asset.doc;anims=doc.setdefault('animations',[])
    recipes={name:({name:1.},False) for name in CORE+EXTRA if name in enabled}
    if {'BlinkL','BlinkR'}<=enabled:recipes['Bilateral Blink']=({'BlinkL':1.,'BlinkR':1.},False)
    if {'BlinkL','BlinkR','JawAh'}<=enabled:recipes['Blink Jaw']=({'BlinkL':1.,'BlinkR':1.,'JawAh':1.},False)
    if {'JawAh','MBP'}<=enabled:recipes['Ah to MBP']=({'JawAh':1.,'MBP':1.},False)
    heads=[(i,n) for i,n in enumerate(doc['nodes']) if n.get('name','').lower() in ('cc_base_head','head','def-head','headmount')]
    if heads:
        recipes['Head Turn']=({},True)
        if 'GazeL' in enabled:recipes['Gaze Head Turn']=({'GazeL':.75},True)
        if {'BlinkL','BlinkR','JawAh','GazeL'}<=enabled:
            recipes['Blink Jaw Gaze Turn']=({'BlinkL':1.,'BlinkR':1.,'JawAh':.7,'GazeL':.65},True)
    times=np.array([0,.25,.5,.75,1],'f4')
    inp=asset.add_array(times,'SCALAR',True)
    doses=np.array([0,.5,1,.5,0],'f4')
    clips=[]
    for title,(controls,turn) in recipes.items():
        a={'name':'MW '+title,'channels':[],'samplers':[]}
        def channel(ni,path,accessor):
            idx=len(a['samplers']);a['samplers'].append({'input':inp,'output':accessor,'interpolation':'LINEAR'})
            a['channels'].append({'sampler':idx,'target':{'node':ni,'path':path}})
        for ni,(names,added) in active.items():
            node=doc['nodes'][ni];mesh=doc['meshes'][node['mesh']]
            if not set(controls)&set(names):continue
            values=np.tile(node.get('weights',mesh['weights']),(len(times),1)).astype('f4')
            for name,value in controls.items():
                if name not in names:continue
                dose=doses*value
                if title=='Ah to MBP':
                    dose=np.array([0.,1.,0.,.25,0.]) if name=='JawAh' else np.array([0.,0.,1.,.5,0.])
                values[:,names.index(name)]=dose
            channel(ni,'weights',asset.add_array(values.ravel(),'SCALAR'))
        if turn:
            ni,node=heads[0]
            if 'matrix' in node:raise ValueError('Head turn requires editable node TRS')
            base=Rotation.from_quat(node.get('rotation',[0,0,0,1]))
            # Convert world-up to the head rest frame; axis is local during animation.
            axis=np.linalg.solve(asset.world_matrix(ni)[:3,:3],[0.,1.,0.]);axis/=np.linalg.norm(axis)
            q=(base*Rotation.from_rotvec(doses[:,None]*axis*np.deg2rad(20))).as_quat()
            channel(ni,'rotation',asset.add_array(q.astype('f4'),'VEC4'))
        if a['channels']:
            anims.append(a);clips.append(a['name'])
    return clips

def set_weights(asset,values):
    found=set()
    for mesh in asset.doc['meshes']:
        names=mesh.get('extras',{}).get('targetNames',[])
        if not names:continue
        row=list(mesh.get('weights',[0.]*len(names)))
        for name,val in values.items():
            if name in names:
                if not (0<=val<=1):raise ValueError(f'Weight {name} outside [0,1]')
                row[names.index(name)]=float(val);found.add(name)
        mesh['weights']=row
    if set(values)-found:raise ValueError(f'Unavailable controls: {set(values)-found}')
    for n in asset.doc['nodes']:
        if 'weights' not in n or 'mesh' not in n:continue
        mesh=asset.doc['meshes'][n['mesh']];names=mesh.get('extras',{}).get('targetNames',[])
        for name,val in values.items():
            if name in names:n['weights'][names.index(name)]=float(val)
