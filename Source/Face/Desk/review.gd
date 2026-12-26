extends Node
# A separate camera in the current 3D world omits controls and screen overlays.
# Use the exact preview controls at deterministic times, including unsaved edits.
const P=preload("res://paint.gd")
const Mix=preload("res://mix.gd")
const SIZES=[Vector2i(1280,720),Vector2i(1920,1080),Vector2i(720,1280),Vector2i(1080,1920),Vector2i(720,720),Vector2i(1080,1080)]
const RATES=[24,25,30,48,50,60]
var desk
var preview
const PREVIEW="""shader_type canvas_item;
uniform bool alpha_grid = false;
void fragment() {
	vec4 texel = texture(TEXTURE,UV);
	float falloff = smoothstep(0.0, 0.8, length(UV - vec2(0.5,0.4)));
	vec3 base = mix(vec3(.205,.244,.276),vec3(.078,.095,.116),falloff);
	if (alpha_grid) {
		vec2 block = floor(UV / TEXTURE_PIXEL_SIZE / 17.);
		base = vec3(.19,.22,.25) + .12*mod(block.x+block.y,2.);
	}
	COLOR = vec4(texel.rgb + (1.-texel.a)*base, 1.);
}"""
var sound:CheckBox
var rate:OptionButton
var resolution:OptionButton
var format:OptionButton
var details
var picture
var camera
var zoom
var output
var capturing=false
var cancelled=false
var rendered=0
var last_size=0
var last_mode=0
var last_zoom=1.
var last_rate=2
var previous={}
var stream=""
var clip=""
var failure=""

func build(parent,dims):
	var target=SubViewport.new()
	target.world_3d=desk.stage.camera.get_world_3d()
	target.transparent_bg=true
	target.size=dims
	target.msaa_3d=Viewport.MSAA_4X
	target.render_target_update_mode=SubViewport.UPDATE_ALWAYS
	target.gui_disable_input=true
	parent.add_child(target)
	camera=Camera3D.new()
	target.add_child(camera)
	camera.current=true
	camera.projection=Camera3D.PROJECTION_ORTHOGONAL
	return target

func match_lens(dims):
	var stage=desk.stage
	camera.near=stage.camera.near
	camera.far=stage.camera.far
	camera.cull_mask=stage.camera.cull_mask
	# Match the selected vertical field of view. Keep cheeks in a tall crop.
	var span=maxf(stage.height,stage.height*.786*dims.y/dims.x)
	camera.size=span*stage.unit*last_zoom
	camera.global_transform=stage.camera.global_transform

func settings():
	if not desk.loaded or desk.worker.busy():return
	if desk.keys.size()<2:
		desk.message("Choose an animation","Select a motion on the timeline first.")
		return
	var speech=desk.inspector.speech
	if speech.active() and (speech.pending or speech.preview_error or desk.rehearsal.busy()):
		desk.message("Render preview","Wait for the edited speech preview to finish, or correct the highlighted sound first.")
		return
	desk.pause()
	var box=desk.popup("Render preview",594)
	var title=desk.take.trim_prefix("MW • ")
	if speech.active() and speech.is_dirty():title+="    ·    Edited preview"
	P.label(box,title,16,P.MINT,true)
	var row=P.row(box,22)
	var monitor=P.panel(row,Color("17212e"),9)
	monitor.custom_minimum_size=Vector2(245,221)
	var middle=CenterContainer.new()
	monitor.add_child(middle)
	picture=TextureRect.new()
	picture.expand_mode=TextureRect.EXPAND_IGNORE_SIZE
	picture.stretch_mode=TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	middle.add_child(picture)
	preview=build(monitor,Vector2i(384,216))
	picture.texture=preview.get_texture()
	var shader=Shader.new()
	shader.code=PREVIEW
	picture.material=ShaderMaterial.new()
	picture.material.shader=shader
	var panel=P.col(row,9,true)
	P.tag(panel,"Output")
	format=P.options(panel,["MP4 movie","PNG sequence","Transparent PNGs"],func(i):last_mode=i;refresh())
	format.select(last_mode)
	P.tag(panel,"Frame size")
	resolution=P.options(panel,["Wide     1280 × 720","Wide     1920 × 1080","Tall     720 × 1280","Tall     1080 × 1920","Square   720 × 720","Square   1080 × 1080"],func(i):last_size=i;refresh())
	resolution.select(last_size)
	var rate_row=P.row(panel,10)
	rate=P.options(rate_row,["24 fps","25 fps","30 fps","48 fps","50 fps","60 fps"],func(i):last_rate=i;refresh())
	rate.select(last_rate)
	sound=CheckBox.new()
	sound.text="Voice"
	sound.disabled=not desk.timed_audio()
	sound.button_pressed=not sound.disabled
	sound.toggled.connect(func(_v):refresh())
	rate_row.add_child(sound)
	var lens=P.row(panel,12)
	P.label(lens,"Zoom",14,P.DIM)
	zoom=HSlider.new()
	zoom.min_value=.65
	zoom.max_value=1.6
	zoom.step=.01
	zoom.value=2.-last_zoom
	P.add(lens,zoom,true)
	zoom.value_changed.connect(func(v):last_zoom=2.-v;refresh())
	details=P.paragraph(box,"",14,P.DIM)
	P.rule(box)
	var foot=P.row(box)
	P.button(foot,"Cancel",desk.dismiss,"quiet")
	P.spacer(foot)
	output=P.button(foot,"Render movie",start,"go")
	refresh()

func refresh():
	var dims=SIZES[last_size]
	var k=minf(239./dims.x,215./dims.y)
	picture.custom_minimum_size=Vector2(dims)*k
	picture.material.set_shader_parameter("alpha_grid",last_mode==2)
	preview.size=Vector2i(Vector2(dims)*k*2.)
	match_lens(dims)
	var frames=maxi(1,ceili(desk.keys[-1][0]*RATES[last_rate]-.000001))
	var note="H.264 via local FFmpeg" if last_mode==0 else "Numbered frames with a separate WAV" if sound.button_pressed and not sound.disabled else "Numbered frames"
	details.text="%s   ·   %d frames\nYour angle and lights are kept. The original take stays editable."%[note,frames]
	output.text="Render movie" if last_mode==0 else "Render frames"

func start():
	if capturing or desk.worker.busy():return
	if not desk.loaded or not desk.keys:return
	desk.dismiss()
	var dims=SIZES[last_size]
	var speech=desk.inspector.speech
	var stage=desk.stage
	var active=speech.active()
	var motion=speech.selected_motion() if active else desk.project.get("motions",{}).get(desk.take,{})
	clip=desk.take
	var view={"yaw":stage.yaw,"pitch":stage.pitch,"focus":[stage.focus.x,stage.focus.y,stage.focus.z],
		"span":stage.height,"crop":last_zoom,"light":stage.light_angle,"body":stage.body_view,
		"material":stage.material_view,"action":motion.get("action","")}
	var req={"mode":"movie","project":desk.project_path,"signature":desk.project.rig_sha256,
		"clip":clip,"format":"mp4" if last_mode==0 else "png","transparent":last_mode==2,
		"sound":sound.button_pressed and not sound.disabled,"draft":active and speech.is_dirty(),
		"width":dims.x,"height":dims.y,"fps":RATES[last_rate],"view":view}
	previous={}
	capturing=true
	cancelled=false
	failure=""
	rendered=0
	desk.begin([req])
	if desk.worker.mode!="movie":capturing=false;return
	stream=desk.worker.request.get_basename()+".frames"
	feed.call_deferred(dims,desk.keys,motion,stream)

func stop():
	cancelled=true
	desk.stop_after.disabled=true
	desk.working.text="Stopping the render…"
	if DirAccess.dir_exists_absolute(stream):marker("Cancel")

func marker(label):
	var f=FileAccess.open(stream.path_join(label),FileAccess.WRITE)
	if f:f.close()

func active_job(ticket):
	return capturing and ticket==stream and desk.worker.mode=="movie"

func send_frame(frame:Image,index):
	if frame.get_format()!=Image.FORMAT_RGBA8:frame.convert(Image.FORMAT_RGBA8)
	var base=stream.path_join("%08d"%index)
	var f=FileAccess.open(base+".part",FileAccess.WRITE)
	if not f:return false
	var ok=f.store_buffer(frame.get_data())
	f.close()
	return ok and DirAccess.rename_absolute(base+".part",base+".rgba")==OK

func feed(dims,keys,motion,ticket):
	var setup={}
	while active_job(ticket) and setup.is_empty():
		if DirAccess.dir_exists_absolute(ticket):
			if cancelled:marker("Cancel");return
			setup=desk.info(ticket.path_join("Ready.json"))
		if setup.is_empty():await get_tree().process_frame
	if not active_job(ticket):return
	if int(setup.width)!=dims.x or int(setup.height)!=dims.y or setup.clip!=clip:
		marker("Error");return
	var screen=build(self,dims)
	var stage=desk.stage
	var n=int(setup.frames)
	var fps=float(setup.fps)
	for i in n:
		while i>=4 and FileAccess.file_exists(ticket.path_join("%08d.rgba"%(i-4))) and active_job(ticket) and not cancelled:
			await get_tree().process_frame
		if not active_job(ticket) or cancelled:break
		var t=float(i)/fps
		stage.motion(motion,t)
		stage.perform(Mix.sample(keys,t))
		match_lens(dims)
		if i==0:
			for j in 2:await RenderingServer.frame_post_draw
		await RenderingServer.frame_post_draw
		if not active_job(ticket) or cancelled:break
		var image=screen.get_texture().get_image()
		if image==null or image.get_size()!=dims or not send_frame(image,i):
			marker("Error")
			failure="The renderer could not write frame %d. Check free space."%(i+1)
			break
		rendered+=1
		# Yield even with an idle encoder, so cancel and progress events run.
		await get_tree().process_frame
	if active_job(ticket) and cancelled:marker("Cancel")
	screen.queue_free()
	if ticket==stream and desk.loaded:desk.update_stage()

func finish(result):
	capturing=false
	stream=""
	if desk.loaded:desk.update_stage()
	desk.stop_after.disabled=false
	desk.stop_after.text="Stop after this character"
	if result.get("cancelled",false) or not result:return
	previous=result
	var spec=result.movie
	var path=result.file.replace("\\","/")
	var folder=result.folder.replace("\\","/")
	var body=desk.popup("Preview ready",520)
	var summary="%d × %d   ·   %d fps   ·   %d frames"%[int(spec.width),int(spec.height),int(spec.fps),int(spec.frames)]
	P.label(body,summary,16,P.MINT,true)
	P.paragraph(body,folder)
	var row=P.row(body)
	P.button(row,"Close",desk.dismiss,"quiet")
	P.spacer(row)
	P.button(row,"Show folder  ↗",func():OS.shell_open(folder),"base")
	if spec.format=="mp4":P.button(row,"Play  ↗",func():OS.shell_open(path),"go")
