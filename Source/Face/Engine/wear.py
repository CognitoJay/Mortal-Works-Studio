"""Follow an animated head with independent, unweighted wearable nodes.

Never reparent, skin or overwrite a prop. Append complementary transform
channels only to the new dialogue take. Existing animation takes precedence.
"""
import numpy as np
from scipy.spatial.transform import Rotation,Slerp
from surface import column

def members(a,head,features):
    rows=features.get('evidence',{}).get('screens',[])
    if not rows:return
    masks={(r['mesh'],r['primitive']) for r in rows}
    nodes=a.doc['nodes']
    parents={ch:i for i,n in enumerate(nodes) for ch in n.get('children',[])}
    animated={c['target'].get('node') for clip in a.doc.get('animations',[])
              if not (clip.get('extras') or {}).get('mortalWorksDialogue')
              for c in clip['channels'] if c['target'].get('path') in ('translation','rotation','scale')}
    selected=[]
    for i,n in enumerate(nodes):
        if 'mesh' not in n or 'skin' in n or 'matrix' in n or n.get('children'):continue
        # A rigid track cannot move one material of a shared node.
        mesh=n['mesh']
        if not all((mesh,j) in masks for j,_ in enumerate(a.doc['meshes'][mesh]['primitives'])):continue
        j=i
        while j is not None and j!=head and j not in animated:j=parents.get(j)
        if j is not None:continue
        space=a.world_matrix(parents.get(i))[:3,:3]
        d=np.linalg.svd(space,compute_uv=False)
        if d.min()<1.e-10 or d.max()>d.min()*1.0001:continue
        selected.append(i)
    if selected:
        return dict(head=head,name=nodes[head].get('name',''),nodes=selected)

def evaluate(timeline,values,times,kind,method):
    span=len(timeline)
    sample=times.clip(timeline[0],timeline[-1])
    j=(np.searchsorted(timeline,sample,side='right')-1).clip(0,span-1)
    rotation=kind=='rotation'
    if method=='CUBICSPLINE':
        if span==1:base=np.broadcast_to(values[1],(len(sample),len(values[1])))
        else:
            # glTF stores separate incoming and outgoing derivatives.
            j=np.minimum(j,span-2)
            width=(timeline[j+1]-timeline[j])[:,None]
            u=(sample[:,None]-timeline[j,None])/width
            base=((1.-u)**2*((1.+2.*u)*values[3*j+1]+width*u*values[3*j+2])
                  +u**2*((3.-2.*u)*values[3*j+4]+width*(u-1.)*values[3*j+3]))
    elif method=='STEP' or span==1:base=values[j]
    elif rotation:return Slerp(timeline,Rotation.from_quat(values))(sample).as_matrix()
    else:
        j=np.minimum(j,span-2)
        t=((sample-timeline[j])/(timeline[j+1]-timeline[j]))[:,None]
        base=values[j]*(1.-t)+values[j+1]*t
    return Rotation.from_quat(base).as_matrix() if rotation else base

def follow(a,title,wear,duration):
    if not wear:return 0
    nodes=a.doc['nodes']
    head=wear['head']
    target=next(c for c in a.doc['animations'] if c.get('name')==title)
    parents={ch:i for i,n in enumerate(nodes) for ch in n.get('children',[])}
    chain=[]
    i=head
    while i is not None:
        chain.append(i);i=parents.get(i)
    tracks={};breaks=[]
    for c in target['channels']:
        goal=c['target']
        i,k=goal.get('node'),goal.get('path')
        if k not in ('translation','rotation','scale') or i not in chain:continue
        s=target['samplers'][c['sampler']]
        t=a.array(s['input']).ravel().astype('f8')
        values=column(a,s['output']).astype('f8')
        method=s.get('interpolation','LINEAR')
        tracks[i,k]=(t,values,method)
        breaks.append(t)
        if method=='STEP':breaks.append(np.nextafter(t[1:].astype('f4'),np.float32(0.)))
    if not tracks:return 0
    # A dense independent grid controls the error of arcs about the neck.
    # Preserve exact source key times and both sides of step discontinuities.
    count=max(1,min(250000,int(np.ceil(96*duration))))
    times=np.unique(np.concatenate([np.linspace(0.,duration,count+1),*breaks]).astype('f4'))
    if len(times)*len(wear['nodes'])>6000000:
        raise ValueError('Use a shorter dialogue section for this many separate wearable parts.')
    def pose(t):
        world=np.repeat(np.eye(4)[None,:,:],len(t),axis=0)
        for i in reversed(chain):
            n=nodes[i]
            if 'matrix' in n:
                world=world@np.array(n['matrix']).reshape(4,4).T
                continue
            def channel(k,default):
                if (i,k) in tracks:
                    tt,v,method=tracks[i,k]
                    return evaluate(tt,v,t,k,method)
                rest=np.asarray(n.get(k,default))
                return Rotation.from_quat(rest).as_matrix() if k=='rotation' else rest
            part=np.broadcast_to(np.eye(4),world.shape).copy()
            part[:,:3,3]=channel('translation',[0.,0.,0.])
            part[:,:3,:3]=channel('rotation',[0.,0.,0.,1.])*channel('scale',[1.,1.,1.]).reshape(-1,1,3)
            world=world@part
        return world@np.linalg.inv(a.world_matrix(head))
    delta=np.concatenate([pose(t.astype('f8')) for t in np.array_split(times,1+len(times)//16000)])
    if np.max(abs(delta-np.eye(4)))<1.e-8:return 0
    # Follow a rigid pivot and a uniform scale. Nonuniform inherited scale
    # may shear a loose mesh, which is not representable by a glTF TRS.
    linear=delta[:,:3,:3]
    scale=np.sqrt(np.sum(linear**2,axis=(1,2))/3.)
    if np.min(scale)<1.e-8:return 0
    normal=linear/scale[:,None,None]
    if np.max(abs(normal.transpose(0,2,1)@normal-np.eye(3)))>1.e-4 or np.min(np.linalg.det(normal))<.999:return 0
    shared={};clock=None
    def add(idx,path,points,rest):
        nonlocal clock
        if np.max(abs(points-rest))<1.e-8:return
        if clock is None:clock=a.add_array(times,'SCALAR',True)
        points=points.astype('f4')
        key=(path,points.tobytes())
        if key not in shared:
            values=a.add_array(points,'VEC4' if path=='rotation' else 'VEC3')
            shared[key]=len(target['samplers'])
            target['samplers'].append(dict(input=clock,output=values,interpolation='LINEAR'))
        target['channels'].append(dict(sampler=shared[key],target=dict(node=idx,path=path)))
    size=len(target['channels'])
    for ni in wear['nodes']:
        n=nodes[ni]
        origin=np.asarray(n.get('translation',[0.,0.,0.]))
        initial=np.asarray(n.get('rotation',[0.,0.,0.,1.]))
        factors=np.asarray(n.get('scale',[1.,1.,1.]))
        space=a.world_matrix(parents.get(ni))
        local=np.linalg.inv(space)@delta@space
        diff=local[:,:3,:3]
        xyz=diff@origin+local[:,:3,3]
        rotations=Rotation.from_matrix((diff/scale[:,None,None])@Rotation.from_quat(initial).as_matrix()).as_quat()
        rotations[1:]*=np.cumprod(np.where((rotations[1:]*rotations[:-1]).sum(1)<0,-1.,1.))[:,None]
        add(ni,'translation',xyz,origin)
        add(ni,'rotation',rotations,initial)
        add(ni,'scale',scale[:,None]*factors,factors)
    return len(target['channels'])-size
