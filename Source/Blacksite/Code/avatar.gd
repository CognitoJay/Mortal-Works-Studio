extends RefCounted
## Uses the currently edited character and Studio's own signed motion library.
## No duplicated mesh, skin, outfit, portrait, or stored animation on disk.
var actor
var rig
var library
var walking:Animation
var running:Animation
var baseline := Vector3.ZERO
var head_height := 1.52
var height := 1.73
var tracks := PackedInt32Array()
var last_form := -1
var stride := 1.0

func bind(body)->void:
    actor=body
    rig=body.rig
    library=load("res://director/repertoire.gd")
    refresh()

func _motion_bank():
    var player=AnimationPlayer.new()
    actor.add_child(player)
    player.add_animation_library("",AnimationLibrary.new())
    var receiver={"body":actor,"player":player,"clips":{},"direction":{"skeleton":rig}}
    receiver.mapping=load("res://director/motion_transfer.gd").profile(receiver)
    var catalog={"table":{},"sources":{}}
    library.register(receiver,catalog)
    const PATROL="MW Patrol_Walk_InPlace"
    const JOG="MW Jog_Forward_InPlace"
    if catalog.table.has(PATROL) and catalog.table.has(JOG):
        walking=library.create(receiver,PATROL,catalog.table[PATROL])
        running=library.create(receiver,JOG,catalog.table[JOG])
        tracks.clear()
        for i in walking.get_track_count():
            tracks.append(rig.find_bone(walking.track_get_path(i).get_subname(0)))
    player.free()
    last_form=int(rig.female)

func clear()->void:
    if not is_instance_valid(rig) or rig.get_bone_count()<24:return
    for i in range(1,24):rig.set_bone_pose_rotation(i,Quaternion.IDENTITY)
    rig.set_bone_pose_position(1,baseline)
    rig.active=false

func refresh()->void:
    rig=actor.rig
    if last_form!=int(rig.female):_motion_bank()
    # Shape edits move joint centres. Retain the new offsets and bone scales.
    for i in range(1,24):rig.set_bone_pose_rotation(i,Quaternion.IDENTITY)
    baseline=rig.get_bone_pose_position(1)
    head_height=rig.get_bone_global_pose(5).origin.y+0.061
    height=head_height+0.172
    stride=clampf(baseline.y/0.88,0.71,1.21)

static func _sample(clip:Animation,i:int,start:float,frames:float,phase:float)->Quaternion:
    var at := start+frames*phase
    var q:=clip.rotation_track_interpolate(i,at/30.0)
    if phase>0.84:
        q=q.slerp(clip.rotation_track_interpolate(i,(at-frames)/30.0),smoothstep(0.84,1.0,phase))
    return q.normalized()

static func _hip(clip:Animation,start:float,frames:float,phase:float)->float:
    var at:=start+frames*phase
    var y:=clip.position_track_interpolate(0,at/30.0).y
    if phase>0.84:y=lerpf(y,clip.position_track_interpolate(0,(at-frames)/30.0).y,smoothstep(0.84,1.0,phase))
    return y-0.88

func _add(i:int,x:float,y:float,z:float)->void:
    rig.set_bone_pose_rotation(i,(rig.get_bone_pose_rotation(i)*Quaternion.from_euler(Vector3(x,y,z))).normalized())

func animate(j)->void:
    var t:float=j.now
    var free:float=j.hovering
    var hop:float=smoothstep(0.0,0.37,j.altitude) if j.exploring() else 0.0
    var step:float=j.motion*(1.0-hop*0.87)
    var jog:float=j.jog
    var bend:float=j.crouch
    var phase:=fposmod(float(j.step_clock),1.0)
    # The root stays in physical space. Only the sampled pose moves the limbs.
    rig.set_bone_pose_rotation(1,Quaternion.IDENTITY)
    for idx in [15,23]:rig.set_bone_pose_rotation(idx,Quaternion.IDENTITY)
    rig.breathe(t,true,0)
    var offset:float=-0.048*bend
    if step>0.001 and walking and running:
        offset+=lerpf(_hip(walking,29.,34.,phase),_hip(running,45.,26.,phase),jog)*stride*step
        for i in range(1,tracks.size()):
            var idx:int=tracks[i]
            var q:=_sample(walking,i,29.,34.,phase)
            if jog>0.001:q=q.slerp(_sample(running,i,45.,26.,phase),jog)
            rig.set_bone_pose_rotation(idx,rig.get_bone_pose_rotation(idx).slerp(q,step).normalized())
    var flutter:=0.38+sin(t*1.93-0.8)*0.13
    for n in 2:
        var s:=1.0 if n==0 else -1.0
        var a:=8+n*8
        _add(a+1,0.13*bend,0.,s*(0.09*free+hop*0.67))
        _add(a+2,-0.26*hop-bend*0.11,0.,s*0.035*free)
        _add(a+3,free*0.045,0.,s*0.062*free)
        _add(a+4,-0.235*bend-0.09*free*float(n)-(0.35+0.24*s)*hop,0.,-s*0.024*free)
        _add(a+5,0.51*bend+(0.65-0.13*s)*hop+0.13*free*float(n),0.,0.)
        _add(a+6,-0.27*bend+flutter*free*0.5+hop*0.24,0.,0.)
    _add(2,bend*0.1,0.,0.)
    rig.set_bone_pose_position(1,baseline+Vector3.UP*offset)
    # Correct small visual height errors caused by different leg proportions.
    if step>0.001 and hop<0.05:
        var low:=1.0
        for i in [14,22]:
            var ankle:Transform3D=rig.get_bone_global_pose(i)
            var toe:Transform3D=rig.get_bone_global_pose(i+1)
            low=minf(low,minf((ankle*Vector3(0,-0.088,-0.023)).y,(toe*Vector3(0,-0.026,0.011)).y))
        offset-=clampf(low,-0.105,0.015)*step
        rig.set_bone_pose_position(1,baseline+Vector3.UP*offset)
    actor.position=j.position+Vector3.UP*j.Y_OFFSET
    actor.rotation=Vector3(0.0,j.facing,0.0)
