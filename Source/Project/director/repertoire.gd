extends RefCounted
# Shared with the browser fitter. No external paths, scripts, or meshes in MWM1.
const Transfer=preload("res://director/motion_transfer.gd")
const FILE="res://director/motions.bin"
const SHA="d7090f919c03623caac67f822f9f5f6fde4fb4a87137169394bbdbb565ddeaf4"
const ROLES=["pelvis","spine","chest","neck","head","clavicle.L","upperarm.L","forearm.L","hand.L","thigh.L","shin.L","foot.L","toe.L","clavicle.R","upperarm.R","forearm.R","hand.R","thigh.R","shin.R","foot.R","toe.R"]
const PARENTS=[-1,0,1,2,3,2,5,6,7,0,9,10,11,2,13,14,15,0,17,18,19]
const GROUPS=["Locomotion","Traversal","Fantasy","Everyday","Acting","Cinematic","In place"]
static var bank=PackedByteArray()
static var entries=[]
static var start=0

static func register(actor,store):
 if actor.mapping.is_empty():return
 if bank.is_empty():
  if FileAccess.get_sha256(FILE)!=SHA:
   push_warning("Missing or damaged motion bank. Embedded clips remain available.")
   return
  bank=FileAccess.get_file_as_bytes(FILE)
  start=8+bank.decode_u32(4)
  entries=JSON.parse_string(bank.slice(8,start).get_string_from_utf8())
 for e in entries:
  var label="MW "+str(e.name)
  if actor.clips.has(label):continue
  actor.clips[label]=(e.frames-1.)/30.
  store.table[label]={"library":true,"frames":int(e.frames),"offset":int(e.offset),"group":e.group,"repeat":false,"held":false,"source":label,"tracks":22}
  store.sources[label]=label

static func create(actor,label,info):
 var m=actor.mapping
 var out=Animation.new()
 out.length=actor.clips[label]
 out.step=1./30.
 var n=int(info.frames)
 var pos=start+int(info.offset)
 var correction=[]
 for i in ROLES.size():correction.append(Quaternion.IDENTITY)
 # Map receiving A-pose axes to source T-pose, then undo the parent's correction.
 for a in [6,14]:
  var sign_x=1. if a==6 else -1.
  for j in [a,a+1]:correction[j]=Quaternion(m.rest[ROLES[j]],Vector3.RIGHT*sign_x).normalized()
  correction[a+2]=correction[a+1]
  for j in [a+3,a+4]:
   correction[j]=Quaternion(m.rest[ROLES[j]],Vector3(0,-1,-.019 if j==a+3 else -.083).normalized()).normalized()
 var xyz=bank.slice(pos,pos+12*n).to_float32_array()
 var qs=bank.slice(pos+12*n,pos+180*n)
 var root=PackedFloat32Array()
 root.resize(n*5)
 for k in n:
  var v=m.pelvis+Vector3(xyz[k*3],xyz[k*3+1],xyz[k*3+2])*m.height
  var t=k*5
  root[t]=k/30.
  root[t+1]=1.
  root[t+2]=v.x
  root[t+3]=v.y
  root[t+4]=v.z
 if not Transfer.write(out,Animation.TYPE_POSITION_3D,m.prefix+m.names.pelvis,root,n):return null
 for i in ROLES.size():
  var role=ROLES[i]
  var prefix=m.prefix+m.names[role]
  var pre=correction[PARENTS[i]].inverse() if i else Quaternion.IDENTITY
  var post=correction[i]
  var keys=PackedFloat32Array()
  keys.resize(n*6)
  for k in n:
   var p=(k*21+i)*8
   var q=Quaternion(qs.decode_s16(p),qs.decode_s16(p+2),qs.decode_s16(p+4),qs.decode_s16(p+6))
   q=(pre*q.normalized()*post).normalized()
   var t=k*6
   keys[t]=k/30.
   keys[t+1]=1.
   keys[t+2]=q.x
   keys[t+3]=q.y
   keys[t+4]=q.z
   keys[t+5]=q.w
  if not Transfer.write(out,Animation.TYPE_ROTATION_3D,prefix,keys,n):return null
  for rule in Transfer.HELPERS:
   var helper=rule[0]+role.right(2)
   if role.left(-2)==rule[1] and m.names.has(helper):
    if not Transfer.write(out,Animation.TYPE_ROTATION_3D,m.prefix+m.names[helper],Transfer.accent(keys,rule[2]),n):return null
 return out
