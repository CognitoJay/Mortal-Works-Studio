"""Optional weight support on a bone-free, static portrait with a wide base.

Keep the original position and expression arrays. A root joint leaves the
pedestal and shoulders in the source pose. A second, articulated head carries
the lips, internal mouth, blinks, gaze and all eye layers together.
"""
import numpy as np
from surface import smooth,extract,welded,edges,length
from head_motion import joint_plan

def support(parts,pts,f,pivot):
    """Blend along connected surfaces, limiting strain at long lever arms.

    Measure paths in units of the local lever length, so a distant shoulder
    needs a much longer transition than the narrow hinge of a metal neck.
    Bond coincident vertices at material, normal and UV boundaries.
    """
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import dijkstra
    rows=np.vstack(pts)
    first,ix=welded(rows,1.e-4)
    v=rows[first]
    x,y,z=v.T
    side=abs(x)
    level=float(f['mouth'][1])
    height=y-level
    machine=f['profile']=='robot'
    if machine:
        seeds=(height>=-19.)&(side<58.)
        seeds|=(height>=-27.)&(z>-23.)&(side<44.)
    else:
        # Keep the lower jaw, lips and inside of the mouth on one
        # joint even where top and bottom lips are separate islands.
        seeds=((height>-25.)&(side<35.)&(z>-25.))
        seeds|=(height>1.)&(side<39.)&(z>-54.)
        seeds|=(height>27.)&(side<58.)&(z>-82.)
        seeds|=(height>41.)&(side<80.)
    if np.sum(seeds)<60:return
    tri=[]
    offset=0
    for part in parts:
        tri.append(ix[offset+part.tri])
        offset+=len(part.xyz)
    i,j=edges(np.vstack(tri)).T
    r=np.maximum(length(v-pivot),4.)
    d=length(v[i]-v[j])/np.maximum(r[i],r[j])
    graph=csr_matrix((d,(i,j)),shape=(len(v),len(v)))
    dist=dijkstra(graph,directed=False,indices=np.flatnonzero(seeds),min_only=True)
    weight=smooth(1.-np.maximum(0.,dist-.025)/1.12)
    weight=weight[ix]
    return np.split(weight,np.cumsum([len(v) for v in pts])[:-1])

def apply(a,frame,f,source):
    doc=a.doc
    if doc.get('skins') or not doc.get('scenes') or len(doc['scenes'])!=1:return
    nodes=doc['nodes']
    roots=doc['scenes'][0].get('nodes',[])
    if not roots or len(nodes)!=len(roots) or len(nodes)>80:return
    if 'node' not in source or source['node'] not in roots:return
    if len({q.get('mesh') for q in nodes})!=len(nodes):return
    if any('mesh' not in n or set(n)&{'skin','children','matrix','rotation','translation','scale'} for n in nodes):return
    # Transform tracks authored on a regular mesh would be suppressed
    # by a new skin. Keep their original playback in that case.
    if any(ch['target'].get('path')!='weights' for clip in doc.get('animations',[]) for ch in clip.get('channels',[])):return
    if f.get('globes') or f.get('assembly'):return
    parts=extract(a,False)
    if any(set(a.primitive(*p.key)['attributes'])&{'JOINTS_0','WEIGHTS_0'} for p in parts):return
    if len(parts)!=sum(len(m['primitives']) for m in doc['meshes']):return
    pts=[frame.local(p.xyz) for p in parts]
    lo=np.min([v.min(0) for v in pts],0)
    hi=np.max([v.max(0) for v in pts],0)
    y=float(f['mouth'][1])
    depth=y-lo[1]
    if not 35.<depth<125. or max(abs(lo[0]),abs(hi[0]))>218. or hi[1]>180. or lo[2]<-210.:return
    base=np.vstack([v[(v[:,1]<y-23.)|(v[:,2]<-84.)] for v in pts])
    if len(base)<80:return
    if np.ptp(base[:,0])<124. and depth<78.:return
    if np.ptp(base[:,0])<72. and np.ptp(base[:,2])<51.:return
    node=nodes[source['node']]
    center=np.array([0.,y-26. if f['profile']=='robot' else y-9.,-46.])
    weights=support(parts,pts,f,center)
    if not weights or not any((mass<.025).sum()>52 for mass in weights):return
    # Everything tied to lip closure, eyes and the dental arch must move
    # with the face. The same rule applies to independent helper meshes.
    pivot=frame.world(center)
    root=len(nodes)
    head=root+1
    size=len(a.blob),len(doc['bufferViews']),len(doc['accessors'])
    binds=np.stack((np.eye(4),np.eye(4)))
    binds[1,:3,3]=-pivot
    inv=a.add_array(binds.transpose(0,2,1).reshape(-1,16),'MAT4')
    nodes.extend([dict(name='MW Portrait',children=[head]),dict(name='MW Head',translation=pivot.tolist())])
    roots.append(root)
    doc['skins']=[dict(name='MW Portrait',joints=[root,head],skeleton=root,inverseBindMatrices=inv)]
    rigid=still=0
    for part,v,mass in zip(parts,pts,weights):
        p=a.primitive(*part.key)
        if part.ni==source['node'] and part.pi!=source.get('primitive',0):
            if np.min(v[:,1])>y-36. and np.min(v[:,2])>-58. and max(abs(v[:,0]))<61.:
                mass[:]=1.
        mass[mass>1.-1.e-7]=1.
        mass[mass<1.e-7]=0.
        rigid+=int(np.sum(mass==1.))
        still+=int(np.sum(mass==0.))
        array=np.zeros((len(v),4),'f4')
        array[:,0]=mass;array[:,1]=1.-array[:,0]
        joints=np.zeros((len(v),4),'u1')
        joints[:,0]=mass>0
        p['attributes'].update(JOINTS_0=a.add_array(joints,'VEC4'),WEIGHTS_0=a.add_array(array,'VEC4'))
        nodes[part.ni]['skin']=0
    plan=joint_plan(a,frame,source,node)
    if plan and still>24:
        return dict(kind='bust',joint=head,anchor=root,stationary_rows=still,rigid_rows=rigid,
                    transition_rows=sum(len(v) for v in pts)-still-rigid,minimum_support=plan['support'])
    # Preserve the original scene for any incomplete support candidate.
    del nodes[root:];roots.pop()
    del doc['skins']
    for n in nodes:n.pop('skin',None)
    for p in parts:
        attr=a.primitive(*p.key)['attributes']
        del attr['WEIGHTS_0'],attr['JOINTS_0']
    del a.blob[size[0]:]
    del doc['bufferViews'][size[1]:]
    del doc['accessors'][size[2]:]
