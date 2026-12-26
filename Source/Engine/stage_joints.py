"""Shared studio math, fitted skeletons and two-link IK, in metres, Y up, actor faces +Z."""
from pathlib import Path
from functools import lru_cache
from zipfile import ZipFile
from scipy.spatial.transform import Rotation
from scipy.interpolate import CubicSpline, PchipInterpolator
from scipy.ndimage import gaussian_filter1d as blur
import json,struct,hashlib,sys
import numpy as np
BASE=Path(__file__).resolve().parents[1]
STUDIO=BASE/'Studio'
QA=BASE/'QA'
X,Y,Z=I=np.eye(3)
def digest(path):
 with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def glb(b):
 magic,version,size,n,kind=struct.unpack('<4sIII4s',b[:20])
 assert magic==b'glTF' and version==2 and size==len(b) and kind==b'JSON'
 d=json.loads(b[20:20+n])
 return d,memoryview(b)[28+n:]
def read(d,bin,i):
 a=d['accessors'][i]
 v=d['bufferViews'][a['bufferView']]
 dtype=np.dtype({5121:'u1',5123:'<u2',5125:'<u4',5126:'<f4'}[a['componentType']])
 dim={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}[a['type']]
 return np.ndarray((a['count'],dim),dtype,bin,v.get('byteOffset',0)+a.get('byteOffset',0),strides=(v.get('byteStride',dim*dtype.itemsize),dtype.itemsize))
def dot(a,b):return np.sum(a*b,axis=-1)
def length(a):return np.sqrt(dot(a,a))
def unit(a):
 a=np.asarray(a)
 return a/np.maximum(length(a)[...,None],1e-12)
def apply(r,v):return np.einsum('...ij,...j->...i',r,v)
def transpose(m):return np.swapaxes(m,-1,-2)
def col(a):return np.asarray(a)[...,None]
def mix(a,b,t):return a+col(t)*(b-a)
def smooth(a,b,t):
 f=np.clip((t-a)/(b-a),0.,1.)
 return f*f*(3-2*f)
def rotation(v):
 v=np.asarray(v)
 return Rotation.from_rotvec(v.reshape(-1,3)).as_matrix().reshape(v.shape[:-1]+(3,3))
def turn(axis,degrees):return rotation(np.deg2rad(col(degrees))*axis)
def log(r):
 shape=r.shape
 return Rotation.from_matrix(np.ascontiguousarray(r.reshape(-1,3,3))).as_rotvec().reshape(shape[:-2]+(3,))
def quat(m):
 q=Rotation.from_matrix(np.ascontiguousarray(m).reshape(-1,3,3)).as_quat().reshape(m.shape[:-2]+(4,))
 return continuous(q)
def matrix(q):
 return Rotation.from_quat(q.reshape(-1,4)).as_matrix().reshape(q.shape[:-1]+(3,3))
def continuous(q):
 if len(q.shape)<=1:return q
 q=q.copy()
 q[1:]*=col(np.cumprod(np.where(dot(q[:-1],q[1:])<0.,-1.,1.),axis=0))
 return q
def slerp(a,b,t):return rotation(log(b@transpose(a))*col(t))@a
def swing(a,b):
 a,b=unit(a),unit(b)
 c=np.cross(a,b)
 s=length(c)
 d=dot(a,b)
 axis=unit(c)
 # Resolve exact antiparallel vectors deterministically.
 rare=(d<0)&(s<1e-9)
 if np.any(rare):
  axis=np.where(rare[...,None],unit(np.cross(a,np.where((np.abs(a[...,0])<.85)[...,None],X,Y))),axis)
 return rotation(col(np.arctan2(s,d))*axis)
def frame(y,x):
 y=unit(y)
 z=unit(np.cross(x,y))
 x=np.cross(y,z)
 return np.stack(np.broadcast_arrays(x,y,z),axis=-1)
def keyed(t,pairs,monotone=False):
 x,y=zip(*pairs)
 return (PchipInterpolator(x,y,axis=0) if monotone else CubicSpline(x,y,bc_type='clamped',axis=0))(np.clip(t,x[0],x[-1]))
SIDE=['.L','.R']
FINGERS=['thumb','index','middle','ring','pinky']
MAP={'pelvis':'Hips','spine':'Spine','chest':'Chest','upper_chest':'UpperChest','neck':'Neck','head':'Head'}
PARTS=dict(clavicle='Shoulder',upperarm='UpperArm',forearm='LowerArm',hand='Hand',thigh='UpperLeg',shin='LowerLeg',foot='Foot',toe='Toes')
for side in SIDE:
 MAP.update({k+side:('Left' if side=='.L' else 'Right')+v for k,v in PARTS.items()})
def glb_rest(d):
 q={}
 parent={}
 def visit(i,par,t):
  n=d['nodes'][i]
  if 'skin' in n:return
  name=n.get('name','')
  assert 'matrix' not in n and 'rotation' not in n and 'scale' not in n,(name,n.keys())
  q[name]=t+np.array(n.get('translation',[0.,0.,0.]))
  parent[name]=par
  for c in n.get('children',[]):visit(c,name,q[name])
 for i in d['scenes'][d.get('scene',0)]['nodes']:
  if 'mesh' not in d['nodes'][i]:visit(i,None,np.zeros(3))
 return q,parent
def soles(v,weights,names,bind):
 # Sample the loaded sole, including heels and toe tips. Keep this independent of the cape bbox.
 result={}
 for side in SIDE:
  colnames=['foot'+side,'toe'+side]
  flags=np.isin(names,colnames)
  s=weights[:,flags]
  mask=(s.sum(1)>.6)&(v[:,1]<bind['foot'+side][1]+.018)
  p=v[mask]
  assert len(p)>4
  result[side]=shoe(p,bind,side)
 return result
def shoe(p,b,s):
 foot=b['foot'+s]
 toe=b['toe'+s]
 if len(p)<4:
  return np.array([[foot[0],0.,foot[2]-.024],[toe[0],0.,toe[2]],[toe[0],.009,toe[2]+.045]])
 z=(p[:,2]-foot[2])/(toe[2]-foot[2])
 picks=[]
 for lo,hi in [(-5,.35),(.45,1.18),(1.18,3.)]:
  a=p[(lo<z)&(z<=hi)]
  if len(a)<2:
   picks.append((foot if lo<0 else toe)*[1,0,1]+(Z*.035+Y*.008 if lo>1 else 0.))
   continue
  k=a[:,1].min()
  u=a[a[:,1]<k+.008]
  picks.append([np.median(u[:,0]),k,np.percentile(u[:,2],15. if lo<0 else (85. if lo>1 else 50.))])
 return np.array(picks)
def native(k):
 path=STUDIO/'Cast'/(k+'.glb')
 data,buf=glb(path.read_bytes())
 bind,par=glb_rest(data)
 actual={v:i for i,v in MAP.items()} if 'Hips' in bind else {}
 # The built-in Creator uses Pelvis and Foot.L, while the imported
 # humanoid profile uses Hips and LeftFoot. Translate role names only.
 # The original key is recovered by self.actual when exporting channels.
 if 'Pelvis' in bind and 'Foot.L' in bind and 'Hips' not in bind:
  roles_by_name={role.casefold():role for role in MAP}
  actual={name:roles_by_name[name.casefold()] for name in bind if name.casefold() in roles_by_name}
 roles={a:actual.get(a,a) for a in bind}
 model={roles[n]:p for n,p in bind.items()}
 parents={roles[n]:roles[p] if p else None for n,p in par.items()}
 skin=data['skins'][0]
 ids=np.array([roles[data['nodes'][i]['name']] for i in skin['joints']])
 points={s:[] for s in SIDE}
 floor=1000.
 for m in data['meshes']:
  for a in m['primitives']:
   attr=a['attributes']
   if 'JOINTS_0' not in attr:continue
   v=read(data,buf,attr['POSITION'])
   floor=min(floor,float(v[:,1].min()))
   if v[:,1].min()>.24:continue
   j=read(data,buf,attr['JOINTS_0'])
   w=read(data,buf,attr['WEIGHTS_0'])
   for side in SIDE:
    f=np.flatnonzero(np.isin(ids,['toe'+side,'foot'+side]))
    pick=(v[:,1]<.21)&((w*np.isin(j,f)).sum(1)>.45)
    if pick.any():points[side].append(v[pick].copy())
 soles={s:shoe(np.concatenate(points[s]) if points[s] else [],model,s) for s in SIDE}
 return model,parents,{b:a for a,b in roles.items()},soles,floor
class StageRig:
 def __init__(self,key):
  self.key=key
  self.bind,self.parent,self.actual,self.sole,self.floor=native(key)
  self.prepare()
 def prepare(self):
  self.offset={n:p-self.bind.get(self.parent[n],np.zeros(3)) for n,p in self.bind.items()}
  self.fingers='index1.L' in self.bind
  self.upper='upper_chest' in self.bind
  self.stride=np.mean([length(self.offset['shin'+s])+length(self.offset['foot'+s]) for s in SIDE])/.82979
  self.hip=self.bind['pelvis']
  self.center=np.mean([self.bind['foot'+s] for s in SIDE],axis=0)*[1.,0.,1.]
  self.digits={}
  for side in SIDE:
   if self.fingers:self.digits[side]=palm(self.bind,side)
def palm(b,side):
 return frame(b['middle1'+side]-b['hand'+side],b['index1'+side]-b['pinky1'+side])
class Pose:
 """Store world-space bone rotations about each joint; derive local rotations only at serialization."""
 def __init__(self,rig,n):
  self.rig=rig
  self.t=np.zeros((n,3))+rig.hip
  self.r={}
  self.extra={}
  self.frames=n
  self.stride=0.
  self.loop=False
  self.source=''
 def clone(self):
  p=Pose(self.rig,self.frames)
  p.t=self.t.copy()
  p.r={n:v.copy() for n,v in self.r.items()}
  p.extra={n:v.copy() for n,v in self.extra.items()}
  p.stride=self.stride
  p.loop=self.loop
  p.source=self.source
  return p
 def rot(self,n):
  while n and n not in self.r:n=self.rig.parent[n]
  return self.r[n] if n else I
 def point(self,n,cache=None):
  if n=='pelvis':return self.t
  if cache is None:cache={}
  if n not in cache:
   par=self.rig.parent[n]
   rel=self.rig.offset[n]+self.extra.get(n,0.)
   cache[n]=rel if not par else self.point(par,cache)+apply(self.rot(par),rel)
  return cache[n]
 def local(self,n):
  return transpose(self.rot(self.rig.parent[n]))@self.rot(n)
 def ground(self,side):
  a,b='foot'+side,'toe'+side
  heel,ball,tip=self.rig.sole[side]
  bind=self.rig.bind
  pa=self.point(a);pb=self.point(b)
  return np.stack([pa+apply(self.rot(a),heel-bind[a]),pb+apply(self.rot(b),ball-bind[b]),pb+apply(self.rot(b),tip-bind[b])],axis=-2)
 def skin(self,names):
  cache={}
  rot=np.stack([np.broadcast_to(self.rot(n),(self.frames,3,3)) for n in names],axis=1)
  pos=np.stack([np.broadcast_to(self.point(n,cache),(self.frames,3)) for n in names],axis=1)
  return rot,pos-apply(rot,np.stack([self.rig.bind[n] for n in names]))
def fit_limb(a,b,c,src,pole):
 """Solve a hinged two-segment chain in the plane nearest the source elbow or knee."""
 v=src-a
 d=np.maximum(length(v),1e-7)
 u=v/col(d)
 x=length(b-a);y=length(c-b)
 radius=np.clip(d,abs(x-y)+.00003,x+y-.000025)
 h=(radius**2+x*x-y*y)/(2*radius)
 r=np.sqrt(np.maximum(0.,x*x-h*h))
 normal=pole-col(dot(pole,u))*u
 fallback=np.where(col(abs(u[...,1])<.90),Y,Z)
 normal=np.where(col(length(normal)<1.e-6),fallback-col(dot(fallback,u))*u,normal)
 return a+col(h)*u+col(r)*unit(normal),a+col(radius)*u
def reach(p,side,target,pole=None,weight=1.,leg=False):
 chain=('thigh','shin','foot') if leg else ('upperarm','forearm','hand')
 a,b,c=[x+side for x in chain]
 points={}
 origin=p.point(a,points)
 old=p.point(b,points);end=p.point(c,points)
 if pole is None:pole=old-origin
 joint,goal=fit_limb(origin,old,end,mix(end,target,weight),pole)
 # The child may still inherit its parent's orientation. Read both before mutating the chain.
 old_a,old_b=p.rot(a),p.rot(b)
 p.r[a]=swing(old-origin,joint-origin)@old_a
 p.r[b]=swing(end-old,goal-joint)@old_b
 return goal
def stabilize(p,goals,poles,ease=.98,slack=.0015):
 """Move the pelvis before extending a leg. Never change a limb's rest length or scale."""
 margin=np.zeros(p.frames)
 for s in SIDE:
  b=p.point('thigh'+s)
  v=goals[s]-b
  reach_len=length(p.rig.offset['shin'+s])+length(p.rig.offset['foot'+s])-slack
  limit=np.sqrt(np.maximum(reach_len**2-v[:,0]**2-v[:,2]**2,0.))
  margin=np.maximum(margin,np.where(v[:,1]<-.25,np.minimum(.12,-v[:,1]-limit),0.))
 drop=np.maximum(margin,blur(margin,1.05,mode='wrap' if p.loop else 'nearest'))
 p.t[:,1]-=drop*ease
 for s in SIDE:reach(p,s,goals[s],poles[s],leg=True)
def hand_pose(p,side,fold,fan=0.,thumb=None):
 """Curl *from this hand's authored rest*. A glove can be half-closed before any pose is applied."""
 rig=p.rig
 if not rig.fingers:return
 b=rig.bind
 palm_axes=rig.digits[side]
 sign=1 if side=='.L' else -1
 for i,f in enumerate(['index','middle','ring','pinky']):
  rot=p.r['hand'+side]
  for j in [1,2,3]:
   n=f+str(j)+side
   r0=b[f+str(j+1)+side]-b[n] if j<3 else b[n]-b[f+'2'+side]
   d=palm_axes.T@r0
   rest=np.degrees(np.arctan2(-sign*d[2],d[1]))
   amount=fold if np.ndim(fold)<2 else fold[:,i]
   angle=(5.+i*2.,15.+i*4.,24.+i*4.)[j-1]+np.asarray(amount)*((69.,145.,203.)[j-1]-(6.,15.,24.)[j-1])
   spread=np.asarray(fan)*[10.,3.,-4.,-13.][i]
   p.r[n]=rot@turn(palm_axes[:,2],-spread*(1.-.72*np.asarray(amount)))@turn(palm_axes[:,0],-sign*(angle-rest))
 if thumb is None:thumb=np.mean(fold,axis=-1) if np.ndim(fold)>1 else fold
 # Bring the thumb across the proximal fingers, clear of the curled fingertips.
 for j,angle in enumerate([31.,51.,64.],1):
  n='thumb'+str(j)+side
  amount=np.asarray(thumb)
  p.r[n]=p.r['hand'+side]@turn(palm_axes[:,1],sign*amount*angle)@turn(palm_axes[:,2],amount*(11.+j*6.)-6.)
def spring(values,sigma,loop):
 if not loop:return blur(values,sigma,axis=0,mode='nearest')
 a=blur(values[:-1],sigma,axis=0,mode='wrap')
 return np.concatenate((a,a[:1]))
def accessories(p):
 rig=p.rig
 for s in SIDE:
  for name,body,pct in [('elbowSupport','forearm',.5),('shoulderSupport','upperarm',.48),('kneeSupport','shin',.5),('kneeQuarterSupport','shin',.25),('kneeThreeQuarterSupport','shin',.75)]:
   if name+s in rig.bind:
    p.r[name+s]=slerp(p.rot(rig.parent[body+s]),p.rot(body+s),pct)
  if 'wristRoll'+s in rig.bind:
   axis=unit(rig.offset['hand'+s])
   twist=dot(log(p.local('hand'+s)),axis)
   p.r['wristRoll'+s]=p.rot('forearm'+s)@rotation(axis*col(twist*.68))
 if rig.key!='ice':return
 # Armour is hinged at the shoulder. The mantle hangs from the clasp, not the elbow.
 p.r['Crest']=slerp(p.rot('clavicle.L'),p.rot('upperarm.L'),.39)
 hip=p.r['pelvis'];chest=p.r['chest']
 def lag(m,delay):
  trail=spring(continuous(quat(m)),1.8,p.loop)
  if p.loop:trail=np.concatenate((np.roll(trail[:-1],delay,axis=0),np.roll(trail[:-1],delay,axis=0)[:1]))
  else:trail=trail[np.maximum(np.arange(len(trail))-delay,0)]
  return matrix(trail)
 def flat(rot):
  f=apply(rot,Z)
  return turn(Y,np.rad2deg(np.arctan2(f[:,0],f[:,2])))
 base=lag(flat(hip),3)
 p.r['Mantle']=slerp(lag(flat(chest),2),chest,.21)@turn(X,7.0)
 sway=spring(p.t,2.3,p.loop)-p.t
 for label,s in zip(('SkirtL','SkirtR','SkirtC'),['.L','.R',None]):
  offset=rig.offset[label]
  root=p.t+apply(hip,offset)
  lift=np.maximum(0.,rig.bind[label][1]-root[:,1])
  if s:
   lead=p.point('foot'+s)-p.t-(rig.bind['foot'+s]-rig.hip)
   delta=spring(lead,2.3,p.loop)
   motion=delta*[.52,0.,.56]+sway*.68
   motion[:,1]=lift+np.maximum(0.,delta[:,1])*.32
   motion[:,2]-=.028
   r=slerp(base,flat(hip),.46)
  else:
   r=base
   motion=sway*1.12
   motion[:,1]=lift+.006
   motion[:,2]-=.042+np.minimum(abs(sway[:,2]),.05)
  p.r[label]=r
  p.extra[label]=apply(transpose(hip),motion)
def tracks(p):
 n=p.frames
 def expand(v):return np.broadcast_to(v,(n,v.shape[-1])).astype('<f4')
 yield 'pelvis','translation',expand(p.t-p.rig.bind.get(p.rig.parent['pelvis'],np.zeros(3)))
 for joint in p.rig.bind:
  if joint in p.r:
   yield joint,'rotation',expand(quat(p.local(joint)))
  if joint in p.extra:yield joint,'translation',expand(p.extra[joint]+p.rig.offset[joint])
