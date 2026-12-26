extends SkeletonModifier3D
## Non-destructive right-handed preview of Cael and Elara's native Greeting.
## The native local pose is restored by Godot after each skinning submission.
var desk_ref
var projected=[]
var valid=false
var count=0
func _process_modification_with_delta(_dt):
    valid=false
    var d=desk_ref.get_ref() if desk_ref else null
    if not d or not d.h.opened or d.mode!=3 or d.live.has_data or d.clip_name()!="Greeting":return
    var rig=get_skeleton()
    if not rig or rig.get_bone_count()!=24:return
    adjust(rig,d.time_now()/maxf(.001,d.duration()))
    projected.clear()
    for i in 24:projected.append(rig.global_transform*rig.get_bone_global_pose(i).origin)
    valid=true
    count+=1

func world_turn(rig,index,q):
    var parent=rig.get_bone_parent(index)
    var rot=rig.get_bone_global_pose(parent).basis.get_rotation_quaternion()
    var local=rig.get_bone_pose_rotation(index)
    rig.set_bone_pose_rotation(index,(rot.inverse()*q*rot*local).normalized())

func reach_foot(rig,leg,mark):
    # Two-link solve with a forward pole. Both soles retain the incoming
    # transform as the pelvis shifts during the gesture.
    var thigh=rig.get_bone_global_pose(leg).origin
    var shin=rig.get_bone_global_pose(leg+1).origin
    var ankle=rig.get_bone_global_pose(leg+2).origin
    var a=shin.distance_to(thigh)
    var b=ankle.distance_to(shin)
    var towards=mark.origin-thigh
    var dist=clampf(towards.length(),absf(a-b)+.0001,a+b-.0001)
    if a<.01 or b<.01 or dist<.01:return
    var u=towards.normalized()
    var pole=(Vector3.BACK-u*u.z).normalized()
    var chord=(a*a-b*b+dist*dist)/(2.*dist)
    var goal=thigh+u*chord+pole*sqrt(maxf(.0,a*a-chord*chord))
    world_turn(rig,leg,Quaternion((shin-thigh).normalized(),(goal-thigh).normalized()))
    shin=rig.get_bone_global_pose(leg+1).origin
    ankle=rig.get_bone_global_pose(leg+2).origin
    world_turn(rig,leg+1,Quaternion((ankle-shin).normalized(),(mark.origin-shin).normalized()))
    var foot_rotation=rig.get_bone_global_pose(leg+2).basis.get_rotation_quaternion()
    world_turn(rig,leg+2,mark.basis.get_rotation_quaternion()*foot_rotation.inverse())

func weight_shift(rig,portion):
    var factor=smoothstep(.03,.36,portion)*(1.-smoothstep(.65,.98,portion))
    if factor<.001:return
    var L=rig.get_bone_global_pose(14)
    var R=rig.get_bone_global_pose(22)
    var pelvis=rig.get_bone_pose_position(1)
    var scale=pelvis.y/.905
    var offset=Vector3(.131*factor,-.026*factor,0.)*scale
    rig.set_bone_pose_position(1,pelvis+offset)
    for part in [[2,.089],[3,.045],[5,.087],[9,-.155],[17,-.397],[18,.531],[19,-.216]]:
        world_turn(rig,part[0],Quaternion(Vector3.BACK,part[1]*factor))
    reach_foot(rig,12,L)
    reach_foot(rig,20,R)

func adjust(rig,portion):
    for j in [8,9,10,11]:
        var a=rig.get_bone_pose_rotation(j)
        var b=rig.get_bone_pose_rotation(j+8)
        rig.set_bone_pose_rotation(j,Quaternion(b.x,-b.y,-b.z,b.w))
        rig.set_bone_pose_rotation(j+8,Quaternion(a.x,-a.y,-a.z,a.w))
    for j in [2,3,4,5]:
        var q=rig.get_bone_pose_rotation(j)
        rig.set_bone_pose_rotation(j,Quaternion(q.x,-q.y,-q.z,q.w))
    weight_shift(rig,portion)
