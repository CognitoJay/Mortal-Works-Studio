"""Independent articulation readback on the GLB that will be delivered.

Measure actual exported POSITION targets on the original paired lips and
the visible speech hardware. No inference about how the face sounds or
about the artistic quality of an unseen angle is made from these samples.
"""
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.distance import pdist
from export_face import control_names
from performance import SPEECH,library,composed
from surface import length,mesh_matrix,weighted_position

def sample(a,frame,mi,pi,rows,poses):
    m=a.doc['meshes'][mi];prim=m['primitives'][pi]
    i=next(i for i,n in enumerate(a.doc['nodes']) if n.get('mesh')==mi)
    node=a.doc['nodes'][i];tr=mesh_matrix(a,i,node)
    v=weighted_position(a,node,m,prim)
    if rows is None:rows=np.arange(len(v))
    q=frame.local(v[rows]@tr[:3,:3].T+tr[:3,3])
    # Include rest for direct comparison of fixed and moving geometry.
    cube=np.broadcast_to(q,(len(poses)+1,*q.shape)).copy()
    local=tr[:3,:3].T@frame.axes/frame.scale
    for label,tar in zip(control_names(m),prim.get('targets',[])):
        if 'POSITION' not in tar:continue
        weights=np.array([p.get(label,0.) for p in poses])
        if not np.any(weights):continue
        displacement=a.array(tar['POSITION'])[rows]@local
        cube[1:]+=weights[:,None,None]*displacement
    return cube

def evaluate(a,frame,out,report):
    controls=report['controls']
    presets=library(controls)
    pairs=[composed(presets.get(k,{})) for k in SPEECH]
    supplied=report.get('oral_parts',[])
    head=report['source_face']
    mi=head['mesh'];pi=head['primitive']
    anatomy=report.get('anatomy',{})
    panel='voice_AH' in controls and 'surface' in anatomy
    animal=report['profile']=='animal'
    data=dict(mode='surface',available=sum(bool(row) for row in pairs),expected=len(SPEECH))
    probes=[]
    index={token:i+1 for i,token in enumerate(SPEECH)}
    mb=index['MBP'];ah=index['AH'];th=index['TH'];fv=index['FV']
    rails=next((out/name for name in ('Lips.npz','Contact.npz') if (out/name).is_file()),None)
    if rails:
        with np.load(rails,allow_pickle=False) as r:
            mi,pi=int(r['mesh']),int(r['primitive'])
            u,d=r['upper'],r['lower']
        tissue=sample(a,frame,mi,pi,np.r_[u,d],pairs)
        top,bottom=np.split(tissue,2,axis=1)
        difference=length(top-bottom)
        separation=float(difference[mb].max())
        travel=float(np.quantile(difference[ah],.9))
        data.update(mode='paired',stations=len(u),closed=bool(separation<=max(.045,.009*travel)),
                    opens=bool(travel>.65 and travel>separation+.49),
                    rest_gap=round(float(difference[0].max()),5),closed_gap=round(separation,6),
                    open_gap=round(travel,6))
        probes.append(tissue)
    if panel:
        display=sample(a,frame,head['mesh'],anatomy['surface'],None,pairs)
        probes.append(display)
        signal=display[1:]-display[:1]
        d=signal.reshape(len(signal),-1)
        dist=pdist(d)
        data.update(mode='display',patterns=len(np.unique(np.round(d,5),axis=0)),
                    active=int(np.count_nonzero(np.max(abs(d),axis=1)>1.e-5)),
                    separated=bool(dist.min()>.001))
    elif rails:
        def get(role):
            external=[r for r in supplied if r['role']==role]
            if external:
                sections=[sample(a,frame,r['mesh'],r['primitive'],slice(None,None,max(1,r['rows']//1800)),pairs)
                          for r in external]
                return np.concatenate(sections,axis=1)
            if role=='upper' and report.get('existing_teeth'):
                r=report['existing_teeth']
                return sample(a,frame,r['mesh'],r['primitive'],None,pairs)
            if role=='tongue' and animal and 'surface' in anatomy:
                return sample(a,frame,head['mesh'],anatomy['surface'],None,pairs)
            if 'primitive' not in anatomy:return
            select=slice(anatomy['tongue_start'],None) if role=='tongue' else slice(None,anatomy['lower_start'])
            if role=='upper' and not anatomy.get('lower_start'):return
            return sample(a,frame,anatomy['mesh'],anatomy['primitive'],select,pairs)
        tongue=get('tongue')
        if tongue is not None and tongue.shape[1]:
            probes.append(tongue)
            data['tongue_motion']=bool(np.max(length(tongue[th]-tongue[mb]))>.5)
        if not animal:
            cx=anatomy.get('incisor_frame',[np.median(top[0,:,0])])[0]
            near=abs(top[0,:,0]-cx)<4.3
            if near.any():
                if tongue is not None and tongue.shape[1]:
                    face=np.median(tissue[th,np.r_[near,near],2])
                    data['tip_past_lip']=round(float(tongue[th,:,2].max()-face),4)
                arch=get('upper')
                if arch is not None and arch.shape[1]:
                    gap=cKDTree(arch[fv]).query(bottom[fv,near])[0]
                    data['lip_to_incisors']=round(float(np.median(gap)),4)
    if not probes:
        count=a.doc['accessors'][a.primitive(mi,pi)['attributes']['POSITION']]['count']
        probe=sample(a,frame,mi,pi,slice(None,None,max(1,count//3600)),pairs)
        probes.append(probe)
    pose=np.concatenate(probes,axis=1)
    signatures=(pose[1:]-pose[:1]).reshape(len(pairs),-1)
    data['distinct']=len(np.unique(np.round(signatures,5),axis=0))
    data['moves']=bool(np.max(abs(signatures))>.005)
    data['review']=[]
    if data['available']!=len(SPEECH) or data['distinct']<len(SPEECH):data['review'].append('Speech poses')
    if rails and not data['closed']:data['review'].append('M, B and P')
    if rails and not data['opens']:data['review'].append('Open vowel')
    if panel and (not data['separated'] or data['active']<len(SPEECH)):data['review'].append('Signal display')
    if not panel and not rails:data['review'].append('Lip contact not measured')
    if not data.get('tongue_motion',True) or data.get('tip_past_lip',1.)<-.38:data['review'].append('TH')
    if data.get('lip_to_incisors',0.)>1.26:data['review'].append('F and V')
    if not data['moves']:data['review'].append('No measurable articulation')
    return data
