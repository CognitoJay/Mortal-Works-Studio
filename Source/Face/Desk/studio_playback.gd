extends Node
# Couple a single project WAV to Studio's own AnimationPlayer and transport.
# Never attach sound to another clip or an unrelated character.
var base=OS.get_environment("MW_FACE_REVIEW").replace("\\","/").trim_suffix("/")
var data={}
var theme_install:Callable
var theme_link
var studio
var desk
var session
var live
var target
var track=AudioStreamPlayer.new()
var active=false
var receipt=""
var last_time=-1.
var last_rate=1.
var after_seek=0.
var starts=0
var nudges=0
var drift=0.
var latency=0.
var check_pose=0.
var last_message=""
var muted=false
var aim=Vector3.ZERO
var reference=Vector3.ZERO
var alignment=Basis.IDENTITY
var size=0.
var following=-1
var bone_rest=Transform3D.IDENTITY
var supplied=Transform3D.IDENTITY
var native=Transform3D.IDENTITY
var near=0.
var far=0.
var correcting=false
var portrait_lamps=[]

func vec(q:Array):
	return Vector3(q[0],q[1],q[2])

func prepare_camera():
	var portrait=data.portrait
	var frame=portrait.frame
	var axes=frame.axes
	alignment=Basis(vec(axes[0]),vec(axes[1]),vec(axes[2])).transposed().orthonormalized()
	var scale=float(frame.scale)
	reference=vec(frame.origin)
	var animal=portrait.profile=="animal"
	var y=clampf(float(portrait.mouth[1])*.44,-26.,-10.)
	var z=float(portrait.nose[2])*.25 if animal else -3.
	var span=maxf(146.,absf(portrait.mouth[1])*2.72+42.)
	if animal:span=clampf(maxf(137.,absf(portrait.nose[2])*1.69),137.,228.)
	aim=reference+alignment*Vector3(0,y,z)*scale
	size=span*scale
	near=studio.cam.near
	far=studio.cam.far
	# An imported head may face the stage's rear rim light. Keep the
	# authored key/fill/rim directions relative to the portrait, respecting
	# Studio light edits and any lights imported with the model.
	portrait_lamps.clear()
	for lamp in studio.find_children("*","DirectionalLight3D",true,false):
		if target.is_ancestor_of(lamp):continue
		portrait_lamps.append([lamp,lamp.global_basis,lamp.global_basis])
	if live.bones:
		for i in live.bones.get_bone_count():
			var label=live.bones.get_bone_name(i)
			if label==portrait.head or label.to_lower()=="head":
				following=i
				bone_rest=live.bones.global_transform*live.bones.get_bone_global_rest(i)
				if label.to_lower()=="head":break
	if portrait.plain:
		# Stock white material clips in R12's high energy stage lighting.
		# Only shade untextured white surfaces in this preview instance.
		for obj in target.find_children("*","MeshInstance3D",true,false):
			if not obj.mesh:continue
			for i in obj.mesh.get_surface_count():
				var actual=obj.get_active_material(i)
				if actual:
					if not actual is StandardMaterial3D or actual.vertex_color_use_as_albedo or actual.emission_enabled:continue
					var lid="MW" in actual.resource_name and "Lid " in actual.resource_name
					if actual.albedo_texture and not lid:continue
					if actual.albedo_color.v<.97 or actual.albedo_color.s>.024:continue
				var clay=actual.duplicate() if actual else StandardMaterial3D.new()
				clay.albedo_color=Color(.61,.637,.676)
				clay.roughness=.78
				obj.set_surface_override_material(i,clay)

func aim_lights(use_portrait:bool):
	for pair in portrait_lamps:
		var lamp=pair[0]
		if not is_instance_valid(lamp):continue
		if not correcting or not lamp.global_basis.is_equal_approx(pair[2]):
			pair[1]=lamp.global_basis
		pair[2]=alignment*pair[1] if use_portrait else pair[1]
		lamp.global_basis=pair[2]

func frame_character():
	var cam=studio.cam
	if not is_instance_valid(cam):return
	if desk.focus!=0 or not desk.mode in [1,2,3] or not is_instance_valid(target) or live.model!=target:
		if correcting:
			aim_lights(false)
			cam.near=near
			cam.far=far
		correcting=false
		return
	# Keep the application's orbit and zoom, changing only the portrait
	# anchor and distance. Avoid compounding changes on a paused viewport.
	if not correcting or not cam.global_transform.is_equal_approx(supplied):native=cam.global_transform
	aim_lights(true)
	var basis=alignment*native.basis
	var point=aim
	if following>=0 and live.bones:
		var current=live.bones.global_transform*live.bones.get_bone_global_pose(following)
		point+=current*bone_rest.affine_inverse()*reference-reference
	var distance=size*.5/tan(deg_to_rad(8.))
	var ratio=(native.origin-live.face).length()/maxf(.00001,live.height*.65)
	distance*=clampf(ratio,.25,3.)
	cam.near=minf(near,size*.13)
	cam.far=maxf(far,distance+size*4.)
	supplied=Transform3D(basis,point+basis.x*size*.093+basis.z*distance)
	cam.global_transform=supplied
	correcting=true

func _ready():
	process_priority=340
	set_process(false)

func read_file(path):
	if not FileAccess.file_exists(path):return {}
	var f=FileAccess.open(path,FileAccess.READ)
	if f==null or f.get_length()>2097152:return {}
	var parsed=JSON.parse_string(f.get_as_text())
	if parsed is Dictionary:return parsed
	return {}

func write_file(name,info):
	var path=base.path_join(name)
	var f=FileAccess.open(path,FileAccess.WRITE)
	if f==null:return false
	f.store_string(JSON.stringify(info,"  ",false,true))
	f.close()
	return true

func fail(msg):
	last_message=msg
	write_file("Ready.json",{"ok":false,"message":msg})
	push_error(msg)
	return false

func boot():
	var tree=get_tree()
	var profile=OS.get_user_data_dir().replace("\\","/").simplify_path()
	if not base.is_absolute_path() or base.begins_with("//") or not profile.begins_with(base+"/Profile/"):
		push_error("Open a Studio session from Mortal Works Face.")
		return false
	data=read_file(base+"/Link.json")
	if data.get("version",0)!=1:return fail("The local Studio request could not be read.")
	var source=data.source.replace("\\","/")
	if FileAccess.get_sha256(source)!=data.rig_sha256:return fail("The model changed during startup.")
	if data.voice:
		if FileAccess.get_sha256(data.voice)!=data.voice_sha256:return fail("The preview WAV changed during startup.")
		track.stream=AudioStreamWAV.load_from_file(data.voice)
		if not track.stream:return fail("Studio could not load the preview WAV.")
	add_child(track)
	var packed=load("res://main.tscn")
	if not packed:return fail("This Studio build has a different application layout.")
	studio=packed.instantiate()
	tree.root.add_child(studio)
	tree.current_scene=studio
	desk=studio.atelier.desk
	session=desk.session
	session.root=data.root.replace("\\","/")
	session.work=base+"/Jobs"
	# New profile. Keep the editor score off so dialogue can be heard.
	desk.audio.muted=true
	desk.audio.music.stop()
	for i in 6:await tree.process_frame
	desk.on_start=false
	if data.get("blacksite",false):
		if theme_install.is_valid():theme_link=theme_install.call(session.root,studio)
		if not theme_link:return fail("This version of Blacksite couldn't open. Turn off the Blacksite option to use Studio R12.")
	session.inspect(source)
	var deadline=Time.get_ticks_msec()+115000
	while session.busy and Time.get_ticks_msec()<deadline:await tree.create_timer(.05).timeout
	if session.busy:return fail("Studio took too long to inspect the rig.")
	if session.failed:return fail("Studio could not open the rig. "+str(session.failed).left(420))
	live=desk.live
	if not live.has_data:return fail("Studio did not receive a character.")
	target=live.model
	if data.name:
		if data.name not in live.clips:return fail("Studio could not locate this animation. Open the saved take first.")
		desk.set_mode(3)
		live.begin(data.name,false)
		if track.stream and absf(live.duration-track.stream.get_length())>.03:
			return fail("Studio received a different audio and animation length.")
	else:desk.set_mode(2)
	if data.face:desk.frame(0)
	if data.face and data.portrait.profile=="animal":desk.stage.yaw=.62
	prepare_camera()
	desk.audio.muted=true
	desk.audio.music.stop()
	tree.root.title=("Blacksite Studio" if theme_link else "Mortal Works Studio")+"    /    "+str(live.title)+"    /    Face"
	for i in 6:await tree.process_frame
	latency=clampf(AudioServer.get_output_latency(),0.,.12)
	receipt=session.latest_pose
	if data.name:live.begin(data.name,true)
	var text="Studio linked    /    Save a pose to return it to Face"
	if track.stream:text="Dialogue linked    /    F9 toggles the recording"
	desk.tell(text,4.2)
	active=true
	set_process(true)
	return write_file("Ready.json",{"ok":true,"rig_sha256":data.rig_sha256,"clip":data.name,
		"audio":track.stream!=null,"controls":live.controls.size(),"length":live.duration,"blacksite":theme_link!=null,"pid":OS.get_process_id()})

func _input(event):
	if active and track.stream and event is InputEventKey and event.keycode==KEY_F9 and event.pressed and not event.echo:
		muted=not muted
		desk.tell("Dialogue    /    "+("Muted" if muted else "On"),1.6)
		get_viewport().set_input_as_handled()

func save_return():
	if session.busy or not session.latest_pose or session.latest_pose==receipt:return
	var path=str(session.latest_pose).replace("\\","/").simplify_path()
	if not path.begins_with(base+"/Jobs/") or path.get_extension().to_lower()!="json":return
	var record=read_file(path)
	if record.get("export_sha256")!=data.rig_sha256:return
	if not record.get("controls") is Dictionary:return
	var packet={"file":path,"sha256":FileAccess.get_sha256(path),
		"project_sha256":data.project_sha256,"rig_sha256":data.rig_sha256}
	if write_file("Return.json",packet):
		receipt=session.latest_pose
		desk.tell("Pose saved    /    Ready to load in Face",3.5)

func audio_time():
	return track.get_playback_position()+(AudioServer.get_time_since_last_mix()-latency)*track.pitch_scale

func _process(dt):
	if not active:return
	frame_character()
	check_pose-=dt
	if check_pose<=0.:
		check_pose=.23
		save_return()
	var valid=track.stream and not muted and is_instance_valid(target) and live.model==target and live.has_data and live.playing and live.selected==data.name and live.duration>0.
	if not valid:
		if track.playing:track.stop()
		last_time=-1.
		return
	var time=clampf(live.elapsed,0.,track.stream.get_length())
	var speed=clampf(live.rate,.1,4.)
	var jump=time<last_time-.006 or absf(time-last_time-dt*speed)>.065 or absf(speed-last_rate)>.001
	var start=last_time<0. or (not track.playing and time<live.duration-.14*speed) or jump
	after_seek=maxf(0.,after_seek-dt)
	if not start and after_seek<=0. and track.playing:
		drift=audio_time()-time
		# An ordinary dropped frame should never start the voice over. Use
		# the audible clock for playback and the editor clock for scrubbing.
		if absf(drift)>.009*speed:
			var gain=.55 if absf(drift)<.037*speed else 1.
			var synced=clampf(maxf(last_time,time+gain*drift),0.,live.duration-.001)
			if absf(time-synced)>.0001:
				live.seek(synced/live.duration)
				time=live.elapsed
				nudges+=1
	if start and time<track.stream.get_length()-.007:
		track.pitch_scale=speed
		track.play(minf(time+latency*speed,track.stream.get_length()-.002))
		starts+=1
		after_seek=.095+latency
	last_time=time
	last_rate=speed
