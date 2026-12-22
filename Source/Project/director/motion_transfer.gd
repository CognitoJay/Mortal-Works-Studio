extends RefCounted
# Transfer only between known, aligned A-pose skeletons. Never import a source
# mesh, shape channel, script, player method, scale or arbitrary node path.
const TORSO={"Hips":"pelvis","Spine":"spine","Chest":"chest","UpperChest":"upper_chest","Neck":"neck","Head":"head"}
const CLASSIC={"pelvis":"Pelvis","spine":"Spine","chest":"Chest","neck":"Neck","head":"Head","upperarm":"UpperArm","forearm":"Forearm","hand":"Hand","clavicle":"Clavicle","thigh":"Thigh","shin":"Shin","foot":"Foot","toe":"Toe"}
const ARMS={"Shoulder":"clavicle","UpperArm":"upperarm","LowerArm":"forearm","Hand":"hand","UpperLeg":"thigh","LowerLeg":"shin","Foot":"foot","Toes":"toe"}
const HELPERS=[["elbowSupport","forearm",.5],["kneeSupport","shin",.5],["shoulderSupport","upperarm",.5],["kneeQuarterSupport","shin",.25],["kneeThreeQuarterSupport","shin",.75]]
const MAX_TRANSFERS=16

static func safe_title(title):
 if not title is String or title.strip_edges().is_empty() or title.length()>80:return false
 for bad in [":","/","\\","[","]",",","\"",".."]:
  if bad in title:return false
 return true

static func profile(person):
 if not person.direction.skeleton or not person.player.has_animation_library(""):return {}
 var sk=person.direction.skeleton
 var base=person.player.get_node_or_null(person.player.root_node)
 if not base or not base.is_ancestor_of(sk):return {}
 var axes=(person.body.global_transform.affine_inverse()*sk.global_transform).basis.orthonormalized()
 if not axes.is_equal_approx(Basis.IDENTITY):return {}
 var names={}
 var ids={}
 var fitted=sk.find_bone("pelvis")>=0
 var classic=sk.find_bone("Pelvis")>=0 and sk.find_bone("WaistShape")>=0 and sk.find_bone("HipShape")>=0
 var atelier=fitted and sk.find_bone("sweep.L")>=0
 for key in TORSO:
  var role=TORSO[key]
  if role=="upper_chest" and (classic or (fitted and not atelier)):continue
  names[role]=CLASSIC[role] if classic else (role if fitted else key)
 var digits=0
 for side in ["L","R"]:
  var tag="."+side
  for part in ARMS:
   var role=ARMS[part]+tag
   names[role]=CLASSIC[ARMS[part]]+tag if classic else (role if fitted else ("Left" if side=="L" else "Right")+part)
  if fitted:
   for digit in ["thumb","index","middle","ring","pinky"]:
    for j in range(1,4):
     var role=digit+str(j)+tag
     if sk.find_bone(role)>=0:
      names[role]=role
      digits+=1
   for rule in HELPERS:
    var role=rule[0]+tag
    if sk.find_bone(role)>=0:names[role]=role
 var paths={}
 for role in names:
  var id=sk.find_bone(names[role])
  if id<0 or not sk.get_bone_rest(id).basis.is_equal_approx(Basis.IDENTITY):return {}
  ids[role]=id
  paths[str(base.get_path_to(sk))+":"+names[role]]=role
 for side in [".L",".R"]:
  for pair in [["upperarm","clavicle"],["forearm","upperarm"],["hand","forearm"],["shin","thigh"],["foot","shin"]]:
   if sk.get_bone_parent(ids[pair[0]+side])!=ids[pair[1]+side]:return {}
 if sk.get_bone_parent(ids.head)!=ids.neck or sk.get_bone_parent(ids.chest)!=ids.spine:return {}
 var origin=sk.get_bone_rest(ids.pelvis).origin
 var height=sk.get_bone_global_rest(ids.pelvis).origin.y
 if height<=.1 or height>5.:return {}
 var rest={}
 for side in [".L",".R"]:
  for pair in [["upperarm","forearm"],["forearm","hand"],["thigh","shin"],["shin","foot"]]:
   var axis=sk.get_bone_global_rest(ids[pair[1]+side]).origin-sk.get_bone_global_rest(ids[pair[0]+side]).origin
   if not axis.is_finite() or axis.length()<.0001:return {}
   rest[pair[0]+side]=axis.normalized()
 return {"paths":paths,"prefix":str(base.get_path_to(sk))+":","names":names,"height":height,"pelvis":origin,"digits":digits==30,
  "rest":rest,"classic":classic,"atelier":atelier}

static func channels(a,b,label):
 if a.mapping.is_empty() or b.mapping.is_empty() or not a.clips.has(label) or a.transferred.has(label):return {}
 if not a.bank.attach(a,label):return {}
 var src=a.player.get_animation(label)
 var mapped={}
 var total=0
 for track in src.get_track_count():
  var kind=src.track_get_type(track)
  if kind!=Animation.TYPE_ROTATION_3D and kind!=Animation.TYPE_POSITION_3D:continue
  var path=str(src.track_get_path(track))
  if not a.mapping.paths.has(path):continue
  var role=a.mapping.paths[path]
  if role not in b.mapping.names and role!="upper_chest":continue
  if kind==Animation.TYPE_POSITION_3D:
   if role!="pelvis":continue
   role="offset"
  if role in mapped or src.track_get_key_count(track)>108001:return {}
  total+=src.track_get_key_count(track)
  if total>6800000:return {}
  mapped[role]=track
 return mapped

static func options(a,b):
 var result=[]
 for name in a.clips:
  if name in a.bank.table:
   if a.mapping.is_empty() or b.mapping.is_empty():continue
   var info=a.bank.table[name]
   if info.get("paired",false) or info.get("library",false):continue
   var fingers=a.mapping.digits and b.mapping.digits
   result.append({"clip":name,"seconds":a.clips[name],"count":mini(int(info.tracks),b.mapping.names.size()+1),"fingers":fingers})
   continue
  var roles=channels(a,b,name)
  if roles.is_empty():continue
  var fingers=false
  for role in roles:
   if role.ends_with(".L") or role.ends_with(".R"):
    if role.left(-2).right(1).is_valid_int():fingers=true
  result.append({"clip":name,"seconds":a.clips[name],"count":roles.size(),"fingers":fingers})
 return result

static func reads(animation,track,n):
 var keys=animation.get("tracks/%d/keys"%track)
 if not keys is PackedFloat32Array or keys.size()!=n*animation.track_get_key_count(track):return PackedFloat32Array()
 return keys

static func write(out,kind,path,keys,count):
 if keys.is_empty():return false
 var dest=out.add_track(kind)
 out.track_set_path(dest,NodePath(path))
 out.set("tracks/%d/keys"%dest,keys)
 return out.track_get_key_count(dest)==count

static func accent(keys,amount):
 var out=keys.duplicate()
 for j in range(2,keys.size(),6):
  var q=Quaternion(keys[j],keys[j+1],keys[j+2],keys[j+3])
  if not q.is_finite() or q.length_squared()<.5:return PackedFloat32Array()
  q=Quaternion.IDENTITY.slerp(q.normalized(),amount)
  out[j]=q.x
  out[j+1]=q.y
  out[j+2]=q.z
  out[j+3]=q.w
 return out

# Align the bind directions before reusing a gesture across the 24-joint and anime rigs.
# C takes a receiving limb vector into the source rest axis. The local correction compensates
# for its parent's rotation, so a changed arm angle does not bend the elbow a second time.
static func aligned(a,b,roles):
 var correction={}
 if not (a.get("classic",false) or b.get("classic",false) or a.get("atelier",false) or b.get("atelier",false)):return correction
 for side in [".L",".R"]:
  for chain in [["upperarm","forearm","hand"],["thigh","shin","foot"]]:
   var previous=Quaternion.IDENTITY
   for key in chain:
    var node=key+side
    var now=Quaternion.IDENTITY
    if node not in roles:
     previous=Quaternion.IDENTITY
     continue
    if key=="hand":now=previous
    elif a.rest.has(node) and b.rest.has(node):
     var start=b.rest[node]
     var end=a.rest[node]
     if start.dot(end)>.53:now=Quaternion(start,end).normalized()
    if not now.is_equal_approx(Quaternion.IDENTITY) or not previous.is_equal_approx(Quaternion.IDENTITY):
     correction[node]=[previous.inverse(),now]
    previous=now
 return correction

static func adapt(a,b,label):
 var roles=channels(a,b,label)
 if roles.is_empty():return null
 var output=Animation.new()
 var src=a.player.get_animation(label)
 output.length=src.length
 output.step=src.step
 var correction=aligned(a.mapping,b.mapping,roles)
 var factor=b.mapping.height/a.mapping.height
 if not is_finite(factor) or factor<.33 or factor>3.:return null
 for role in roles:
  var track=roles[role]
  var count=src.track_get_key_count(track)
  var kind=src.track_get_type(track)
  var joint=role
  var keys=reads(src,track,5 if role=="offset" else 6)
  if keys.is_empty():return null
  if role=="offset":
   joint="pelvis"
   for j in range(2,keys.size(),5):
    var v=Vector3(keys[j],keys[j+1],keys[j+2])
    var next=b.mapping.pelvis+(v-a.mapping.pelvis)*factor
    if not next.is_finite():return null
    keys[j]=next.x
    keys[j+1]=next.y
    keys[j+2]=next.z
  elif role=="upper_chest" and not b.mapping.names.has("upper_chest"):
   if "chest" in roles:continue
   joint="chest"
  elif role=="chest" and "upper_chest" in roles and not b.mapping.names.has("upper_chest"):
   var second=roles.upper_chest
   for j in range(2,keys.size(),6):
    var q=Quaternion(keys[j],keys[j+1],keys[j+2],keys[j+3])
    q=(q*src.rotation_track_interpolate(second,keys[j-2])).normalized()
    keys[j]=q.x
    keys[j+1]=q.y
    keys[j+2]=q.z
    keys[j+3]=q.w
  if role in correction and kind==Animation.TYPE_ROTATION_3D:
   var pair=correction[role]
   for j in range(2,keys.size(),6):
    var q=Quaternion(keys[j],keys[j+1],keys[j+2],keys[j+3])
    if not q.is_finite() or q.length_squared()<.5:return null
    q=(pair[0]*q*pair[1]).normalized()
    keys[j]=q.x
    keys[j+1]=q.y
    keys[j+2]=q.z
    keys[j+3]=q.w
  if not write(output,kind,b.mapping.prefix+b.mapping.names[joint],keys,count):return null
  # Derived bend bones on a fitted rig use the same fractions as its rigger.
  for rule in HELPERS:
   if role.left(-2)!=rule[1]:continue
   var helper=rule[0]+role.right(2)
   if helper not in b.mapping.names or helper in roles:continue
   if not write(output,kind,b.mapping.prefix+b.mapping.names[helper],accent(keys,rule[2]),count):return null
 return output

static func install(a,b,ref):
 if not safe_title(ref.title) or a.digest!=ref.sha or b.clips.has(ref.title):return false
 var fitted=b.bank.same_performance(a.bank,ref.source)
 var anim
 if fitted!="":
  if not b.bank.attach(b,fitted):return false
  anim=b.player.get_animation(fitted).duplicate()
 else:anim=adapt(a,b,ref.source)
 if not anim:return false
 var lib=b.player.get_animation_library("")
 if lib.add_animation(ref.title,anim)!=OK:return false
 b.clips[ref.title]=anim.length
 b.transferred[ref.title]=ref.duplicate(true)
 if fitted in b.travel_scale:b.travel_scale[ref.title]=b.travel_scale[fitted]
 elif ref.source in a.travel_scale:b.travel_scale[ref.title]=a.travel_scale[ref.source]*b.mapping.height/a.mapping.height
 elif ref.source=="Walk" and a.stride>0.:b.travel_scale[ref.title]=a.stride*b.mapping.height/a.mapping.height
 if a.index.has(ref.source):b.index[ref.title]=a.index[ref.source].duplicate(true)
 return true

static func forget(actor,label):
 if not actor.transferred.has(label):return
 if actor.selected==label or actor.selected=="__transition__":
  actor.direction.clear()
  actor.clear_expression()
  actor.reset()
 actor.player.get_animation_library("").remove_animation(label)
 actor.transferred.erase(label)
 actor.clips.erase(label)
 actor.travel_scale.erase(label)
 actor.index.erase(label)
