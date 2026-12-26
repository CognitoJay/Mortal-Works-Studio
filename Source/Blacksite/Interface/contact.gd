extends RefCounted
## A small independent render world for pose strips. Surface and skin
## resources are shared, pose transforms and the playback clock are private.
var view
var camera
var rig
var native_actor
var clip
var frames={}
var key=""
var offscreen=false
var stage
var base=[]
var caster
var plan=[]
var duration=0.
var req=0
var label=""
var track_map=[]

func dispose():
    req+=1
    if is_instance_valid(view):view.queue_free()
    view=null
    rig=null
    caster=null
    clip=null
    stage=null
    if is_instance_valid(native_actor):native_actor.free()
    native_actor=null
    frames.clear()
    base.clear()
    plan.clear()
    track_map.clear()
    offscreen=false
    key=""

func key_light(location,color,energy):
    var light=DirectionalLight3D.new()
    light.light_color=color
    light.light_energy=energy
    view.add_child(light)
    light.position=location
    light.look_at(Vector3.ZERO)

func environment():
    var room=Environment.new()
    room.background_mode=Environment.BG_COLOR
    room.background_color=Color("151416")
    room.ambient_light_source=Environment.AMBIENT_SOURCE_COLOR
    room.ambient_light_color=Color("f4f1ff")
    room.ambient_light_energy=.61
    camera=Camera3D.new()
    view.add_child(camera)
    camera.environment=room
    camera.projection=Camera3D.PROJECTION_ORTHOGONAL
    camera.current=true
    key_light(Vector3(-2.2,2.5,3.),Color("ffdeb8"),2.3)
    key_light(Vector3(2.1,1.,-2.),Color("6eacff"),2.4)

func build_meshes(node,source):
    if node is MeshInstance3D and node.mesh and node.is_visible_in_tree():
        var part=MeshInstance3D.new()
        part.mesh=node.mesh
        part.skin=node.skin
        part.material_override=node.material_override
        part.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
        for index in node.mesh.get_surface_count():
            part.set_surface_override_material(index,node.get_surface_override_material(index))
        part.transform=source.global_transform.affine_inverse()*node.global_transform
        part.skeleton=NodePath("..")
        rig.add_child(part)
        for idx in node.get_blend_shape_count():
            part.set_blend_shape_value(idx,node.get_blend_shape_value(idx))
    for child in node.get_children():build_meshes(child,source)

func init(d,newkey):
    dispose()
    key=newkey
    label=d.clip_name()
    var source=d.now_rig()
    if not source:return
    view=SubViewport.new()
    view.own_world_3d=true
    view.size=Vector2i(304,128)
    view.msaa_3d=Viewport.MSAA_2X
    view.render_target_update_mode=SubViewport.UPDATE_DISABLED
    d.h.add_child(view)
    environment()
    var root=d.live.model if d.live.has_data else d.g.actor
    duration=d.duration()
    if d.live.has_data:
        rig=Skeleton3D.new()
        for i in source.get_bone_count():
            rig.add_bone(source.get_bone_name(i))
        for i in source.get_bone_count():
            rig.set_bone_parent(i,source.get_bone_parent(i))
            rig.set_bone_rest(i,source.get_bone_rest(i))
        rig.reset_bone_poses()
        var player=d.live.player
        if is_instance_valid(player) and player.has_animation(label):
            clip=player.get_animation(label)
            for track in clip.get_track_count():
                var type=clip.track_get_type(track)
                if type not in [Animation.TYPE_POSITION_3D,Animation.TYPE_ROTATION_3D,Animation.TYPE_SCALE_3D]:continue
                var path=clip.track_get_path(track)
                if path.get_subname_count()<1 or not clip.track_is_enabled(track) or not clip.track_get_key_count(track):continue
                var j=rig.find_bone(path.get_subname(0))
                if j>=0:track_map.append([track,j,type])
    else:
        rig=source.get_script().new()
        rig.configure(source.female)
        rig.ancestry=source.ancestry
        native_actor=d.g.actor.get_script().new()
        native_actor.rig=rig
        stage=d.stage.get_script().new()
        stage.g={"actor":native_actor,"state":d.g.state.duplicate(true),"t":0.,"atelier":d.h}
        stage.clip=d.stage.clip
        stage.running=false
        for i in source.get_bone_count():
            rig.set_bone_rest(i,source.get_bone_rest(i))
            base.append(source.get_bone_pose(i))
        caster=d.work[3].gesture
    view.add_child(rig)
    rig.global_transform=source.global_transform
    build_meshes(root,source)
    if d.live.has_data:
        var wide=d.lens.oblong
        var h=maxf(.01,d.live.height)
        camera.size=h*(1.14 if wide else 1.09)
        camera.position=d.live.center+Vector3(3. if wide else .1,.07,1. if wide else 3.)*h
        camera.look_at(d.live.center)
        camera.near=.01
        camera.far=maxf(30.,h*8.)
    else:
        var head=source.global_transform*source.get_bone_global_rest(5).origin
        var height=d.h.tape.height(d.g)
        var crown=source.global_position.y+height
        camera.size=height*.319
        camera.position=Vector3(head.x,crown-height*.125,head.z+height*2.2)
    plan=[4,0,8,2,6,3,5,1,7]
    if d.live.has_data and track_map.is_empty():plan=[4]

func render_one(d):
    if not is_instance_valid(view) or offscreen or plan.is_empty():return
    var cell=plan.pop_front()
    var portion=cell/8.
    if stage and stage.clip>0 and label!="Rest":
        for i in base.size():rig.set_bone_pose(i,base[i])
        stage.clip_time=minf(duration*portion,maxf(.0,duration-.0001))
        stage.motion(.0)
        if label=="Greeting" and is_instance_valid(caster):caster.adjust(rig,portion)
    elif clip:
        var at=clampf(portion*clip.length,0.,maxf(0.,clip.length-.0001))
        for entry in track_map:
            var track=entry[0]
            var j=entry[1]
            match entry[2]:
                Animation.TYPE_POSITION_3D:rig.set_bone_pose_position(j,clip.position_track_interpolate(track,at))
                Animation.TYPE_ROTATION_3D:rig.set_bone_pose_rotation(j,clip.rotation_track_interpolate(track,at))
                Animation.TYPE_SCALE_3D:rig.set_bone_pose_scale(j,clip.scale_track_interpolate(track,at))
    else:
        var source=d.now_rig()
        for i in mini(rig.get_bone_count(),source.get_bone_count()):rig.set_bone_pose(i,source.get_bone_pose(i))
    view.render_target_update_mode=SubViewport.UPDATE_ONCE
    offscreen=true
    RenderingServer.frame_post_draw.connect(capture.bind(cell,req),CONNECT_ONE_SHOT)

func capture(cell,token):
    if token!=req or not is_instance_valid(view):return
    offscreen=false
    var img=view.get_texture().get_image()
    if img.is_empty():return
    img.resize(152,64,Image.INTERPOLATE_BILINEAR)
    frames[cell]=ImageTexture.create_from_image(img)
