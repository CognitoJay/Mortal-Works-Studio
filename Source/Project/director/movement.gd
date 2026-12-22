extends RefCounted
# Local baked motion. Only clips identified by the build manifest can supply keys.
# The player path comes from the actor and bone names must exist in its own skeleton.
const Pins=preload("res://director/movement_pins.gd")
const Transfer=preload("res://director/motion_transfer.gd")
var data=PackedByteArray()
var offset=0
var table={}
var sources={}
var aliases={}
var feet={}
var floor_y=0.
var centre=Vector3.ZERO
var installed={}
var key=""

func open(actor,base,id,template_sha=""):
 if id not in Pins.BANKS:return true
 if actor.mapping.is_empty():return false
 var path=base.path_join("Movement/"+id+".mwbank")
 var bytes=FileAccess.get_file_as_bytes(path)
 if bytes.size()<64 or bytes.size()>33554432:return false
 var test=HashingContext.new()
 test.start(HashingContext.HASH_SHA256)
 test.update(bytes)
 if test.finish().hex_encode()!=Pins.BANKS[id] or bytes.slice(0,4).get_string_from_ascii()!="MWB1":return false
 var skip=bytes.decode_u32(4)+8
 if skip<12 or skip>=bytes.size():return false
 var meta=JSON.parse_string(bytes.slice(8,skip).get_string_from_utf8())
 if not meta is Dictionary or meta.get("version")!=1 or meta.get("actor")!=(actor.digest if template_sha=="" else template_sha):return false
 var library=actor.player.get_animation_library("")
 var changes=meta.alias
 for original in changes:
  if not library.has_animation(original) or library.has_animation(changes[original]):return false
 for label in meta.motion:
  var info=meta.motion[label]
  if not Transfer.safe_title(label) or (library.has_animation(label) and label not in changes):return false
  if info.frames<2 or info.frames>108001 or info.offset<0 or info.size<1 or skip+info.offset+info.size>bytes.size():return false
  if info.bytes<8 or info.bytes>33554432:return false
 for original in changes:
  var name=changes[original]
  library.rename_animation(original,name)
  if not library.has_animation(name):return false
  actor.clips[name]=actor.clips[original]
  if original=="Walk":actor.travel_scale[name]=actor.stride
  if original in actor.index:actor.index[name]=actor.index[original]
 for label in meta.motion:
  var info=meta.motion[label]
  actor.clips[label]=(info.frames-1.)/30.
  sources[info.source]=label
  if info.advance>.001:
   actor.travel_scale[label]=info.advance
   if label=="Walk":actor.stride=info.advance
 key=id
 aliases=changes
 table=meta.motion
 data=bytes
 offset=skip
 for side in meta.feet:
  feet[side]=[]
  for v in meta.feet[side]:feet[side].append(Vector3(v[0],v[1],v[2]))
 floor_y=meta.floor
 centre=Vector3(meta.center[0],0.,meta.center[2])
 return true

func attach(actor,label):
 if label not in table or label in installed:return true
 var info=table[label]
 if info.get("library",false):
  var clip=preload("res://director/repertoire.gd").create(actor,label,info)
  if not clip or actor.player.get_animation_library("").add_animation(label,clip)!=OK:return false
  installed[label]=true
  return true
 var start=offset+int(info.offset)
 var bytes=data.slice(start,start+int(info.size)).decompress(int(info.bytes),FileAccess.COMPRESSION_DEFLATE)
 if bytes.size()!=int(info.bytes):return false
 var n=bytes.decode_u32(0)+4
 var spec=JSON.parse_string(bytes.slice(4,n).get_string_from_utf8())
 if not spec is Array or spec.size()!=int(info.tracks):return false
 var sequence=Animation.new()
 sequence.length=actor.clips[label]
 sequence.step=1./30.
 var rig=actor.direction.skeleton
 for row in spec:
  var joint=row[0]
  if rig.find_bone(joint)<0:return false
  var cells=int(row[1])
  var count=int(row[2])
  if cells not in [3,4] or (count!=1 and count!=int(info.frames)):return false
  var end=n+(cells+2)*4*count
  if end>bytes.size():return false
  var keys=bytes.slice(n,end).to_float32_array()
  var kind=Animation.TYPE_ROTATION_3D if cells==4 else Animation.TYPE_POSITION_3D
  if not Transfer.write(sequence,kind,actor.mapping.prefix+joint,keys,count):return false
  n=end
 if n!=bytes.size():return false
 var lib=actor.player.get_animation_library("")
 if lib.add_animation(label,sequence)!=OK:return false
 installed[label]=true
 return true

func same_performance(other,label):
 if label not in other.table:return ""
 return sources.get(other.table[label].source,"")
