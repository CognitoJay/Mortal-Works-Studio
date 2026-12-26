extends Control
const P=preload("res://paint.gd")
const Mix=preload("res://mix.gd")
const Home=preload("res://home.gd")
const Diagram=preload("res://diagram.gd")
const Stage=preload("res://stage.gd")
const Track=preload("res://track.gd")
const Worker=preload("res://worker.gd")
const Guide=preload("res://guide.gd")
const Inspector=preload("res://inspector.gd")
const PROFILES=["auto","human","monster","robot","animal"]
const FINISHES=["auto","source","fit"]
const IRIS_COLORS=["auto","slate","umber","gold","hazel","blue"]
const DIRECTIONS=["auto","+Z","-Z","+Y","-Y","+X","-X"]
const SOURCES=["glb","vrm","gltf","fbx","blend","obj","ply","stl"]
const Dialogue=preload("res://dialogue.gd")
var worker=Worker.new()
var review=preload("res://review.gd").new()
var rehearsal=Worker.new()
var voice_search=Worker.new()
var voice_list=[]
var voices_ready=false
var preferred_voice=""
var preferred_rate=0
var part_end=-1.
var part_index=-1
var action_info=[]
var gesture_info=null
var studio_info={}
var studio_values={}
var studio_original={}
var saved_studio={}
var studio_button:Button
var prefer_blacksite=false
var last_studio_poll=0.
var link_folder=""
var current_receipt=""
var applied_receipt=""
var home=Home.new()
var stage=Stage.new()
var inspector=Inspector.new()
var guide=Guide.new()
var track=Track.new()
var narrator=AudioStreamPlayer.new()
var shell:VBoxContainer
var workspace:VBoxContainer
var tabs:HBoxContainer
var clip_list:OptionButton
var clock_label:Label
var cue_label:Label
var angle_label:Label
var role:Label
var title:Label
var header_actions:HBoxContainer
var home_actions:HBoxContainer
var undo_button:Button
var redo_button:Button
var play_button:Button
var loop_button:Button
var reset_button:Button
var save_button:Button
var pose_button:Button
var clay:Button
var flip:Button
var compare:Button
var status:Label
var badge:Label
var shade:ColorRect
var card:PanelContainer
var working:Label
var percent:ProgressBar
var file_info:Label
var busy_title:Label
var queue_label:Label
var stop_after:Button
var dialog:FileDialog
var project:Dictionary={}
var project_path=""
var paths={}
var report={}
var previous_folder=""
var values={}
var history=[]
var future=[]
var stored_values={}
var mixed_pose=false
var saved_mixed=false
var exporting_frame=false
var queue=[]
var queue_total=0
var queue_errors=[]
var request_mode=""
var fitting_options={}
var held_neutral=false
var chosen_pose=""
var dirty=false
var loaded=false
var playing=false
var looping=true
var playhead=0.
var take=""
var labels=[]
var keys=[]
var scrubbing=false
var clip_preview=false
var waveform=PackedFloat32Array()
var audio:AudioStreamWAV
var timing={}
var modal:Control
var active_source=""
var banner_time=0.
var callback=Callable()
var queued_open=""
var awaiting_close=false
var diagnostics
signal leave_workspace(file:String,project:String)
signal project_ready
var back:Button
var applied_file=""
var applied_project=""

func close_workspace():
	guard(func():leave_workspace.emit("",""))

func apply_workspace():
	if not loaded:return
	if inspector.speech.is_dirty():
		guard(apply_workspace)
		return
	if dirty or (not timing and total_dose()>.0001 and not clip_preview):
		callback=use_export
		export_pose()
		return
	leave_workspace.emit(paths.rig,project_path)

func use_export():
	if applied_file:leave_workspace.emit(applied_file,applied_project)

signal ui_failure(why:String)
signal saved(mode:String,result:Dictionary)

func _ready():
	if "--self-test" in OS.get_cmdline_user_args():set_meta("testing",true)
	get_tree().auto_accept_quit=false
	get_window().min_size=Vector2i(1050,680)
	theme=P.style()
	add_child(worker)
	review.desk=self
	add_child(review)
	add_child(rehearsal)
	add_child(voice_search)
	voice_search.complete.connect(func(_mode,r):voices_loaded(r.get("voices",[])))
	voice_search.problem.connect(func(_mode,_reason):voices_loaded([]))
	rehearsal.complete.connect(func(_mode,r):
		if loaded and is_instance_valid(inspector.speech):inspector.speech.success(r))
	rehearsal.problem.connect(func(_mode,reason):
		if loaded and is_instance_valid(inspector.speech):inspector.speech.failed(reason))
	add_child(narrator)
	worker.progress.connect(show_job)
	worker.complete.connect(job_complete)
	worker.problem.connect(job_error)
	get_window().files_dropped.connect(accept_paths)
	var bg=ColorRect.new()
	bg.color=P.BASE
	add_child(bg)
	P.fill(bg)
	shell=P.col(self,0)
	P.fill(shell)
	build_header()
	P.rule(shell)
	P.add(shell,home,true,true)
	home.choose.connect(choose)
	home.launch.connect(open_project)
	home.browse_folder.connect(browse)
	home.example.connect(example)
	build_workspace()
	P.rule(shell)
	build_footer()
	build_wait()
	refresh_home()
	go_home()

func build_header():
	var header=P.row(P.pad(P.panel(shell,P.PANEL),21,13),14)
	back=P.button(header,"‹  FACE RIG",close_workspace,"base","Return to the character without applying changes")
	var brand=P.row(header,10)
	P.label(brand,"PERFORMANCE",18,P.MINT,true)
	P.spacer(header,false,8)
	P.rule(header,true)
	header_actions=P.row(header,8,true)
	P.button(header_actions,"Home",func():guard(go_home),"quiet","Return to the project list")
	P.button(header_actions,"Open",func():choose("all"),"base","Rig another character or open a pose  •  Ctrl+O")
	P.button(header_actions,"Fit options",func():choose("options"),"quiet")
	P.spacer(header_actions,false,8)
	title=P.label(header_actions,"",17,P.INK,true,true)
	undo_button=P.button(header_actions,"Undo",undo,"quiet","Undo a pose change  •  Ctrl+Z")
	redo_button=P.button(header_actions,"Redo",redo,"quiet","Restore a pose change  •  Ctrl+Y")
	P.rule(header_actions,true)
	save_button=P.button(header_actions,"Save session",save_session,"base","Keep a new editable pose in Takes  •  Ctrl+S")
	pose_button=P.button(header_actions,"Export pose",export_pose,"go","Write the current expression to a new GLB")
	P.button(header_actions,"Files  ↗",browse,"quiet","Open this take's folder")
	home_actions=P.row(header,16,true)
	P.label(home_actions,"Character tools",15,P.DIM)
	P.spacer(home_actions)
	P.button(home_actions,"Quick guide",help_dialog,"quiet")
	P.button(home_actions,"Verify build",verify_build,"base")

func build_footer():
	var foot=P.row(P.pad(P.panel(shell,P.PANEL),24,9),12)
	badge=P.label(foot,"●  LOCAL",12,P.MINT,true,false,true)
	P.rule(foot,true)
	status=P.label(foot,"",13,P.DIM,false,true)
	role=P.label(foot,"",13,P.MUTED,false,false,true)
	P.button(foot,"?",help_dialog,"quiet","Keyboard shortcuts and quick guide  •  F1").custom_minimum_size=Vector2(32,24)

func build_workspace():
	workspace=P.col(shell,0,true,true)
	var center=P.row(workspace,0,true,true)
	var canvas=P.col(center,0,true,true)
	var toolbar=P.row(P.pad(P.panel(canvas,P.PANEL),17,8),5)
	P.button(toolbar,"Front",stage.home.bind(0.),"quiet","Front view   F")
	P.button(toolbar,"¾",stage.home.bind(.65),"quiet","Turn 37 degrees")
	P.button(toolbar,"Profile",stage.home.bind(PI*.5),"quiet","Side view")
	flip=P.button(toolbar,"Flip view",flip_view,"quiet","View the other side")
	P.rule(toolbar,true)
	P.button(toolbar,"Eyes",stage.gaze,"quiet","Frame the eyes   E")
	P.button(toolbar,"Mouth",stage.closeup,"quiet","Frame the lips   M")
	P.button(toolbar,"Fit",stage.home,"quiet","Frame the face   Home")
	P.button(toolbar,"Body",stage.whole,"quiet","Frame the full character   B")
	P.spacer(toolbar)
	clay=P.button(toolbar,"Clay",toggle_clay,"base","Inspect the surface without textures")
	compare=P.button(toolbar,"Hold for neutral",Callable(),"base","Hold to compare with rest   N")
	compare.button_down.connect(neutral.bind(true))
	compare.button_up.connect(neutral.bind(false))
	P.rule(canvas)
	var lens=Control.new()
	P.add(canvas,lens,true,true)
	var backdrop=ColorRect.new()
	backdrop.color=Color.WHITE
	backdrop.mouse_filter=Control.MOUSE_FILTER_IGNORE
	var mat=ShaderMaterial.new()
	mat.shader=Shader.new()
	mat.shader.code="shader_type canvas_item; void fragment(){ float d=length((UV-vec2(.5,.4))*vec2(1.,.86)); COLOR=vec4(mix(vec3(.205,.244,.276),vec3(.078,.095,.116),smoothstep(.06,.8,d)),1.); }"
	backdrop.material=mat
	lens.add_child(backdrop)
	P.fill(backdrop)
	lens.add_child(stage)
	P.fill(stage)
	stage.view_changed.connect(view_changed)
	var overlay=P.pad(lens,17,13)
	P.fill(overlay)
	overlay.mouse_filter=Control.MOUSE_FILTER_IGNORE
	var hud=P.col(overlay)
	hud.mouse_filter=Control.MOUSE_FILTER_IGNORE
	angle_label=P.label(hud,"",13,P.INK,true,false,true)
	P.spacer(hud,true)
	var hints=P.row(hud,8)
	hints.mouse_filter=Control.MOUSE_FILTER_IGNORE
	P.label(hints,"Drag to orbit     •     Right drag to pan     •     Scroll to zoom",13,Color("b5c1c8"),false,true)
	var lighting=HSlider.new()
	lighting.min_value=-1.9
	lighting.max_value=1.9
	lighting.step=.01
	lighting.value=0.
	lighting.custom_minimum_size=Vector2(108,22)
	lighting.value_changed.connect(func(v):stage.light_angle=v;stage.aim())
	lighting.tooltip_text="Rotate the studio lights"
	P.tag(hints,"Light")
	hints.add_child(lighting)
	lens.add_child(guide)
	P.fill(guide)
	guide.hide()
	guide.changed.connect(func():inspector.update_guide())
	P.rule(center,true)
	inspector.desk=self
	inspector.custom_minimum_size.x=391
	P.add(center,inspector,false,true)
	P.rule(workspace)
	build_transport()

func build_transport():
	var strip=P.col(P.pad(P.panel(workspace,P.PANEL),21,11),9)
	var buttons=P.row(strip,10)
	play_button=P.button(buttons,"▶   Play",toggle_play,"go","Play or pause   Space")
	play_button.custom_minimum_size.x=100
	P.button(buttons,"|◀",func():seek(0.),"quiet","First frame")
	P.button(buttons,"‹",step.bind(-1),"quiet","Previous frame   Left")
	P.button(buttons,"›",step.bind(1),"quiet","Next frame   Right")
	loop_button=P.button(buttons,"Loop",toggle_loop,"active","Repeat the current take")
	P.spacer(buttons,false,4)
	clip_list=P.options(buttons,[],select_clip,false)
	clip_list.custom_minimum_size.x=207
	clock_label=P.label(buttons,"00:00.00  /  00:00.00",14,P.DIM,false,false,true)
	cue_label=P.label(buttons,"",15,P.GOLD,true,true)
	P.button(buttons,"Render",review.settings,"base","Render the selected animation as a movie or clean frames")
	studio_button=P.button(buttons,"Apply to Studio",apply_workspace,"go","Use this pose or play this dialogue with the Studio transport")
	reset_button=P.button(buttons,"Return to pose",end_playback,"base","Stop the preview and restore the editable controls   Esc")
	strip.add_child(track)
	track.clip_contents=true
	track.scrub.connect(scrub)
	track.finished_scrub.connect(func():scrubbing=false)
	track.quick_cue.connect(func(i):inspector.speech.edit_cue(i))
	track.change_cut.connect(func(i,t,final):inspector.speech.change_cut(i,t,final))

func build_wait():
	shade=ColorRect.new()
	shade.color=Color(0.018,.033,.051,.83)
	add_child(shade)
	P.fill(shade)
	var centered=CenterContainer.new()
	shade.add_child(centered)
	P.fill(centered)
	card=P.panel(centered,P.PANEL,13,false,false,P.EDGE)
	card.custom_minimum_size.x=512
	var inside=P.col(P.pad(card,32,27),15)
	var top=P.row(inside)
	P.tag(top,"Mortal Works     /     Face",P.MINT)
	P.spacer(top)
	queue_label=P.label(top,"",13,P.GOLD,true,false,true)
	busy_title=P.label(inside,"Fitting the face",26,P.INK,true)
	file_info=P.label(inside,"",15,P.DIM,false,true)
	percent=ProgressBar.new()
	percent.show_percentage=false
	percent.custom_minimum_size.y=6
	inside.add_child(percent)
	working=P.label(inside,"",15,P.INK,false,true)
	stop_after=P.button(inside,"Stop after this character",stop_queue,"base")
	shade.hide()


func info(path:String)->Dictionary:
	if not path or not FileAccess.file_exists(path):return {}
	var f=FileAccess.open(path,FileAccess.READ)
	if f==null or f.get_length()>128*1024*1024:return {}
	var data=JSON.parse_string(f.get_as_text())
	f.close()
	return data if data is Dictionary else {}

func resolve(folder:String,name:String)->String:
	var s=name.replace("\\","/")
	if s.is_absolute_path():return s.simplify_path()
	return folder.path_join(s).simplify_path()

func recents_file()->String:
	return worker.base.path_join("Cache/Temp/qa-recent.json" if get_meta("testing",false) else "Cache/recent.json")

func link_file():
	return recents_file().get_basename()+"-studio.json"

func lookup_studio():
	link_folder=""
	current_receipt=""
	applied_receipt=""
	check_studio()

func remember_studio():
	var path=link_file()
	var current=info(path)
	var key=str(project.get("rig_sha256",""))
	current.erase(key)
	while current.size()>=60:current.erase(current.keys()[0])
	current[key]={"studio":link_folder,"received":applied_receipt}
	var f=FileAccess.open(path,FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify(current))
		f.close()

func check_studio():
	studio_button.text="Apply to Studio"
	P.tint(studio_button,"go")

func studio_dialog():
	if not loaded or worker.busy():return
	pause()
	check_studio()
	var box=popup("Mortal Works Studio",556)
	var changed=inspector.speech.is_dirty()
	if changed:
		P.paragraph(box,"Export your speech edits to play the revised take in Studio. You can still send an individual frame.",15,P.GOLD)
	else:
		P.paragraph(box,"Use Studio’s camera, timeline and pose controls. Each session has a separate profile and saves its work beside this project.")
	var folder=OS.get_environment("MW_STUDIO_ROOT")
	if not folder:folder=worker.base.get_base_dir().path_join("Mortal-Works-Studio")
	var lines=P.col(box,9)
	if preload("res://blacksite.gd").available(folder):
		var theme_choice=CheckBox.new()
		theme_choice.text="Use the installed Blacksite interface"
		theme_choice.button_pressed=prefer_blacksite
		theme_choice.toggled.connect(func(enabled):prefer_blacksite=enabled)
		lines.add_child(theme_choice)
	else:prefer_blacksite=false
	if keys and not changed:
		var label="Play with voice" if timed_audio() else "Play saved clip"
		P.button(lines,label+"     /     "+take.trim_prefix("MW • "),func():send_studio(false),"go")
	if clip_preview:
		P.button(lines,"Open this frame as a pose",func():send_studio(true,true),"base")
	P.button(lines,"Open the editable pose",func():send_studio(true),"base" if keys and not changed else "go")
	if link_folder:
		P.rule(box)
		if current_receipt:
			P.button(box,"Load the saved Studio pose",receive_studio,"go" if current_receipt!=applied_receipt else "base")
		else:
			P.paragraph(box,"Use Save on the Face Rig page in Studio. Return here to pick up the pose.",14,P.DIM)
		P.button(box,"Open Studio session folder  ↗",func():OS.shell_open(link_folder),"quiet")
	P.paragraph(box,"Uses the local Studio R12 installation in a separate window. F9 toggles the recording.",13,P.MUTED)

func send_studio(as_pose:bool,sample:=false):
	dismiss()
	var request={"mode":"studio","project":project_path,"clip":take,"as_pose":as_pose,"whole":stage.body_view,"blacksite":prefer_blacksite}
	if as_pose:
		request.values=Mix.sample(keys,playhead) if sample else values.duplicate()
		request.composed=true if sample else mixed_pose
		request.studio_values={} if sample else studio_values.duplicate()
	begin([request])

func receive_studio():
	dismiss()
	guard(begin.bind([{"mode":"receive","project":project_path,"studio":link_folder}]))

func refresh_home(extra:=""):
	var list=info(recents_file()).get("projects",[])
	if extra:
		list.erase(extra)
		list.push_front(extra)
	var entries=[]
	var available=[]
	var runs=worker.base.path_join("Runs")
	var dirs=Array(DirAccess.get_directories_at(runs))
	dirs.sort_custom(func(a,b):return FileAccess.get_modified_time(runs.path_join(a+"/Face.mwface"))>FileAccess.get_modified_time(runs.path_join(b+"/Face.mwface")))
	for d in dirs.slice(0,12):
		var file=runs.path_join(d+"/Face.mwface")
		if file not in list:list.append(file)
	for path in list:
		if not path is String or not FileAccess.file_exists(path):continue
		available.append(path)
		if entries.size()>=3:continue
		var p=info(path)
		if not p.has_all(["guides","source","profile","rig"]):continue
		var base_name=str(p.get("original",p.source)).replace("\\","/").get_file().get_basename()
		if base_name in ["Face","Body","Posed","Dialogue","Pose","Motion Library"]:base_name=p.get("actor",base_name)
		entries.append({"path":path,"name":base_name,"image":resolve(path.get_base_dir(),p.get("reference","Reference.png")),
			"profile":p.profile,"type":path.get_file().get_basename()})
	if extra:
		var file=FileAccess.open(recents_file(),FileAccess.WRITE)
		if file:
			file.store_string(JSON.stringify({"projects":available.slice(0,10)}))
			file.close()
	var examples=[]
	for idx in home.character.item_count:
		var present=FileAccess.file_exists(example_path(idx))
		home.character.set_item_disabled(idx,not present)
		if present:examples.append(idx)
	home.demo.get_parent().visible=not examples.is_empty()
	if not examples.is_empty() and home.character.selected not in examples:home.character.select(examples[0])
	home.refresh(entries)

func example_path(idx:=1):
	return worker.base.path_join("Example/"+["Moss","Aster","Nia"][idx]+".glb")
func example():
	var source=example_path(home.character.selected)
	guard(begin.bind([{"mode":"example","source":source,"character":source.get_file().get_basename(),
		"save_example":not get_meta("testing",false),"test_line":true}]))

func find_voices():
	if not voices_ready and not voice_search.busy():
		voice_search.start({"mode":"voices"})

func voices_loaded(found:Array):
	voices_ready=true
	voice_list=found
	if loaded and is_instance_valid(inspector.speech):inspector.speech.show_voices()

func go_home():
	pause()
	workspace.hide()
	header_actions.hide()
	home_actions.show()
	home.show()
	if loaded:
		loaded=false
		stage.clear()
		project={}
		project_path=""
		guide.clear()
		audio=null
		narrator.stream=null
		timing={}
		values={}
		keys=[]
		dirty=false
	role.text="OFFLINE   /   WINDOWS"
	note("Source files stay untouched. Each fit gets its own folder.")
	get_window().title="Mortal Works Studio    /    Face Rig"

func note(msg:String,bad:=false):
	status.text=msg.replace("\n"," ")
	status.tooltip_text=msg
	status.add_theme_color_override("font_color",P.RED if bad else P.DIM)

func guard(run:Callable):
	if worker.busy() or modal or dialog:return
	if loaded and inspector.speech.is_dirty():
		var draft_box=popup("Unsaved dialogue")
		P.paragraph(draft_box,"This take has speech edits. Export them first to keep a copy.")
		var options=P.row(draft_box)
		P.button(options,"Stay",dismiss,"quiet")
		P.spacer(options)
		P.button(options,"Discard edits",func():
			dismiss()
			inspector.speech.switch_mode(true)
			inspector.speech.revert()
			guard(run),"base")
		P.button(options,"Export take",func():
			dismiss()
			inspector.show_tab("Speech")
			inspector.speech.switch_mode(true)
			inspector.speech.submit(),"go")
		return
	if not dirty:run.call();return
	var body=popup("Unsaved pose")
	P.paragraph(body,"Save a new session before leaving this character?")
	var bar=P.row(body)
	P.button(bar,"Stay",dismiss,"quiet")
	P.spacer(bar)
	P.button(bar,"Discard edits",func():dismiss();run.call(),"base")
	P.button(bar,"Save & continue",func():dismiss();callback=run;save_session(),"go")

func _notification(what):
	if what==NOTIFICATION_WM_CLOSE_REQUEST:
		if worker.busy():
			note("This local job is still running. Wait for its output before closing.")
			return
		if modal:dismiss();return
		close_workspace()
	if what==NOTIFICATION_WM_WINDOW_FOCUS_OUT and held_neutral:neutral(false)

func popup(heading:String,width:=500)->VBoxContainer:
	if modal:dismiss()
	modal=ColorRect.new()
	modal.color=Color(.01,.02,.035,.77)
	add_child(modal)
	P.fill(modal)
	var center=CenterContainer.new()
	modal.add_child(center)
	P.fill(center)
	var box=P.panel(center,P.PANEL,13,false,false,P.EDGE)
	box.custom_minimum_size=Vector2(width,0)
	var body=P.col(P.pad(box,26,23),15)
	var line=P.row(body)
	P.label(line,heading,22,P.INK,true,true)
	P.button(line,"×",dismiss,"quiet","Close   Esc")
	return body

func dismiss():
	if modal:
		modal.queue_free()
		modal=null

func message(heading:String,reason:String):
	var box=popup(heading,540)
	P.paragraph(box,reason.left(1200))
	P.button(box,"Close",dismiss,"go").size_flags_horizontal=Control.SIZE_SHRINK_END

func eye_choices(grid,features):
	P.label(grid,"Sculpted eyes",15,P.DIM)
	var finish=P.options(grid,["Automatic","Original","Fit irises"],Callable())
	finish.select(maxi(0,FINISHES.find(features.get("eye_finish","auto"))))
	finish.tooltip_text="Automatic adds irises to unpainted sockets and low-detail human eyes. Original keeps the painted eyes."
	P.label(grid,"Iris color",15,P.DIM)
	var hue=P.options(grid,["Automatic","Slate","Umber","Gold","Hazel","Blue"],Callable())
	hue.select(maxi(0,IRIS_COLORS.find(features.get("iris","auto"))))
	hue.disabled=finish.selected==1
	finish.item_selected.connect(func(i):hue.disabled=i==1)
	return [finish,hue]

func change_eyes():
	var body=popup("Eye appearance",530)
	P.paragraph(body,"Automatic adds moving irises to bare sockets and low-detail human eyes. Choose Original for the painted surface or Fit irises to cover painted eyes on a fused mesh.")
	var features=project.guides.features.duplicate(true)
	var choices=eye_choices(P.grid(body,2,10),features)
	P.paragraph(body,"Creates a new fit. The current dialogue will follow the new rig. The original files stay in their folder." if timing else "Creates a new fit from the same character. Your previous rig and takes stay in their folder.",14)
	var line=P.row(body)
	P.spacer(line)
	P.button(line,"Cancel",dismiss,"quiet")
	var run=func():
		features.eye_finish=FINISHES[choices[0].selected]
		features.iris=IRIS_COLORS[choices[1].selected]
		dismiss()
		guard(apply_fit.bind(features))
	P.button(line,"Refit a new copy",run,"go")

func options_dialog():
	var body=popup("Fit options",564)
	body.add_theme_constant_override("separation",11)
	P.paragraph(body,"Apply these choices to the next import.")
	var grid=P.grid(body,2,12)
	P.label(grid,"Anatomy",15,P.DIM)
	var profile=P.options(grid,["Automatic","Human","Monster","Robot","Animal / muzzle"],Callable())
	P.label(grid,"Faces toward",15,P.DIM)
	var forward=P.options(grid,DIRECTIONS,Callable())
	P.label(grid,"Up axis",15,P.DIM)
	var up=P.options(grid,DIRECTIONS,Callable())
	var optics=eye_choices(grid,{})
	var keep=CheckBox.new()
	keep.text="Keep original vertices and triangles"
	body.add_child(keep)
	keep.toggled.connect(func(checked):
		optics[0].disabled=checked
		optics[1].disabled=checked or optics[0].selected==1
	)
	P.paragraph(body,"A connected mesh may need new edges to open the lips. The default fit makes these changes only in the new GLB.",14)
	var studio=CheckBox.new()
	studio.text="Fit body first in Mortal Works Studio"
	body.add_child(studio)
	P.paragraph(body,"Use the nearby Studio worker on an unrigged character. Existing skin and clothing weights are kept.",14)
	var line=P.row(body)
	P.spacer(line)
	P.button(line,"Cancel",dismiss,"quiet")
	var fit=func():
		if forward.selected and up.selected and forward.text.right(1)==up.text.right(1):
			message("Orientation conflict","The face direction and up direction must use different axes.")
			return
		fitting_options={"profile":PROFILES[profile.selected],"forward":DIRECTIONS[forward.selected],"up":DIRECTIONS[up.selected],"keep":keep.button_pressed,"studio_body":studio.button_pressed}
		if not keep.button_pressed:
			fitting_options.eye_finish=FINISHES[optics[0].selected]
			fitting_options.iris=IRIS_COLORS[optics[1].selected]
		dismiss()
		choose("source_options")
	P.button(line,"Choose character",fit,"go")

func choose(kind:String):
	if worker.busy() or dialog:return
	if kind=="options":options_dialog();return
	var labels_by_kind={"all":"Rig characters or open a project","source":"Choose a 3D character","source_options":"Choose a 3D character",
		"project":"Open a facial project","take":"Reuse another saved dialogue on this face","wav":"Choose a voice recording","cues":"Choose a timed cue sheet","text":"Load a transcript","pose":"Open a facial or Studio pose"}
	dialog=FileDialog.new()
	dialog.title=labels_by_kind[kind]
	dialog.access=FileDialog.ACCESS_FILESYSTEM
	dialog.use_native_dialog=true
	dialog.file_mode=FileDialog.FILE_MODE_OPEN_FILES if kind in ["all","source","source_options"] else FileDialog.FILE_MODE_OPEN_FILE
	match kind:
		"all":dialog.filters=PackedStringArray(["*.mwface, *.glb, *.fbx, *.vrm, *.blend, *.obj, *.gltf, *.ply, *.stl ; Facial projects and 3D characters"])
		"source","source_options":dialog.filters=PackedStringArray(["*.glb, *.fbx, *.vrm, *.blend, *.obj, *.gltf, *.ply, *.stl ; 3D characters"])
		"project","take":dialog.filters=PackedStringArray(["*.mwface ; Mortal Works Face"])
		"wav":dialog.filters=PackedStringArray(["*.wav, *.mp3, *.flac, *.m4a, *.ogg, *.opus, *.aac, *.aiff, *.aif ; Voice recordings"])
		"text":dialog.filters=PackedStringArray(["*.txt ; UTF-8 transcript"])
		"pose":dialog.filters=PackedStringArray(["*.json ; Face or Studio pose"])
		"cues":dialog.filters=PackedStringArray(["*.json, *.csv, *.tsv, *.textgrid, *.srt, *.vtt ; Timed sounds and subtitles"])
	add_child(dialog)
	dialog.current_dir=previous_folder if previous_folder else worker.base.path_join("Runs" if kind=="project" else "Example") if DirAccess.dir_exists_absolute(worker.base.path_join("Example")) else worker.base
	dialog.canceled.connect(close_picker)
	dialog.files_selected.connect(picker_done.bind(kind))
	dialog.file_selected.connect(func(file):picker_done(PackedStringArray([file]),kind))
	dialog.popup_centered_ratio(.75)

func close_picker():
	if dialog:
		dialog.queue_free()
		dialog=null

func picker_done(files:PackedStringArray,kind:String):
	close_picker()
	if kind!="source_options":fitting_options={}
	if kind=="pose" and files.size():read_pose(files[0]);return
	if kind=="take" and files.size() and loaded:inspector.speech.reuse_line(files[0]);return
	accept_paths(files)

func accept_paths(files:PackedStringArray):
	if not files.size() or worker.busy() or modal or dialog:return
	var list=[]
	for original in files:
		var s=original.replace("\\","/").simplify_path()
		if s.begins_with("//"):continue
		if DirAccess.dir_exists_absolute(s):
			var recording=s.path_join("output.wav")
			var timing=s.path_join("cues.json")
			if not FileAccess.file_exists(timing):timing=s.path_join("face-cues.json")
			if not FileAccess.file_exists(recording) or not FileAccess.file_exists(timing):
				message("Choose a Speech run","Drop a folder with output.wav and its cues.json or face-cues.json. For other formats drop the individual files.")
				return
			list.append(recording)
			list.append(timing)
		elif FileAccess.file_exists(s):list.append(s)
	if not list:return
	previous_folder=list[0].get_base_dir()
	if loaded and list.size()==1 and list[0].get_extension().to_lower()=="json":
		var probe=info(list[0])
		if probe.has("controls") or probe.has("export_sha256"):
			read_pose(list[0])
			return
	var assets=[]
	var attached=[]
	var options=fitting_options.duplicate()
	fitting_options={}
	var data={}
	var companion=""
	for path in list:
		var ext=path.get_extension().to_lower()
		if ext in SOURCES or ext=="mwface":
			assets.append(path)
			continue
		if ext=="json":
			var pose=info(path)
			if pose.has("controls") or pose.has("export_sha256"):
				if companion:
					message("Choose one pose","Drop one pose JSON with the matching character.")
					return
				companion=path
				continue
		var field="wav" if ext in Dialogue.AUDIO else ("cues" if ext in Dialogue.SHEETS else ("transcript" if ext=="txt" else ""))
		if not field or data.has(field):
			message("Check the files","Choose 3D models or a project with at most one recording, transcript and timing file.")
			return
		data[field]=path
		attached.append(path)
	if companion and assets.size()!=1:
		message("Choose a character","Drop the pose with its matching GLB or facial project.")
		return
	if not assets:
		if loaded:inspector.speech.accept_files(attached)
		else:message("Open a character first","Drop a character together with the recording, transcript or timing file.")
		return
	if data.has("transcript"):
		var read_text=FileAccess.open(data.transcript,FileAccess.READ)
		if not read_text or read_text.get_length()>65536:
			message("Transcript","Use a plain UTF-8 transcript up to 64 KB.")
			return
		data.text=read_text.get_as_text().trim_prefix("\ufeff").strip_edges()
		read_text.close()
		data.erase("transcript")
	var batch=[]
	for src in assets:
		var job={}
		if src.get_extension().to_lower()=="mwface":
			job={"mode":"open","project":src}
		else:
			job={"mode":"fit","source":src}
			job.merge(options,true)
			if home.visible and home.voice_check.button_pressed and not data and not companion:
				job.test_line=true
			if get_meta("testing",false):job.temporary=true
		if data:job.dialogue=data.duplicate()
		if companion:job.pose_file=companion
		batch.append(job)
	guard(begin.bind(batch))

func open_project(path:String):
	guard(begin.bind([{"mode":"open","project":path}]))

func read_pose(path:String):
	if loaded:guard(begin.bind([{"mode":"read_pose","project":project_path,"file":path}]))

func begin(batch:Array):
	if worker.busy():return
	queue=batch.duplicate(true)
	queue_total=batch.size()
	queue_errors=[]
	next_job()

func next_job():
	if not queue.size():return
	pause()
	var job=queue.pop_front()
	active_source=job.get("source",job.get("project",""))
	busy_title.text={"fit":"Fitting the face","open":"Opening project","speech":"Building speech","pose":"Exporting pose","save":"Saving session","refit":"Applying guides","verify":"Checking installation","blend":"Building animation scene"}.get(job.mode,"Processing")
	file_info.text=active_source.get_file()
	if job.mode=="example":busy_title.text="Rigging the example"
	if job.mode=="studio":busy_title.text="Opening Mortal Works Studio"
	if job.mode=="receive":busy_title.text="Loading Studio pose"
	if job.mode=="movie":
		busy_title.text="Rendering preview"
		stop_after.text="Cancel render"
	stop_after.visible=job.mode=="movie" or not queue.is_empty()
	queue_label.text=("%d  /  %d"%[queue_total-queue.size(),queue_total]) if queue_total>1 else "LOCAL"
	if job.get("studio_values",{}):job.studio_original=studio_original.duplicate()
	worker.start(job)

func stop_queue():
	if worker.mode=="movie":review.stop();return
	queue.clear()
	stop_after.hide()
	queue_label.text="LAST CHARACTER"

func show_job(amount:float,msg:String):
	shade.show()
	working.text=msg
	percent.value=amount

func job_error(mode:String,reason:String):
	shade.hide()
	if mode=="movie":
		if review.failure:reason=review.failure
		review.finish({})
	callback=Callable()
	queue_errors.append(active_source.get_file()+"    "+reason)
	note(reason,true)
	ui_failure.emit(reason)
	if not queue.is_empty():next_job();return
	var box=popup("Check the input" if mode!="verify" else "Build check failed",588)
	P.paragraph(box,"\n".join(queue_errors.slice(0,5)).left(1300),15,P.INK)
	if mode in ["fit","refit"]:
		P.paragraph(box,"Try a profile or orientation override. For multiple characters, export the one you want to rig on its own.")
		P.button(box,"Fit options",func():dismiss();options_dialog(),"base")
	P.button(box,"Close",dismiss,"go")

func job_complete(mode:String,result:Dictionary):
	shade.hide()
	note(result.message)
	if mode=="movie":
		review.finish(result)
		saved.emit(mode,result)
		return
	if result.get("warning",""):queue_errors.append(active_source.get_file()+"    "+result.warning)
	if mode=="verify":message("Build check",result.message);return
	if mode=="studio":
		link_folder=result.studio.replace("\\","/")
		applied_receipt=""
		remember_studio()
		check_studio()
		saved.emit(mode,result)
		return
	if mode in ["read_pose","receive"]:
		if mode=="receive":
			applied_receipt=current_receipt
			remember_studio()
			check_studio()
		remember()
		values=result.values.duplicate()
		studio_values=result.studio_values.duplicate()
		studio_original=result.get("studio_original",{})
		mixed_pose=result.mixed_pose
		chosen_pose="Studio pose" if studio_values else "Loaded pose"
		inspector.show_tab("Controls")
		end_playback()
		update_edit()
		saved.emit(mode,result)
		return
	if mode in ["pose","save","blend"]:
		if mode=="pose":
			applied_file=str(result.file).replace("\\","/")
			applied_project=str(result.project).replace("\\","/")
		if mode!="blend" and not exporting_frame:
			dirty=false
			stored_values=values.duplicate()
			saved_studio=studio_values.duplicate()
			saved_mixed=mixed_pose
		exporting_frame=false
		paths.folder=result.folder.replace("\\","/")
		refresh_home(result.project.replace("\\","/"))
		if mode=="save":
			project_path=result.project.replace("\\","/")
			title.tooltip_text=project_path
		update_edit()
		saved.emit(mode,result)
		note(result.message+"    •    "+result.file+"     ·     Files opens this folder")
		if callback.is_valid():
			var done=callback
			callback=Callable()
			done.call()
		return
	if not queue.is_empty():
		refresh_home(result.project.replace("\\","/"))
		next_job()
		return
	show_job(100.,"Opening the 3D preview")
	await get_tree().process_frame
	await get_tree().process_frame
	action_info=result.get("actions",[])
	gesture_info=result.get("gesture")
	studio_info=result.get("studio",{})
	studio_original=result.get("studio_original",{})
	if result.get("dialogue",false):mode="speech"
	load_character(result.project.replace("\\","/"),mode,result.message,result.get("pose_override",{}))
	shade.hide()
	if result.get("play_example",false) and loaded and project_path==result.project.replace("\\","/") and timing.get("clip","")==take:
		if playing:pause()
		if looping:toggle_loop()
		toggle_play()
		note(result.message+"    •    Test line saved. Choose New dialogue for another line.")
	if queue_errors.size():message("Some characters need review","\n".join(queue_errors.slice(0,5)))

func browse():
	var folder=paths.get("folder",worker.base.path_join("Runs")) if loaded else worker.base.path_join("Runs")
	OS.shell_show_in_file_manager(folder,true)


func load_character(path:String,mode:String,detail:String,pose_override:Dictionary={}):
	var data=info(path)
	if not data.has_all(["rig","values","controls","presets","sequences","guides","source","profile"]):
		job_error(mode,"The project data could not be read.")
		return
	var folder=path.get_base_dir()
	var links={"folder":folder}
	for key in ["rig","audio","report","timing","source"]:
		if data.get(key):links[key]=resolve(folder,data[key])
	links.reference=resolve(folder,data.get("reference","Reference.png"))
	links.guides=resolve(folder,data.get("guides_image","Guides.png"))
	if action_info and not data.get("actions",[]):data.actions=action_info
	action_info=[]
	if gesture_info!=null:data.gesture=gesture_info
	gesture_info=null
	if studio_info:data.studio=studio_info
	studio_info={}
	var error=stage.open(links.rig,data,loaded and mode in ["speech","refit"])
	if error:
		job_error(mode,error+"\nThe saved files are in "+folder)
		return
	home.hide()
	home_actions.hide()
	workspace.show()
	header_actions.show()
	loaded=true
	project=data
	studio_values=data.get("studio_values",{}).duplicate()
	saved_studio=studio_values.duplicate()
	project_path=path
	paths=links
	report=info(paths.get("report",""))
	values=data.values.duplicate()
	stored_values=values.duplicate()
	mixed_pose=data.get("mixed_pose",false)
	saved_mixed=mixed_pose
	exporting_frame=false
	history.clear()
	future.clear()
	dirty=false
	if pose_override:
		values=pose_override.values.duplicate()
		studio_values=pose_override.studio_values.duplicate()
		mixed_pose=pose_override.mixed_pose
	held_neutral=false
	chosen_pose="Neutral" if is_zero_approx(total_dose()) else ""
	if studio_values:chosen_pose="Studio pose"
	clip_preview=false
	playing=false
	timing=info(paths.get("timing",""))
	load_audio(paths.get("audio",""))
	guide.clear()
	guide.hide()
	var original=str(data.get("original",data.source)).replace("\\","/").get_file()
	title.text=data.get("actor",original.get_basename()) if original.get_basename() in ["Face","Body","Posed","Dialogue","Pose"] else original.get_basename()
	title.tooltip_text=path
	get_window().title=title.text+"    •    Face Rig    /    Mortal Works Studio"
	role.text=("%s   /   %d CHANNELS   /   %d CLIPS"%[data.profile.to_upper(),stage.drives.size(),data.sequences.size()])
	labels=data.sequences.keys()
	clip_list.clear()
	for item in labels:clip_list.add_item(item.trim_prefix("MW • "))
	take=""
	keys=[]
	part_end=-1.
	inspector.start(mode)
	if pose_override and mode!="speech":inspector.show_tab("Controls")
	view_changed()
	update_edit()
	update_stage()
	var clip=maxi(0,labels.find(data.get("selected","")))
	if labels.size():
		clip_list.select(clip)
		select_clip(clip)
	play_button.disabled=labels.is_empty()
	if mode=="speech":
		note(detail+("    •    New take saved. Play to check it against the voice." if audio else "    •    Animation saved. Play to review the timing."))
		if timing.get("guesses",[]).size():note(detail+"    •    Check estimated words in Speech.")
	else:note(detail+"     •     "+report.get("detection","")+"     •     "+report.get("mouth",{}).get("route",""))
	if stage.drives.size()!=data.controls.size():
		note("Preview matched %d of %d facial channels. Inspect the GLB before export."%[stage.drives.size(),data.controls.size()],true)
	refresh_home(path)
	lookup_studio()
	project_ready.emit()

func load_audio(path:String):
	narrator.stop()
	narrator.stream=null
	audio=null
	waveform.clear()
	if not path or not FileAccess.file_exists(path):return
	var sound=AudioStreamWAV.load_from_file(path)
	if not sound:return
	audio=sound
	narrator.stream=audio
	if sound.format!=AudioStreamWAV.FORMAT_16_BITS:return
	var data=sound.data
	var channels=2 if sound.stereo else 1
	var width=maxi(1,roundi(sound.mix_rate/240.))*channels*2
	var end=data.size()-1
	var skip=maxi(1,int(width/(160*channels)))*channels*2
	for i in range(0,end,width):
		var high=0.
		for j in range(i,mini(i+width,end),skip):
			high=maxf(high,absi(data.decode_s16(j))/32768.)
			if channels==2 and j+2<end:high=maxf(high,absi(data.decode_s16(j+2))/32768.)
		waveform.append(sqrt(high))

func view_changed():
	if not is_instance_valid(angle_label):return
	var view="FRONT" if absf(stage.yaw)<.03 else "%+.0f°"%rad_to_deg(stage.yaw)
	angle_label.text="  "+view+"     /     "+("NEUTRAL" if held_neutral else ("MOTION" if clip_preview else (chosen_pose.to_upper() if chosen_pose else "CUSTOM")))

func flip_view():
	stage.yaw=-stage.yaw if absf(stage.yaw)>.02 else -.65
	stage.aim()

func toggle_clay():
	stage.set_materials(not stage.material_view)
	P.tint(clay,"base" if stage.material_view else "active")

func neutral(down:bool):
	held_neutral=down
	update_stage()

func total_dose():
	var s=0.
	for v in values.values():s+=v
	return s

func capture():
	return {"values":values.duplicate(),"name":chosen_pose,"mixed":mixed_pose,"studio":studio_values.duplicate(),"original":studio_original.duplicate()}

func remember():
	if history.size()==0 or history[-1].values!=values or history[-1].studio!=studio_values or history[-1].mixed!=mixed_pose:
		history.push_back(capture())
		if history.size()>120:history.pop_front()
	future.clear()

func speech_editing():
	return loaded and inspector.tab=="Speech" and inspector.speech.editing

func speech_state():
	if not loaded:return
	var active=speech_editing()
	undo_button.disabled=inspector.speech.undo_stack.is_empty() if active else history.is_empty()
	redo_button.disabled=inspector.speech.redo_stack.is_empty() if active else future.is_empty()
	undo_button.tooltip_text="Undo a speech edit" if active else "Undo a pose change"
	redo_button.tooltip_text="Redo a speech edit" if active else "Redo a pose change"
	save_button.text="Save take *" if inspector.speech.is_dirty() else ("Save session *" if dirty else "Save session")

func undo():
	if speech_editing():inspector.speech.undo();return
	if not history:return
	future.push_back(capture())
	restore(history.pop_back())

func redo():
	if speech_editing():inspector.speech.redo();return
	if not future:return
	history.push_back(capture())
	restore(future.pop_back())

func restore(s:Dictionary):
	values=s.values.duplicate()
	studio_values=s.studio.duplicate()
	studio_original=s.original.duplicate()
	mixed_pose=s.mixed
	chosen_pose=s.name
	end_playback()
	update_edit()

func preset(key:String):
	if not project.presets.has(key):return
	remember()
	chosen_pose=key
	studio_values={}
	mixed_pose=false
	var targets=project.presets[key]
	for name in values:values[name]=targets.get(name,0.)
	end_playback()
	update_edit()

func change_channel(key:String,amount:float,mirror:bool):
	if key in studio_values:
		if clip_preview:end_playback()
		studio_values[key]=amount
		if mirror and key in ["BlinkL","BlinkR","BrowUpL","BrowUpR"]:
			studio_values[key.left(-1)+("R" if key.ends_with("L") else "L")]=amount
		values=Mix.expand(studio_values,project.studio,project.controls)
		mixed_pose=true
		chosen_pose="Studio pose"
		update_edit()
		update_stage()
		return
	if key not in values:return
	studio_values={}
	if clip_preview:end_playback()
	chosen_pose=""
	mixed_pose=false
	values[key]=amount
	if mirror:
		var pair=key.replace("Right","Left") if key.ends_with("Right") else key.replace("Left","Right")
		if values.has(pair):values[pair]=amount
	update_edit()
	update_stage()

func switch_controls(studio:bool):
	if studio==(not studio_values.is_empty()) or not project.get("studio",{}):return
	remember()
	if studio:
		for name in project.studio.controls:studio_values[name]=0.
		values=Mix.expand(studio_values,project.studio,project.controls)
		chosen_pose="Studio pose"
	else:
		studio_values={}
		chosen_pose=""
		note("Detailed controls mapped from Studio. Check inherited shapes before saving.")
	mixed_pose=true
	end_playback()
	update_edit()

func update_edit():
	undo_button.disabled=history.is_empty()
	redo_button.disabled=future.is_empty()
	dirty=values!=stored_values or mixed_pose!=saved_mixed or studio_values!=saved_studio
	save_button.text="Save session *" if dirty else "Save session"
	inspector.update_values()
	speech_state()
	view_changed()

func update_stage():
	if not loaded:return
	var v=Mix.sample(keys,playhead) if clip_preview else (values if mixed_pose else Mix.mix(values))
	var motion=project.get("motions",{}).get(take,{}) if clip_preview else {}
	if clip_preview and inspector.speech.active():motion=inspector.speech.selected_motion()
	stage.motion(motion,playhead)
	if studio_values and not clip_preview and not held_neutral:stage.perform({},Mix.compact(studio_values))
	else:stage.perform({} if held_neutral else v)
	inspector.show_title()
	view_changed()

func save_session():
	if loaded and inspector.speech.is_dirty():
		inspector.show_tab("Speech")
		inspector.speech.switch_mode(true)
		inspector.speech.submit()
		return
	if loaded:begin([{"mode":"save","project":project_path,"values":values,"composed":mixed_pose,"studio_values":studio_values}])

func export_pose():
	if not loaded:return
	if clip_preview:
		var dialog_body=popup("Choose the pose")
		P.paragraph(dialog_body,"You are previewing a clip. Use the current frame or export your editable pose.")
		P.button(dialog_body,"Use playback frame",func():dismiss();exporting_frame=true;begin([{"mode":"pose","project":project_path,"values":Mix.sample(keys,playhead),"composed":true}]),"go")
		P.button(dialog_body,"Export editable pose",func():dismiss();end_playback();export_pose(),"base")
		pause()
		return
	begin([{"mode":"pose","project":project_path,"values":values,"composed":mixed_pose,"studio_values":studio_values}])

func speech(options:Dictionary):
	options["mode"]="speech"
	options["project"]=project_path
	options["editable_values"]=values.duplicate()
	options["editable_mixed"]=mixed_pose
	options["studio_values"]=studio_values.duplicate()
	begin([options])

func refit():
	if guide.has_fit:
		var features=guide.features.duplicate(true)
		guard(apply_fit.bind(features))

func apply_fit(features:Dictionary):
	begin([{"mode":"refit","project":project_path,"features":features}])

func select_clip(index:int):
	if index<0 or index>=labels.size():return
	pause()
	take=labels[index]
	keys=project.sequences[take]
	var active=timing.get("clip","")==take
	if active and inspector.speech.draft:keys=inspector.speech.draft
	track.load_clip(keys,inspector.speech.revised if active else [],waveform if active else PackedFloat32Array())
	inspector.speech.set_editable()
	playhead=0.
	clip_preview=false
	update_playback()
	update_stage()
	inspector.update_values()

func timed_audio()->bool:
	return audio!=null and timing.get("clip","")==take

func toggle_loop():
	looping=not looping
	P.tint(loop_button,"active" if looping else "base")

func toggle_play():
	if not keys or worker.busy():return
	if guide.visible:inspector.show_tab("Pose")
	if playing:pause();return
	if playhead>=track.duration-.0001:playhead=0.
	clip_preview=true
	playing=true
	if timed_audio():narrator.play(playhead)
	update_playback()

func play_part(a:float,b:float,index:int):
	pause()
	part_end=b
	part_index=index
	playhead=a
	clip_preview=true
	playing=true
	if timed_audio():narrator.play(playhead)
	update_playback()
	update_stage()

func pause():
	part_end=-1.
	part_index=-1
	if narrator.playing:narrator.stop()
	playing=false
	if is_instance_valid(play_button):play_button.text="▶   Play"

func step(delta:int):
	var hz=float(inspector.speech.selected_direction().fps) if inspector.speech.active() else 30.
	seek(clampf(round(playhead*hz+delta)/hz,0.,track.duration))

func seek(t:float):
	pause()
	clip_preview=true
	playhead=clampf(t,0.,track.duration)
	update_playback()
	update_stage()

func scrub(t:float):
	scrubbing=true
	seek(t)

func end_playback():
	pause()
	clip_preview=false
	playhead=0.
	update_playback()
	update_stage()

func clock_text(t:float):
	var hundredths=roundi(t*100.)
	return "%02d:%02d.%02d"%[hundredths/6000,(hundredths/100)%60,hundredths%100]

func update_playback():
	play_button.text="Ⅱ   Pause" if playing else "▶   Play"
	reset_button.disabled=not clip_preview
	track.move(playhead,playing)
	clock_label.text=clock_text(playhead)+"  /  "+clock_text(track.duration)
	cue_label.text=""
	if track.current_cue>=0:
		var cue=track.cues[track.current_cue]
		cue_label.text=cue.viseme if cue.viseme!="Neutral" else "Rest"
	inspector.speech.playhead_moved()

func _process(dt):
	if loaded and link_folder:
		last_studio_poll-=dt
		if last_studio_poll<=0.:
			last_studio_poll=1.
			check_studio()
	if not playing:return
	if timed_audio() and narrator.playing:
		var t=narrator.get_playback_position()+AudioServer.get_time_since_last_mix()-AudioServer.get_output_latency()
		playhead=clampf(maxf(playhead,t),0.,track.duration)
	else:playhead+=dt
	if part_end>0. and playhead>=part_end:
		var selected=part_index
		pause()
		inspector.speech.goto_cue(selected)
		return
	if playhead>=track.duration:
		if looping:
			playhead=fmod(playhead,track.duration)
			if timed_audio():narrator.play(playhead)
		else:
			playhead=track.duration
			pause()
	update_playback()
	update_stage()


func verify_build():begin([{"mode":"verify"}])

func help_dialog():
	var body=popup("Quick guide",596)
	P.paragraph(body,"Drop a character in its rest pose. A new folder contains Face.glb, its editable project and a fit report. Open the project to resume later.")
	P.paragraph(body,"Drop a recording and its English transcript with the character or into Speech. You can also choose an installed voice for typed text, use timed cues, or reuse a saved dialogue on a different rig.")
	P.rule(body)
	for line in [["Space  /  Esc","Play, pause or return to the pose"],["←  /  →","Step at the selected frame rate"],["N","Hold to compare with neutral"],["F   E   M   B","Front, eyes, mouth or full body"],["Ctrl+Z  /  Ctrl+Y","Undo or redo pose and speech edits"],["Ctrl+O  /  Ctrl+S","Open a character or save a session"]]:
		var row=P.row(body)
		P.label(row,line[0],14,P.MINT,true,false,true).custom_minimum_size.x=183
		P.label(row,line[1],15,P.DIM)
	P.rule(body)
	P.paragraph(body,"Drag the view to turn. Right drag to pan. Scroll over the view or timeline to zoom. The Fit tab shows the assumptions worth checking for this mesh.",14)
	P.button(body,"Done",dismiss,"go").size_flags_horizontal=Control.SIZE_SHRINK_END

func _input(e):
	if worker.mode=="movie" and e is InputEventKey and e.pressed and e.keycode==KEY_ESCAPE:
		review.stop()
		get_viewport().set_input_as_handled()
		return
	if not e is InputEventKey or worker.busy() or dialog:return
	if not e.pressed and e.keycode==KEY_N and held_neutral:neutral(false);return
	if not e.pressed or e.echo and e.keycode not in [KEY_LEFT,KEY_RIGHT]:return
	if modal:
		if e.keycode==KEY_ESCAPE:dismiss();get_viewport().set_input_as_handled()
		return
	var focus=get_viewport().gui_get_focus_owner()
	if focus is TextEdit or focus is LineEdit:
		if e.keycode==KEY_ESCAPE:focus.release_focus();get_viewport().set_input_as_handled()
		return
	if e.ctrl_pressed and e.keycode==KEY_O:choose("all")
	elif e.keycode==KEY_F1:help_dialog()
	elif not loaded:return
	elif e.ctrl_pressed:
		match e.keycode:
			KEY_Z:
				if e.shift_pressed:redo()
				else:undo()
			KEY_Y:redo()
			KEY_S:save_session()
			_:return
	else:
		match e.keycode:
			KEY_F:stage.home(0.)
			KEY_E:stage.gaze()
			KEY_B:stage.whole()
			KEY_M:stage.closeup()
			KEY_HOME:stage.home()
			KEY_N:neutral(true)
			KEY_SPACE:toggle_play()
			KEY_ESCAPE:end_playback()
			KEY_LEFT:step(-1)
			KEY_RIGHT:step(1)
			_:return
	get_viewport().set_input_as_handled()
