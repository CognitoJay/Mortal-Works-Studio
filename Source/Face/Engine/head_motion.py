"""Optional head gestures. Keys live on a verified joint or independent head parts.

No rest nodes, mesh data or existing actions are edited. The body action list
stays independent of the new dialogue animation.
"""
import re,math
import numpy as np
from scipy.spatial.transform import Rotation
from surface import column,Frame,extract,smooth

GESTURE='@speech'

def clean_rotation(m):
    u,d,vt=np.linalg.svd(m)
    if min(d)<1.e-10 or max(d)>min(d)*1.021:return None
    return u@vt

def joint_plan(a,frame,src,node,neck=None):
    nodes=a.doc['nodes']
    skin=a.doc['skins'][node['skin']]
    vrm=a.doc.get('extensions',{})
    pinned=vrm.get('VRMC_vrm',{}).get('humanoid',{}).get('humanBones',{}).get('head',{}).get('node')
    for bone in vrm.get('VRM',{}).get('humanoid',{}).get('humanBones',[]):
        if bone.get('bone')=='head':pinned=bone.get('node')
    joints=skin['joints']
    candidates=[j for j in joints if pinned==j or
         re.search(r'(?:^|[.:_ /|]|mixamorig)head(?:[._]0?1)?$',nodes[j].get('name',''),re.I)]
    if pinned in candidates:candidates=[pinned]
    if len(candidates)!=1:return
    head=candidates[0] if neck is None else neck
    n=nodes[head]
    if 'matrix' in n or not n.get('name'):return
    owned={head}
    stack=[head]
    while stack:
        j=stack.pop()
        for child in nodes[j].get('children',[]):
            if child not in owned:stack.append(child);owned.add(child)
    parents={ch:i for i,obj in enumerate(nodes) for ch in obj.get('children',[])}
    basis=clean_rotation(a.world_matrix(parents.get(head))[:3,:3])
    if basis is None:return
    at=frame.local(a.world_matrix(head)[None,:3,3])[0]
    if abs(at[0])>71. or not -145.<at[1]<64. or not -200.<at[2]<135.:return
    attrs=a.primitive(node['mesh'],src.get('primitive',0))['attributes']
    if not {'WEIGHTS_0','JOINTS_0'}.issubset(attrs):return
    targets=np.array([j in owned for j in joints])
    mass=0.
    for i in range(2):
        j,w='JOINTS_'+str(i),'WEIGHTS_'+str(i)
        if j not in attrs or w not in attrs:break
        links=a.array(attrs[j]).astype(int)
        weights=column(a,attrs[w])
        mass=mass+(weights*targets[np.clip(links,0,len(targets)-1)]).sum(1)
    # Require actual influence on the expressive vertices, not just a bone name.
    prim=a.primitive(node['mesh'],src.get('primitive',0))
    mesh=a.doc['meshes'][node['mesh']]
    labels=mesh.get('extras',{}).get('targetNames',[])
    samples=[]
    for label in ('eyeBlinkLeft','eyeBlinkRight','mouthSmileLeft','mouthSmileRight','jawOpen'):
        if label not in labels:continue
        ref=prim['targets'][labels.index(label)]
        if 'POSITION' not in ref:continue
        delta=column(a,ref['POSITION'])
        distance=(delta*delta).sum(1)
        rows=distance>distance.max()*.13
        if rows.any():samples.append(float(np.mean(mass[rows])))
    if not samples:return
    if min(samples)<.91:
        # On a short neck the jaw may share a high fraction of neck weights.
        # Only pivot one link lower when the parent exclusively drives the head.
        parent=parents.get(head)
        if neck is not None or parent not in joints:return
        branch=nodes[parent]
        if 'neck' not in branch.get('name','').lower() or branch.get('children')!=[head]:return
        return joint_plan(a,frame,src,node,parent)
    return dict(kind='joint',nodes=[head],name=n['name'],basis=(basis.T@frame.axes).tolist(),
                initial=n.get('rotation',[0.,0.,0.,1.]),support=round(min(samples),4))

def identify(a,frame,f,source,parts=None):
    if not isinstance(source,dict) or type(source.get('node')) is not int:return
    if not 0<=source['node']<len(a.doc.get('nodes',[])):return
    nodes=a.doc['nodes']
    node=nodes[source['node']]
    if 'skin' in node:
        info=joint_plan(a,frame,source,node)
        if info and f.get('evidence',{}).get('screens'):
            from wear import members
            head=info['nodes'][0]
            # A neck-driven gesture may share chin weights. The wearable
            # still follows the actual skull during full-body actions.
            if 'neck' in nodes[head].get('name','').lower():
                children=nodes[head].get('children',[])
                if len(children)==1:head=children[0]
            props=members(a,head,f)
            if props:info['wear']=props
        return info
    # A bust can be a set of mesh leaves under an import carrier, including
    # one with a uniform mirrored scale. Preserve the complete parent chain.
    # A one-piece full body needs a head bone first.
    if a.doc.get('skins') or not a.doc.get('scenes'):return
    parents={ch:i for i,obj in enumerate(nodes) for ch in obj.get('children',[])}
    if parts is None:parts=extract(a,False)
    groups={}
    for part in parts:
        obj=nodes[part.ni]
        if obj.get('children') or 'matrix' in obj:return
        groups.setdefault(part.ni,[]).append(part)
    moving=[]
    y=float(f['mouth'][1])
    for ni,rows in groups.items():
        bounds=[]
        for piece in rows:
            v=frame.local(piece.xyz)
            bounds.append((v.min(0),v.max(0)))
        lo=np.min([b[0] for b in bounds],0)
        hi=np.max([b[1] for b in bounds],0)
        if hi[1]<y-12. or (lo[1]<y-45. and hi[1]<y+11.):
            continue
        if lo[1]<y-82. or max(abs(lo[0]),abs(hi[0]))>138. or hi[1]>204.:return
        moving.append(int(ni))
    if source['node'] not in moving or not moving or len(moving)>180:return
    pivot=frame.world(np.array([0.,y-17. if f['profile']=='robot' else y+6.,-35.]))
    containers={parents.get(i) for i in moving}
    spaces=[a.world_matrix(i) for i in containers]
    space=spaces[0]
    if any(not np.allclose(space,other,rtol=1.e-7,atol=1.e-8) for other in spaces[1:]):return
    basis=clean_rotation(space[:3,:3])
    if basis is None:return
    origin=np.linalg.solve(space[:3,:3],pivot-space[:3,3])
    return dict(kind='parts',nodes=moving,pivot=origin.tolist(),basis=(basis.T@frame.axes).tolist())

def plan(a):
    extras=a.doc.get('extras',{})
    build=extras.get('mortalWorksFaceBuild',{})
    if not build.get('features') or not isinstance(build.get('frame'),dict):return
    return identify(a,Frame.load(build['frame']),build['features'],extras.get('mortalWorksFace',{}).get('source_face'))

def beats(timing,visemes,profile,style):
    """Lead accents, settle through holds, release at phrase boundaries."""
    length=float(timing['duration'])
    count=max(3,math.ceil(length*30)+1)
    if count>6*60*60*30:raise ValueError('Use a shorter take for speech gestures.')
    times=np.linspace(0.,length,count)
    angles=np.zeros((count,3),float)
    env=np.asarray(timing.get('energy',[]),float)
    vowels={'AH','AE','EH','EE','IH','OH','OO','UH'}
    accents=[];phrases=[]
    for moment in visemes:
        a,b=float(moment['start']),float(moment['end'])
        at=(a+b)*.5
        name=moment['viseme']
        if name=='Neutral' or not 0.<=at<=length:continue
        if not phrases or a-phrases[-1][1]>.191:phrases.append([a,b])
        else:phrases[-1][1]=max(b,phrases[-1][1])
        if name not in vowels or b-a<.046:continue
        power=min(.99,.49+1.74*(b-a))
        if len(env):
            section=env[max(0,int(25*a)):max(0,int(25*b)+1)]
            if section.size:power=.28*power+.72*float(section.max())
        weight=.62*power+.38*min(1.,(b-a)/.167)
        if weight<.41 or at>length-.164:continue
        if not accents or at-accents[-1][0]>.792:accents.append((at,weight))
        elif weight>accents[-1][1]+.035:accents[-1]=(at,weight)
    def window(a,b):
        i,j=np.searchsorted(times,[a,b])
        return slice(i,j),times[i:j]
    # Spacing follows the actor's own line. A short release after the stressed
    # vowel avoids vibrating the head in time with every syllable.
    robot=profile=='robot'
    for i,(at,level) in enumerate(accents):
        s,t=window(at-.55,at+.78)
        k=(t-at)/( .87 if robot else 1.)
        lift=np.exp(-((k+.154)/.143)**2)
        nod=np.exp(-((k-.086)/.174)**2)
        settle=np.exp(-((k-.31)/.233)**2)
        amp=[1.,.62,.79,1.12,.67][i%5]*(.42+.58*level)
        angles[s,0]+=amp*(2.12*nod-1.57*lift-.41*settle)
        angles[s,2]+=amp*(.73 if i%2 else -.81)*np.exp(-((k-.04)/.231)**2)
    # Changes of intention turn the head a little. Smoothly blend targets,
    # including the entry and release, so scrub and loop endpoints agree.
    knots=[[0.,0.,0.]]
    for i,(a,b) in enumerate(phrases):
        if b-a<.165:continue
        j=max(1,round((b-a)/2.46))
        for k in range(j):
            idx=len(knots)-1
            at=a+(.31+k)*(b-a)/j
            if at<knots[-1][0]+.39:at=knots[-1][0]+.39
            if at>length-.26:continue
            yaw=[-1.76,2.87,1.14,-2.74,.58,2.39,-1.26][idx%7]
            tilt=[.68,-1.54,1.37,1.26,-1.48,.62][idx%6]
            knots.append([at,yaw,tilt])
    knots.append([length,0.,0.])
    for (a,x0,y0),(b,x1,y1) in zip(knots,knots[1:]):
        s,t=window(a,b)
        ease=smooth((t-a)/(b-a))
        angles[s,1]=x0+(x1-x0)*ease
        angles[s,2]+=y0+(y1-y0)*ease
    from scipy.ndimage import gaussian_filter1d
    angles=gaussian_filter1d(angles,1.47,axis=0,mode='nearest')
    angles*=smooth(times[:,None]/.257)*smooth((length-times[:,None])/.39)
    gain={'warm':1.13,'intent':.79}.get(style,1.)
    gain*={'animal':.74,'monster':.93,'robot':.94}.get(profile,1.)
    if style=='dramatic':
        # The pitch follows the stress. The slower yaw carries the intention.
        # Stay within a modest range even on a long snout or rigid shell.
        gain={'animal':.88,'monster':.94,'robot':1.08}.get(profile,1.)
        angles=np.tanh(angles*np.array([2.8,5.9,3.8]) / np.array([8.,17.,8.]))*np.array([8.,17.,8.])
    return times,angles*gain

def performance(info,result,profile):
    timing=result['timing']
    t,angles=beats(timing,result['visemes'],profile,timing.get('style','natural'))
    basis=np.array(info['basis'])
    spin=basis@Rotation.from_euler('xyz',angles,degrees=True).as_matrix()@basis.T
    if info['kind']=='joint':spin=spin@Rotation.from_quat(info['initial']).as_matrix()
    keys=Rotation.from_matrix(spin).as_quat()
    # Equivalent antipodal quaternions must not introduce a long spin.
    keys[1:]*=np.cumprod(np.where((keys[1:]*keys[:-1]).sum(1)<0,-1.,1.))[:,None]
    return np.column_stack((t,keys)).astype('f4')

def add(a,title,result,profile):
    info=plan(a)
    if not info:raise ValueError('A weighted head joint or an isolated head assembly is needed for speech gestures. Choose Face only or rig the body first.')
    keys=performance(info,result,profile)
    take=next(c for c in a.doc['animations'] if c.get('name')==title)
    if len(keys)*len(info['nodes'])>6000000:raise ValueError('Use a shorter gesture take on this assembly.')
    clock=a.add_array(keys[:,0],'SCALAR',True)
    shared={}
    def track(ni,path,data,shape,default):
        if np.max(abs(data-default))<1.e-8:return
        packed=data.astype('f4')
        key=path,packed.tobytes()
        if key not in shared:
            shared[key]=len(take['samplers'])
            take['samplers'].append(dict(input=clock,output=a.add_array(packed,shape),interpolation='LINEAR'))
        take['channels'].append(dict(sampler=shared[key],target=dict(node=ni,path=path)))
    start=len(take['channels'])
    if info['kind']=='joint':
        track(info['nodes'][0],'rotation',keys[:,1:],'VEC4',np.array(info['initial']))
    else:
        pivot=np.asarray(info['pivot'])
        turn=Rotation.from_quat(keys[:,1:])
        for ni in info['nodes']:
            n=a.doc['nodes'][ni]
            origin=np.asarray(n.get('translation',[0.,0.,0.]))
            q=np.asarray(n.get('rotation',[0.,0.,0.,1.]))
            rotations=(turn*Rotation.from_quat(q)).as_quat()
            translation=turn.apply(origin-pivot)+pivot
            track(ni,'translation',translation,'VEC3',origin)
            track(ni,'rotation',rotations,'VEC4',q)
    count=len(take['channels'])-start
    if not count:return None
    record=dict(action=title,mode='gesture',cycles=1,source_duration=float(result['timing']['duration']),
                duration=float(result['timing']['duration']),transform_tracks=count,carrier=info['kind'])
    take.setdefault('extras',{})['mortalWorksDialogue']=record
    return record
