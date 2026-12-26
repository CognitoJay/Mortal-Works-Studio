extends SubViewportContainer
# Static cameras, guides and key lights live in the actor's measured face frame.
const P=preload("res://paint.gd")
var viewport3:SubViewport
var space:Node3D
var portrait:Node
var camera:Camera3D
var key_light:DirectionalLight3D
var bounce:DirectionalLight3D
var edge_light:DirectionalLight3D
var ambient:WorldEnvironment
var neutral_material:StandardMaterial3D
var faces:Array=[]
var drives:Dictionary={}
var studio_drives:Dictionary={}
var studio_prior:Dictionary={}
var converter=GLTFDocumentExtensionConvertImporterMesh.new()
var pivot=Vector3.ZERO
var frame=Basis()
var unit=1.
var yaw=0.
var pitch=0.
var focus=Vector3(0,-10,0)
var height=148.
var portrait_top=64.
var animal=false
var broad=false
var snout=0.
var mouth=Vector3.ZERO
var nose=Vector3.ZERO
var material_view=true
var prior_pose:Dictionary={}
var orbiting=false
var panning=false
var center_press=false
var light_angle=0.
var libraries={}
var active_action=""
var live_tracks=[]
var head:Skeleton3D
var head_index=-1
var head_rest=Transform3D.IDENTITY
var correction=Vector3.ZERO
var body_view=false
var gesture_plan={}
var gesture_nodes=[]
var gesture_bone=-1
var gesture_rig:Skeleton3D
var gesture_rest=Transform3D.IDENTITY
var using_gesture=false
var wearable_nodes=[]
var wearable_bone=-1
var wearable_rest=Transform3D.IDENTITY
signal view_changed

func _ready():
	stretch=true
	mouse_filter=Control.MOUSE_FILTER_STOP
	mouse_default_cursor_shape=Control.CURSOR_DRAG
	viewport3=SubViewport.new()
	viewport3.own_world_3d=true
	viewport3.transparent_bg=true
	viewport3.msaa_3d=Viewport.MSAA_4X
	viewport3.render_target_update_mode=SubViewport.UPDATE_WHEN_VISIBLE
	viewport3.handle_input_locally=false
	add_child(viewport3)
	space=Node3D.new()
	viewport3.add_child(space)
	ambient=WorldEnvironment.new()
	var e=Environment.new()
	e.background_mode=Environment.BG_COLOR
	# Resolve multisampled edges against transparent black for alpha compositing.
	e.background_color=Color(0.,0.,0.,0.)
	e.ambient_light_source=Environment.AMBIENT_SOURCE_COLOR
	e.ambient_light_color=Color("f0f4ff")
	e.ambient_light_energy=.282
	e.tonemap_mode=Environment.TONE_MAPPER_LINEAR
	ambient.environment=e
	space.add_child(ambient)
	key_light=lamp("fff5ed",.344)
	bounce=lamp("e0efff",.144)
	edge_light=lamp("c9efff",.39)
	# Wide studio lights should leave soft reflections. A backlight with
	# full mirror response can clip a wet lip, the tongue and the cornea.
	key_light.light_specular=.22
	bounce.light_specular=.11
	edge_light.light_specular=.025
	key_light.shadow_enabled=true
	key_light.directional_shadow_mode=DirectionalLight3D.SHADOW_ORTHOGONAL
	key_light.shadow_opacity=.095
	key_light.shadow_blur=3.
	key_light.shadow_normal_bias=.46
	key_light.shadow_bias=.044
	camera=Camera3D.new()
	space.add_child(camera)
	camera.current=true
	camera.projection=Camera3D.PROJECTION_ORTHOGONAL
	neutral_material=StandardMaterial3D.new()
	neutral_material.albedo_color=Color("c8c0b5")
	neutral_material.roughness=.78
	neutral_material.cull_mode=BaseMaterial3D.CULL_DISABLED
	GLTFDocument.register_gltf_document_extension(converter)
	resized.connect(aim)
	aim()

func _exit_tree():
	GLTFDocument.unregister_gltf_document_extension(converter)

func lamp(color:String, power:float) -> DirectionalLight3D:
	var light=DirectionalLight3D.new()
	light.light_color=Color(color)
	light.light_energy=power
	light.shadow_enabled=false
	space.add_child(light)
	return light

func vec(v:Array) -> Vector3:
	return Vector3(v[0],v[1],v[2])

func open(file:String,project:Dictionary,retain:=false,animations:=false) -> String:
	var gltf=GLTFDocument.new()
	var state=GLTFState.new()
	state.create_animations=animations or not project.get("actions",[]).is_empty() or not project.get("motions",{}).is_empty()
	var preview=preload("res://preview_color.gd").new()
	GLTFDocument.register_gltf_document_extension(preview)
	var err=gltf.append_from_file(file,state)
	GLTFDocument.unregister_gltf_document_extension(preview)
	if err!=OK:return "Could not read the GLB. "+error_string(err)
	var model=gltf.generate_scene(state)
	if model==null:return "The 3D preview could not load this rig."
	var meshes=[]
	var links={}
	var compact={}
	var aliases=project.get("studio",{}).get("controls",[])
	var names=project.controls
	var remap=project.get("bindings",{})
	var logical={}
	for key in remap:logical[remap[key]]=key
	for obj in model.find_children("*","MeshInstance3D",true,false):
		if not obj.mesh:continue
		meshes.append(obj)
		var mesh=obj.mesh
		for surface in mesh.get_surface_count():
			var mat=mesh.surface_get_material(surface)
			var has_color=(mesh.surface_get_format(surface)&Mesh.ARRAY_FORMAT_COLOR)!=0
			if has_color and (mat==null or (mat is StandardMaterial3D and not mat.vertex_color_use_as_albedo)):
				var painted=mat.duplicate() if mat else StandardMaterial3D.new()
				painted.vertex_color_use_as_albedo=true
				painted.vertex_color_is_srgb=false
				obj.set_surface_override_material(surface,painted)
			elif mat==null:
				obj.set_surface_override_material(surface,neutral_material)
			elif mat is StandardMaterial3D and not mat.vertex_color_use_as_albedo and not mat.emission_enabled and mat.albedo_color.v>.86 and mat.albedo_color.s<.024 and ((not mat.albedo_texture and "MW" not in mat.resource_name) or ("MW" in mat.resource_name and "Lid " in mat.resource_name)):
				# Preserve authored pigment, avoid clipping an unpainted white scan to white.
				var clay=mat.duplicate()
				clay.albedo_color=Color("b2b9be")
				clay.metallic=.16 if project.profile=="robot" else 0.
				clay.roughness=.48 if project.profile=="robot" else .8
				obj.set_surface_override_material(surface,clay)
			# Several GL morph drivers produce invalid tangent bases on a few
			# triangles during blending. Use the rig's transported normals for
			# the live surface. The original normal map remains in the GLB.
			var live=obj.get_active_material(surface)
			if mesh.get_blend_shape_count()>0 and live is StandardMaterial3D and live.normal_enabled:
				var smooth_surface=live.duplicate()
				smooth_surface.normal_enabled=false
				obj.set_surface_override_material(surface,smooth_surface)
		for i in mesh.get_blend_shape_count():
			var key=str(mesh.get_blend_shape_name(i))
			if key in aliases:
				if key not in compact:compact[key]=[]
				compact[key].append([obj,i])
			if key in remap:continue
			key=logical.get(key,key)
			if key not in names:continue
			if not links.has(key):links[key]=[]
			links[key].append([obj,i])
	if links.is_empty():
		model.free()
		return "The preview could not find this character's expression controls."
	if portrait:
		stop_action()
		space.remove_child(portrait)
		portrait.queue_free()
	portrait=model
	faces=meshes
	drives=links
	studio_drives=compact
	studio_prior.clear()
	space.add_child(model)
	for c in model.find_children("*","Camera3D",true,false):c.current=false
	for n in model.find_children("*","Light3D",true,false):n.visible=false
	for player in model.find_children("*","AnimationPlayer",true,false):player.stop()
	camera.current=true
	var record=project.guides.frame
	pivot=vec(record.origin)
	frame=Basis(vec(record.axes[0]),vec(record.axes[1]),vec(record.axes[2])).transposed().orthonormalized()
	unit=float(record.scale)
	index_motion(model)
	index_gestures(state,project.get("gesture",{}))
	animal=project.profile=="animal"
	broad=project.profile=="robot"
	var f=project.guides.features
	nose=vec(f.nose)
	snout=maxf(0,nose.z)
	mouth=Vector3(f.mouth[0],f.mouth[1],nose.z*.68 if animal else nose.z*.46)
	portrait_top=64.
	if not animal:
		var local=Transform3D(frame,pivot).affine_inverse()
		for part in faces:
			var bounds=(local*part.global_transform)*part.get_aabb()
			var top=bounds.end.y/unit
			if top>0. and top<144.:portrait_top=maxf(portrait_top,minf(105.,top+7.))
	if not retain:home()
	else:aim()
	set_materials(material_view)
	prior_pose.clear()
	perform({})
	return ""

func clear():
	stop_action()
	libraries.clear()
	head=null
	head_index=-1
	gesture_rig=null
	gesture_bone=-1
	gesture_nodes.clear()
	gesture_plan={}
	wearable_nodes.clear()
	wearable_bone=-1
	if portrait:
		space.remove_child(portrait)
		portrait.queue_free()
		portrait=null
	faces.clear()
	drives.clear()
	studio_drives.clear()
	studio_prior.clear()
	prior_pose.clear()

func perform(pose:Dictionary,compact:Dictionary={}):
	for name in studio_drives:
		var v=float(compact.get(name,0.))
		if studio_prior.has(name) and is_equal_approx(studio_prior[name],v):continue
		for item in studio_drives[name]:item[0].set_blend_shape_value(item[1],v)
		studio_prior[name]=v
	for name in drives:
		# A Studio pose can include individual detail keys on top of the
		# compact panel. Only apply the actual physical keys once.
		var value=float(pose.get(name,compact.get(name,0.)))
		if prior_pose.has(name) and is_equal_approx(prior_pose[name],value):continue
		for pair in drives[name]:
			pair[0].set_blend_shape_value(pair[1],value)
		prior_pose[name]=value

func set_materials(enabled:bool):
	material_view=enabled
	for n in faces:
		n.material_override=null if enabled else neutral_material

func home(angle:float=NAN):
	body_view=false
	focus=Vector3(0.,-10.,-3.)
	if animal:focus=Vector3(0.,mouth.y*.31,snout*.18)
	pitch=0.
	yaw=(.79 if animal else 0.) if is_nan(angle) else angle
	if animal:height=clampf(maxf(119.,snout*1.38),119.,215.)
	else:
		var bottom=minf(-82.,clampf(mouth.y-49.,-105.,-80.))
		height=maxf(143. if broad else 148.,portrait_top-bottom)
		focus.y=portrait_top-height*.5
	aim()

func closeup():
	body_view=false
	focus=mouth
	yaw=.88 if animal else .05
	pitch=-.04
	height=65. if not animal else maxf(65.,snout*1.08)
	aim()

func gaze():
	body_view=false
	focus=Vector3.ZERO
	yaw=.79 if animal else 0.
	pitch=0.
	height=55.
	aim()

func light(direction:Vector3,lamp3:DirectionalLight3D):
	lamp3.basis=frame*Basis(Vector3.UP,light_angle)*Basis.looking_at(-direction.normalized(),Vector3.UP)

func aim():
	if not is_instance_valid(camera):return
	var orbit=Basis(Vector3.UP,yaw)*Basis(Vector3.RIGHT,pitch)
	var rot=frame*orbit
	var a=maxf(1.,size.x)/maxf(1.,size.y)
	camera.size=maxf(height,height*.786/a)*unit
	camera.near=maxf(.000001,unit*(196. if height<191. and focus.length()<95. else .35))
	var distance=maxf(425.,height*.97)
	camera.far=unit*maxf(1260.,distance+height)
	camera.transform=Transform3D(rot,pivot+frame*focus*unit+rot.z*unit*distance+(Vector3.ZERO if body_view else correction))
	key_light.directional_shadow_max_distance=unit*maxf(591.,distance+height*.57)
	light(Vector3(-.59,.67,.94),key_light)
	light(Vector3(.93,.03,.63),bounce)
	light(Vector3(.71,.54,-.95),edge_light)
	view_changed.emit()

func _gui_input(event):
	if event is InputEventMouseButton:
		var down=event.pressed
		match event.button_index:
			MOUSE_BUTTON_LEFT:
				orbiting=down and not event.shift_pressed
				panning=down and event.shift_pressed
				if event.double_click:home()
			MOUSE_BUTTON_MIDDLE,MOUSE_BUTTON_RIGHT:panning=down
			MOUSE_BUTTON_WHEEL_UP,MOUSE_BUTTON_WHEEL_DOWN:
				if down:
					height=clampf(height*pow(1.12,(1 if event.button_index==MOUSE_BUTTON_WHEEL_DOWN else -1)*event.factor),12.,1900.)
					aim()
		accept_event()
	elif event is InputEventMouseMotion and (orbiting or panning):
		if not event.button_mask:
			orbiting=false
			panning=false
			return
		if orbiting:
			yaw=wrapf(yaw-event.relative.x*.009,-PI,PI)
			pitch=clampf(pitch-event.relative.y*.008,-1.51,1.51)
		elif panning:
			focus+=Basis(Vector3.UP,yaw)*Basis(Vector3.RIGHT,pitch)*Vector3(-event.relative.x,event.relative.y,0.)*(camera.size/unit/maxf(size.y,1.))
		aim()
		accept_event()


# Only transform tracks are sampled here. The editor evaluates speech itself
# so an in-progress correction cannot fight the previously exported morphs.
func index_motion(model:Node):
	libraries.clear()
	head=null
	head_index=-1
	correction=Vector3.ZERO
	var distance=INF
	for rig in model.find_children("*","Skeleton3D",true,false):
		for i in rig.get_bone_count():
			var key=rig.get_bone_name(i).to_lower()
			if not key.ends_with("head") and not key.ends_with("head_01"):continue
			var where=rig.global_transform*rig.get_bone_global_pose(i)
			if where.origin.distance_to(pivot)<distance:
				distance=where.origin.distance_to(pivot)
				head=rig
				head_index=i
				head_rest=where
	for player in model.find_children("*","AnimationPlayer",true,false):
		for key in player.get_animation_list():
			libraries[str(key)]=[player.get_node(player.root_node),player.get_animation(key)]

func index_gestures(state:GLTFState,plan:Dictionary):
	gesture_plan=plan
	gesture_nodes=[]
	gesture_rig=null
	gesture_bone=-1
	wearable_nodes=[]
	wearable_bone=-1
	if not plan:return
	# Match finalized mesh leaves, including nested import groups.
	var leaves={}
	for part in faces:
		var key=str(part.name)
		leaves[key]=part if not leaves.has(key) else null
	var records=state.get_nodes()
	var requested=plan.get("wear",{}).get("nodes",[]) if plan.kind=="joint" else plan.nodes
	for idx in requested:
		if idx<0 or idx>=records.size():continue
		var obj=leaves.get(str(records[int(idx)].resource_name))
		if not obj or not obj is Node3D:continue
		if plan.kind=="joint":wearable_nodes.append([obj,obj.transform,obj.global_transform])
		else:gesture_nodes.append([obj,obj.transform])
	if plan.kind=="joint":
		for rig in portrait.find_children("*","Skeleton3D",true,false):
			var idx=rig.find_bone(plan.name)
			if idx>=0:
				gesture_rig=rig
				gesture_bone=idx
				gesture_rest=rig.get_bone_pose(idx)
				if wearable_nodes:
					wearable_bone=rig.find_bone(plan.wear.name)
					if wearable_bone>=0:wearable_rest=rig.global_transform*rig.get_bone_global_pose(wearable_bone)
				return

func move_worn():
	if wearable_bone<0 or not gesture_rig:return
	var current=gesture_rig.global_transform*gesture_rig.get_bone_global_pose(wearable_bone)
	var delta=current*wearable_rest.affine_inverse()
	for row in wearable_nodes:row[0].global_transform=delta*row[2]

func preview_gesture(trace:Array,t:float):
	if trace.size()<2 or not gesture_plan:return
	var f=clampf(t/maxf(.00001,trace[-1][0]),0.,1.)*(trace.size()-1)
	var i=mini(trace.size()-2,floori(f))
	var a=trace[i]
	var b=trace[i+1]
	var q=Quaternion(a[1],a[2],a[3],a[4]).normalized().slerp(Quaternion(b[1],b[2],b[3],b[4]).normalized(),f-i)
	if gesture_rig:gesture_rig.set_bone_pose_rotation(gesture_bone,q)
	elif gesture_nodes:
		var center=vec(gesture_plan.pivot)
		var delta=Transform3D(Basis(q),center-q*center)
		for item in gesture_nodes:item[0].transform=delta*item[1]
	move_worn()
	using_gesture=true

func stop_action():
	if using_gesture:
		if gesture_rig:gesture_rig.set_bone_pose(gesture_bone,gesture_rest)
		for item in gesture_nodes:item[0].transform=item[1]
		using_gesture=false
	for item in live_tracks:
		if item[2]>=0:item[1].set_bone_pose(item[2],item[4])
		else:item[1].transform=item[4]
	for row in wearable_nodes:row[0].transform=row[1]
	active_action=""
	live_tracks.clear()
	if correction!=Vector3.ZERO:
		correction=Vector3.ZERO
		aim()

func tracks_for(action:String):
	if not libraries.has(action):
		var safe=action.replace(":","_").replace("/","_").replace("\\","_").replace(",","_").replace("[","_").replace("]","_")
		if not libraries.has(safe):return
		libraries[action]=libraries[safe]
	var target=libraries[action][0]
	var anim:Animation=libraries[action][1]
	for i in anim.get_track_count():
		var kind=anim.track_get_type(i)
		if kind not in [Animation.TYPE_POSITION_3D,Animation.TYPE_ROTATION_3D,Animation.TYPE_SCALE_3D]:continue
		var path=anim.track_get_path(i)
		var obj=target.get_node_or_null(NodePath(path.get_concatenated_names()))
		if not obj or not obj is Node3D:continue
		var idx=-1
		if path.get_subname_count():
			if not obj is Skeleton3D:continue
			idx=obj.find_bone(path.get_subname(0))
			if idx<0:continue
		var initial=obj.get_bone_pose(idx) if idx>=0 else obj.transform
		live_tracks.append([i,obj,idx,kind,initial])

func motion(record:Dictionary,t:float):
	var action=record.get("action","")
	if action!=active_action:
		stop_action()
		active_action=action
		if action and action!="@speech":tracks_for(action)
	if action=="@speech" and record.get("mode")=="draft":
		preview_gesture(record.trace,t)
		return
	if not live_tracks:return
	var anim:Animation=libraries[action][1]
	var u=clampf(t/maxf(.000001,record.duration),0.,1.)
	var sec=record.source_duration*(1. if u>=1. else fmod(u*record.cycles,1.))
	for item in live_tracks:
		var i=item[0]
		var obj=item[1]
		var idx=item[2]
		match item[3]:
			Animation.TYPE_POSITION_3D:
				var value=anim.position_track_interpolate(i,sec)
				if idx>=0:obj.set_bone_pose_position(idx,value)
				else:obj.position=value
			Animation.TYPE_ROTATION_3D:
				var value=anim.rotation_track_interpolate(i,sec)
				if idx>=0:obj.set_bone_pose_rotation(idx,value)
				else:obj.quaternion=value
			Animation.TYPE_SCALE_3D:
				var value=anim.scale_track_interpolate(i,sec)
				if idx>=0:obj.set_bone_pose_scale(idx,value)
				else:obj.scale=value
	# Generated takes already include the loose-object channels. The
	# source body action and edited drafts need a live preview instead.
	if record.get("mode")!="gesture" or not record.get("wearable_tracks",0):move_worn()
	if head and head_index>=0 and record.get("mode")!="gesture":
		var current=head.global_transform*head.get_bone_global_pose(head_index)
		var delta=current*head_rest.affine_inverse()
		correction=delta*pivot-pivot
		if not body_view:aim()

func whole():
	if not faces:return
	var view=Transform3D(frame,pivot).affine_inverse()
	var box=AABB()
	var started=false
	for mesh in faces:
		var bounds=(view*mesh.global_transform)*mesh.get_aabb()
		if not bounds.size.is_finite() or bounds.size.length()<.000001:continue
		box=box.merge(bounds) if started else bounds
		started=true
	if not started:return
	body_view=true
	focus=box.get_center()/unit
	pitch=0.
	yaw=.92 if animal else .1
	var a=maxf(1.,size.x)/maxf(1.,size.y)
	height=1.14*maxf(box.size.y,(box.size.x*absf(cos(yaw))+box.size.z*absf(sin(yaw)))/a)/unit
	aim()
