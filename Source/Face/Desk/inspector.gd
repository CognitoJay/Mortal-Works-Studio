extends PanelContainer
const P=preload("res://paint.gd")
const Mix=preload("res://mix.gd")
var desk
var tabs={}
var panels={}
var tab=""
var scroll:ScrollContainer
var main:VBoxContainer
var state_title:Label
var profile:Label
var buttons={}
var channels={}
var search:LineEdit
var group:OptionButton
var mirror:CheckBox
var detailed_button:Button
var compact_button:Button
var studio_hint:Label
var compact_list=[]
var compact_mode=false
var dragging=false
const Dialogue=preload("res://dialogue.gd")
var speech
var dock:VBoxContainer
var shelf:Control
var guide_button:Button
var guide_apply:Button
var guide_reset:Button
var editing=false
var last_rows={}
var sliders={}
var drafts={}
var tab_names=["Pose","Controls","Speech","Fit"]

func _ready():
	var col=P.col(self,0)
	var meta=P.col(P.pad(col,20,14),4)
	var line=P.row(meta)
	profile=P.label(line,"",13,P.MINT,true,true,true)
	P.button(line,"Reset pose",neutral,"quiet","Set the generated controls to neutral")
	state_title=P.label(meta,"Neutral",21,P.INK,true,true)
	var bar=P.row(P.pad(col,13,1),2)
	for label in tab_names:
		tabs[label]=P.button(bar,label,show_tab.bind(label),"tab","",true)
	P.spacer(col,true,9)
	P.rule(col)
	scroll=ScrollContainer.new()
	scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
	scroll.follow_focus=true
	P.add(col,scroll,true,true)
	main=P.col(P.pad(scroll,19,16,true),13,true)
	shelf=P.col(col,0)
	P.rule(shelf)
	dock=P.col(P.pad(shelf,19,11),6)
	shelf.hide()

func start(mode:String):
	P.clear(main)
	P.clear(dock)
	channels.clear()
	panels.clear()
	buttons.clear()
	sliders.clear()
	last_rows.clear()
	dragging=false
	editing=false
	tab=""
	speech=Dialogue.new()
	for name in tab_names:panels[name]=P.col(main,11)
	profile.text=desk.project.profile.to_upper()+"    /    "+str(desk.project.controls.size())+" CONTROLS"
	build_poses(panels.Pose)
	build_controls(panels.Controls)
	panels.Speech.add_child(speech)
	speech.setup(self)
	build_fit(panels.Fit)
	show_tab("Speech" if mode=="speech" or desk.timing else ("Fit" if mode=="refit" else "Pose"))
	update_values()

func neutral():
	if desk.loaded:desk.preset("Neutral")

func show_tab(name:String):
	if not name in panels:return
	if name!="Fit" and desk.guide.visible:toggle_guide()
	tab=name
	for key in tabs:
		P.tint(tabs[key],"active" if key==name else "tab")
		panels[key].visible=key==name
	scroll.scroll_vertical=0
	shelf.visible=name=="Speech"
	profile.get_parent().visible=name!="Speech"
	if name=="Controls":update_values()
	if name=="Speech":desk.find_voices()
	speech.set_editable()
	desk.speech_state()

func header(parent:Control,caption:String,side:=""):
	var line=P.row(parent)
	P.tag(line,caption)
	if side:
		P.spacer(line)
		P.label(line,side,12,P.MUTED,false,false,true)
	return line

func pose_button(parent:Control,key:String,tip:="",compact:=false):
	if not desk.project.presets.has(key):return
	var n=P.button(parent,key,desk.preset.bind(key),"base",tip,true)
	n.custom_minimum_size.y=34 if compact else 39
	if compact:n.add_theme_font_size_override("font_size",13)
	buttons[key]=n

func build_poses(body):
	header(body,"Expression","01")
	var grid=P.grid(body,3,7)
	for key in Mix.ACTING:pose_button(grid,key)
	P.spacer(body,true,2)
	header(body,"Gaze","02")
	var direction=P.grid(body,4,6)
	for key in Mix.GAZE:pose_button(direction,key,"Actor's "+key.to_lower())
	P.spacer(body,true,2)
	var line=header(body,"Speech shapes")
	P.spacer(line)
	P.button(line,"Add dialogue  →",show_tab.bind("Speech"),"quiet","Time shapes to words or audio")
	var sounds=P.grid(body,4,6)
	for i in Mix.SPEECH.size():
		var k=Mix.SPEECH[i]
		pose_button(sounds,k,Mix.EXAMPLES[i],true)
	P.paragraph(body,"Hover over a sound for an example. Adjust any pose in Controls.",13,P.MUTED)

func build_controls(body):
	compact_list=desk.project.get("studio",{}).get("controls",[])
	var modes=P.row(body,5)
	detailed_button=P.button(modes,"Detailed",desk.switch_controls.bind(false),"active","Edit a detailed copy of the current expression",true)
	compact_button=P.button(modes,"Studio",desk.switch_controls.bind(true),"tab","Start a neutral Studio pose. Undo restores the previous expression.",true)
	compact_button.visible=not compact_list.is_empty()
	P.button(modes,"Load pose",desk.choose.bind("pose"),"base","Import a Face or Studio pose JSON for this rig",true)
	studio_hint=P.paragraph(body,"Export pose saves Pose.glb and its matching Studio.json. Pose.json is for the original Face project.",13,P.MUTED)
	var tools=P.row(body)
	group=P.options(tools,Mix.GROUPS,filter_controls)
	mirror=CheckBox.new()
	mirror.text="Link L/R"
	mirror.tooltip_text="Apply slider edits to both sides"
	tools.add_child(mirror)
	search=LineEdit.new()
	search.placeholder_text="Filter channels"
	search.clear_button_enabled=true
	search.text_changed.connect(filter_controls)
	body.add_child(search)
	var list=P.col(body,2)
	for name in desk.project.controls+compact_list:
		var line=P.row(list,8)
		line.custom_minimum_size.y=31
		var title=P.label(line,name if name in compact_list else Mix.human_name(name),14,P.DIM,false,true)
		title.mouse_filter=Control.MOUSE_FILTER_PASS
		title.tooltip_text=name
		var slider=HSlider.new()
		slider.min_value=0.
		slider.max_value=1.
		slider.step=.001
		slider.custom_minimum_size=Vector2(112,26)
		slider.tooltip_text=name+"    •    Double-click to clear"
		slider.drag_started.connect(start_drag)
		slider.drag_ended.connect(end_drag)
		slider.gui_input.connect(slider_input.bind(name))
		slider.value_changed.connect(dose.bind(name))
		line.add_child(slider)
		var value=P.label(line,"0",13,P.MINT,false,false,true)
		value.horizontal_alignment=HORIZONTAL_ALIGNMENT_RIGHT
		value.custom_minimum_size.x=34
		channels[name]=[line,slider,value]
	filter_controls()

func filter_controls(_v=null):
	compact_mode=not desk.studio_values.is_empty()
	group.visible=not compact_mode
	studio_hint.visible=compact_mode
	P.tint(compact_button,"active" if compact_mode else "tab")
	P.tint(detailed_button,"tab" if compact_mode else "active")
	var needle=search.text.to_lower().strip_edges().replace(" ","")
	for name in channels:
		var found=(name in desk.studio_values) if compact_mode else (name not in compact_list and (group.selected==0 or Mix.group(name)==group.selected))
		channels[name][0].visible=found and (needle.is_empty() or name.to_lower().contains(needle))

func start_drag():
	dragging=true
	desk.remember()
func end_drag(_changed):
	dragging=false

func slider_input(e,key):
	if e is InputEventMouseButton and e.double_click and e.pressed:
		desk.remember()
		desk.change_channel(key,0.,mirror.button_pressed)
		channels[key][1].accept_event()

func dose(n:float,key:String):
	if not dragging:desk.remember()
	desk.change_channel(key,n,mirror.button_pressed)

func update_values():
	if not desk.loaded or not channels:return
	if compact_mode!=(not desk.studio_values.is_empty()):
		search.text=""
		filter_controls()
	elif compact_mode:filter_controls()
	show_title()
	for name in buttons:
		P.tint(buttons[name],"active" if desk.chosen_pose==name else "base")
	for name in channels:
		var current=desk.studio_values.get(name,desk.values.get(name,0.))
		if last_rows.has(name) and last_rows[name]==current:continue
		last_rows[name]=current
		channels[name][1].set_value_no_signal(current)
		channels[name][2].text=str(roundi(current*100.))

func show_title():
	if desk.clip_preview and not desk.held_neutral:
		state_title.text=desk.take.trim_prefix("MW • ")+("    /    "+desk.cue_label.text if desk.cue_label.text else "")
	elif desk.held_neutral:state_title.text="Neutral"
	else:
		state_title.text=desk.chosen_pose if desk.chosen_pose else "Custom pose"
		if desk.chosen_pose in Mix.SPEECH:state_title.text+="    /    "+Mix.EXAMPLES[Mix.SPEECH.find(desk.chosen_pose)]

func knob(body,caption,lo,hi,initial):
	var line=P.row(body,8)
	var label=P.label(line,caption,14,P.DIM)
	label.custom_minimum_size.x=95
	var slider=HSlider.new()
	slider.min_value=lo
	slider.max_value=hi
	slider.step=.01
	slider.value=initial
	P.add(line,slider,true)
	var value=P.label(line,"%.2f×"%initial,14,P.MINT,false,false,true)
	value.custom_minimum_size.x=47
	slider.value_changed.connect(func(n):value.text="%.2f×"%n)
	return slider


func inspect_sound(key:String):
	if desk.guide.visible:toggle_guide()
	desk.stage.closeup()
	desk.preset(key)

func build_speech_check(body,report):
	var info=report.get("speech_check",{})
	if not info is Dictionary or not info.has("distinct"):return
	P.rule(body)
	header(body,"Speech check","%d / %d shapes"%[info.distinct,info.expected])
	var notes=PackedStringArray()
	if info.mode=="display" and info.get("separated",false):
		notes.append("%d distinct display patterns"%int(info.patterns))
	if info.get("closed",false) and info.get("opens",false):
		notes.append("Lip seal and opening measured")
	elif info.get("opens",false):notes.append("Jaw opening measured")
	if info.get("tongue_motion",false):notes.append("Tongue responds")
	if notes.size():P.paragraph(body,"   ·   ".join(notes),14,P.MINT)
	var supplied=PackedStringArray()
	for piece in report.get("oral_parts",[]):
		var label={"upper":"upper teeth","lower":"lower teeth","tongue":"tongue","lining":"inner lining"}.get(piece.role,"")
		if label and label not in supplied:supplied.append(label)
	if supplied.size():
		var last=supplied[supplied.size()-1]
		supplied.remove_at(supplied.size()-1)
		var names=(", ".join(supplied)+" and " if supplied.size() else "")+last
		P.paragraph(body,"Kept your original "+names+".",14,P.DIM)
	var review=info.get("review",[])
	if review.size():P.paragraph(body,"Inspect in motion   ·   "+", ".join(review),14,P.GOLD)
	var sounds=P.row(body,6)
	for item in [["MBP","M B P","Seal the lips"],["FV","F V","Roll the lower lip inward"],["TH","TH","Reach between the teeth"],["L","L","Raise the tongue tip"],["AH","AH","Open the jaw"]]:
		var key:String=item[0]
		if not desk.project.presets.has(key):continue
		var tooltip="Show speech signal" if info.mode=="display" else item[2]
		var b=P.button(sounds,item[1],inspect_sound.bind(key),"base",tooltip,true)
		b.add_theme_font_size_override("font_size",13)
	var playback=P.button(body,"▶   Play a test line",func():
		desk.guard(func():
			if desk.guide.visible:toggle_guide()
			desk.speech({"test_line":true,"style":"natural"})),"base","Save a short spoken take with the local voice, or preview silent timing")
	playback.custom_minimum_size.y=36

func build_fit(body):
	var report=desk.report
	header(body,"Fit report")
	P.label(body,report.get("status","Saved fit"),18,P.INK,true)
	P.paragraph(body,report.get("detection","Automatic"),14,P.MINT)
	for pair in [["Mouth",report.get("mouth",{}).get("route","Inspect")],["Left eye",report.get("eyes",{}).get("L",{}).get("mode","Inspect")],["Right eye",report.get("eyes",{}).get("R",{}).get("mode","Inspect")]]:
		var line=P.row(body,8)
		P.label(line,pair[0],14,P.MUTED).custom_minimum_size.x=72
		var msg=P.paragraph(line,pair[1],14,P.INK)
		msg.size_flags_horizontal=P.EXPAND
	if not desk.project.get("detached",false) and not desk.project.get("keep_topology",false):
		for eye in report.get("eyes",{}).values():
			if eye is Dictionary and eye.get("mode","").begins_with("Fitted "):
				P.button(body,"Eye appearance",desk.change_eyes,"base","Fit new irises or keep the original socket")
				break
	build_speech_check(body,report)
	P.rule(body)
	header(body,"Landmarks")
	guide_button=P.button(body,"Review landmarks",toggle_guide,"base","Show measurements on the reference portrait")
	guide_reset=P.button(body,"Restore original guides",desk.guide.reset,"quiet")
	guide_apply=P.button(body,"Refit a new copy",desk.refit,"go")
	guide_apply.hide()
	guide_reset.hide()
	if desk.project.get("detached",false):
		guide_button.hide()
		P.paragraph(body,"Landmark editing requires the original fitting project.",14)
	else:P.paragraph(body,"Drag the eye centers, lip center and chin. The small points set the widths and lid heights. Scroll for a closer view.",14)
	if report.get("notes",[]).size():
		P.rule(body)
		P.tag(body,"Check before handoff",P.GOLD)
		for msg in report.notes:P.paragraph(body,msg,14)
	P.button(body,"Open output folder   ↗",desk.browse,"base")
	P.button(body,"Create Blender scene",func():desk.begin([{"mode":"blend","project":desk.project_path,"values":desk.values,"studio_values":desk.studio_values}]),"base","Build a separate editable .blend scene with speech controls")

func toggle_guide():
	if desk.guide.visible:
		desk.guide.hide()
		guide_button.text="Review landmarks"
		guide_reset.hide()
		guide_apply.hide()
	else:
		desk.pause()
		if not desk.guide.has_fit:desk.guide.set_guide(desk.paths.reference,desk.project.guides.features)
		if not desk.guide.has_fit:
			desk.message("Reference missing","The fit’s Reference.png was moved. Keep it next to the original project.")
			return
		desk.guide.show()
		guide_button.text="Return to the 3D face"
		guide_reset.show()
		guide_apply.show()
		update_guide()

func update_guide():
	guide_apply.disabled=not desk.guide.has_fit or desk.guide.features==desk.guide.original
