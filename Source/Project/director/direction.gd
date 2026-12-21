extends RefCounted
# Shot direction is optional and evaluated after sampling the imported tracks.
# Preserve local rotations so even a held frame can be redirected or reset.
var skeleton:Skeleton3D
var neck=-1
var head=-1
var limbs=[]
var original=[]
var stature=0.
var rest_forward=Vector3.BACK

func setup(rigs):
 if rigs.size()!=1:return
 var r=rigs[0]
 for names in [
  ["neck","head","upperarm.L","forearm.L","hand.L","upperarm.R","forearm.R","hand.R"],
  ["Neck","Head","UpperArm.L","Forearm.L","Hand.L","UpperArm.R","Forearm.R","Hand.R"],
  ["Neck","Head","LeftUpperArm","LeftLowerArm","LeftHand","RightUpperArm","RightLowerArm","RightHand"]]:
  var ids=[]
  for label in names:ids.append(r.find_bone(label))
  if -1 in ids or r.get_bone_parent(ids[1])!=ids[0]:continue
  var y=r.get_bone_global_rest(ids[1]).origin.y
  if y<=.1:continue
  var usable=true
  for j in [2,5]:
   var upper=r.get_bone_global_rest(ids[j]).origin
   var wrist=r.get_bone_global_rest(ids[j+2]).origin
   var side=1. if j==2 else -1.
   if r.get_bone_parent(ids[j+1])!=ids[j] or r.get_bone_parent(ids[j+2])!=ids[j+1]:usable=false
   if (wrist.x-upper.x)*side<0. or upper.x*side<.04*y or upper.y-wrist.y<.07*y:usable=false
  if not usable:continue
  skeleton=r
  neck=ids[0]
  head=ids[1]
  limbs=[ids.slice(2,5),ids.slice(5,8)]
  stature=y
  rest_forward=r.get_bone_global_rest(head).basis.orthonormalized().inverse()*Vector3.BACK
  return

func clear():
 if original.is_empty():return
 for link in original:skeleton.set_bone_pose_rotation(link[0],link[1])
 original.clear()

func turn(joint,correction):
 # Convert a rotation in skeleton space into the parent's current frame.
 var parent=skeleton.get_bone_parent(joint)
 var prior=skeleton.get_bone_pose_rotation(joint)
 var q=Quaternion.IDENTITY if parent<0 else skeleton.get_bone_global_pose(parent).basis.orthonormalized().get_rotation_quaternion()
 original.append([joint,prior])
 skeleton.set_bone_pose_rotation(joint,(q.inverse()*correction*q*prior).normalized())

func aim(c,targets):
 if c.attention==-2 or c.focus<=.00001:return Vector2.ZERO
 var pose=skeleton.get_bone_global_pose(head)
 var target=skeleton.to_local(targets[c.attention])-pose.origin-Vector3.UP*stature*.036
 if target.length_squared()<.000001:return Vector2.ZERO
 var ray=target.normalized()
 var forward=(pose.basis*rest_forward).normalized()
 var yaw=atan2(ray.x,ray.z)
 # Soften near the blind spot behind a performer to avoid snapping 180 degrees.
 var weight=c.focus*(1.-smoothstep(2.15,3.11,absf(yaw)))
 var yaw_delta=clampf(yaw,-.97,.97)-atan2(forward.x,forward.z)
 var pitch_delta=asin(clampf(forward.y,-1.,1.))-clampf(asin(clampf(ray.y,-1.,1.)),-.48,.35)
 return Vector2(clampf(yaw_delta,-1.25,1.25),clampf(pitch_delta,-.61,.61))*weight

func direct(role_,targets,frame,i):
 if not skeleton:return
 var c=role_.cues[i]
 var gaze=aim(c,targets)
 var settle=c.relax
 if i>0 and c.blend>0 and frame<c.at+c.blend:
  var old=role_.cues[i-1]
  var t=smoothstep(c.at,c.at+c.blend,frame)
  gaze=aim(old,targets).lerp(gaze,t)
  settle=lerpf(old.relax,settle,t)
 if gaze.length_squared()>.000001:
  var axis=(skeleton.get_bone_global_pose(head).basis*rest_forward).normalized()
  var right=Vector3.UP.cross(axis)
  if right.length_squared()>.0001:
   var q=Quaternion(Vector3.UP,gaze.x)*Quaternion(right.normalized(),gaze.y)
   turn(neck,Quaternion.IDENTITY.slerp(q,.4))
   turn(head,Quaternion.IDENTITY.slerp(q,.6))
 if settle<.0001:return
 for arm in limbs:
  var shoulder=skeleton.get_bone_global_pose(arm[0]).origin
  var wrist=skeleton.get_bone_global_pose(arm[2]).origin
  var v=wrist-shoulder
  # Keep raised hands, reaches and inward gestures intact.
  var side=signf(shoulder.x)
  var amount=settle*smoothstep(.10,.23,-v.y/stature)*(1.-smoothstep(.08,.20,absf(v.z)/stature))
  if amount<.0001 or side*v.x<=0.:continue
  var slack=maxf(0.,side*wrist.x-stature*.164)
  var angle=clampf(atan2(slack,maxf(.0001,-v.y)),0.,.255)
  if angle<.0001:continue
  turn(arm[0],Quaternion(Vector3.BACK,-side*angle*amount))
  turn(arm[1],Quaternion(Vector3.RIGHT,-.16*amount))
