extends VBoxContainer
## Recording import, non-destructive sound editing and take direction.
const P=preload("res://paint.gd")
const Mix=preload("res://mix.gd")
const STYLES=["natural","mouth","warm","intent","pose","dramatic"]
const RATES=[24,25,30,48,50,60]
const AUDIO=["wav","mp3","flac","m4a","aac","ogg","opus","aiff","aif"]
const SHEETS=["json","csv","tsv","textgrid","srt","vtt"]
const SOUNDS=["Neutral"]+Mix.SPEECH
const LIMIT=64
var desk
var inspector
var edit_box:VBoxContainer
var input_box:VBoxContainer
var selector:HBoxContainer
var edit_button:Button
var new_button:Button
var current_label:Label
var voice_label:Label
var cue_label:Label
var remove_voice:Button
var remove_sheet:Button
var current_word:Label
var transcript:TextEdit
var speech_mode:Label
var generate:Button
var sample:Button
var reuse:Button
var nav:Label
var cue_options:OptionButton
var left:SpinBox
var right:SpinBox
var split:Button
var join:Button
var back:Button
var forward:Button
var audition:Button
var status:Label
var delivery:OptionButton
var fps:OptionButton
var motion:OptionButton
var manner:OptionButton
var action_label:Label
var rate:HSlider
var readers:OptionButton
var read_rate:HSlider
var intensity:HSlider
var smoothing:HSlider
var pose_button:Button
var wav=""
var cue_path=""
var editing=false
var refreshing=false
var chosen=-1
var viewing=-1
var revised=[]
var rates=[]
var actions=[]
var settings={}
var edit_settings={}
var new_settings={}
var initial={}
var undo_stack=[]
var redo_stack=[]
var changing=false
var origin={}
var draft=[]
var gesture_draft={}
var timer=Timer.new()
var revision=0
var working=0
var pending=false
var queued_audition=false
var preview_error=false
var unsaved=false

func setup(host):
	inspector=host
	desk=host.desk
	add_theme_constant_override("separation",10)
	timer.one_shot=true
	timer.wait_time=.15
	add_child(timer)
	timer.timeout.connect(dispatch)
	refreshing=true
	var current=desk.timing
	revised=current.get("visemes",[]).duplicate(true)
	editing=not revised.is_empty()
	rates=RATES.duplicate()
	var freq=int(current.get("fps",30))
	if freq not in rates:rates.append(freq);rates.sort()
	actions=desk.project.get("actions",[]).duplicate(true)
	if desk.project.get("gesture",{}):
		actions.append({"name":"@speech","duration":1.,"tracks":1,"loop":false,"automatic":true})
	var prior=current.get("motion",{})
	settings={"style":current.get("style","natural"),"fps":freq,"strength":float(current.get("strength",1.)),
		"flow":float(current.get("flow",1.)),"motion":prior.get("action",""),"motion_mode":prior.get("mode","fit")}
	if prior.get("mode")=="gesture":
		settings.motion="@speech"
		settings.motion_mode="fit"
	if settings.style=="pose":settings.base=current.get("base",{}).duplicate()
	selector=P.row(self,6)
	edit_button=P.button(selector,"Edit take",switch_mode.bind(true),"tab","Correct timing and sounds",true)
	new_button=P.button(selector,"New dialogue",switch_mode.bind(false),"tab","Record another performance",true)
	selector.visible=editing
	edit_box=P.col(self,9)
	input_box=P.col(self,9)
	if editing:build_edit()
	build_input()
	P.rule(self)
	build_direction()
	status=P.label(inspector.dock,"",13,P.MINT,false,true)
	status.visible=false
	generate=P.button(inspector.dock,"Create dialogue take",submit,"go","Save a separate animated GLB with a recording and timing file beside it")
	generate.custom_minimum_size.y=40
	refreshing=false
	if editing:initial=capture()
	switch_mode(editing)
	if editing:update_cue(0)

func build_input():
	var bar=P.row(input_box,5)
	P.button(bar,"+ Audio",desk.choose.bind("wav"),"base","WAV or a recording decoded by local FFmpeg",true)
	P.button(bar,"+ Text",desk.choose.bind("text"),"base","Read a UTF-8 transcript",true)
	P.button(bar,"+ Cues",desk.choose.bind("cues"),"base","Timed sounds, phonemes, a TextGrid or subtitles",true)
	P.button(bar,"Clear",clear_input,"quiet")
	var line=P.row(input_box,4)
	voice_label=P.label(line,"",14,P.MUTED,false,true)
	remove_voice=P.button(line,"×",detach.bind("audio"),"quiet","Remove the recording")
	line=P.row(input_box,4)
	cue_label=P.label(line,"",14,P.MINT,false,true)
	remove_sheet=P.button(line,"×",detach.bind("sheet"),"quiet","Remove the timing file")
	transcript=TextEdit.new()
	transcript.placeholder_text="Paste the English transcript or type a line for a local voice…"
	transcript.wrap_mode=TextEdit.LINE_WRAPPING_BOUNDARY
	transcript.custom_minimum_size=Vector2(0,89)
	input_box.add_child(transcript)
	transcript.text_changed.connect(update_input)
	var voices=P.row(input_box,8)
	P.tag(voices,"Text voice")
	readers=P.options(voices,["Silent timing"],reader_selected)
	readers.tooltip_text="Use an installed English Windows voice to generate speech on this computer."
	var examples=P.row(input_box,6)
	sample=P.button(examples,"▶   Play a test line",sample_line,"base","Save and play an example using the selected or default Windows voice",true)
	reuse=P.button(examples,"Reuse take",desk.choose.bind("take"),"base","Use another saved dialogue project’s sound and timing on this character",true)
	var pace=P.row(input_box,8)
	P.label(pace,"Voice speed",14,P.DIM).custom_minimum_size.x=95
	read_rate=HSlider.new()
	read_rate.min_value=-10
	read_rate.max_value=10
	read_rate.step=1
	read_rate.value=desk.preferred_rate
	P.add(pace,read_rate,true)
	var number=P.label(pace,"%+d"%desk.preferred_rate,14,P.MINT,false,false,true)
	number.custom_minimum_size.x=47
	read_rate.value_changed.connect(func(n):number.text="%+d"%int(n);desk.preferred_rate=int(n))
	read_rate.tooltip_text="Use 0 for the normal rate of this voice"
	rate=inspector.knob(input_box,"Text rate",.4,2.5,1.)
	speech_mode=P.paragraph(input_box,"",14,P.DIM)
	show_voices()

func show_voices():
	readers.clear()
	readers.add_item("Silent timing" if desk.voices_ready else "Finding voices…")
	var pick=0
	for item in desk.voice_list:
		readers.add_item(item.name.trim_prefix("Microsoft ").trim_suffix(" Desktop")+"   ·   "+item.culture)
		if item.name==desk.preferred_voice:pick=readers.item_count-1
	readers.select(pick)
	readers.disabled=desk.voice_list.is_empty()
	if not refreshing:update_input()

func reader_selected(idx):
	desk.preferred_voice="" if idx<=0 else desk.voice_list[idx-1].name
	update_input()

func has_reader():
	return wav.is_empty() and cue_path.is_empty() and readers.selected>0

func build_edit():
	var line=P.row(edit_box,4)
	current_word=P.label(line,"",17,P.INK,true,true)
	current_label=P.label(line,"",13,P.GOLD,false,false,true)
	var tools=P.row(edit_box,5)
	P.button(tools,"‹",next_cue.bind(-1),"base","Previous sound")
	nav=P.label(tools,"",13,P.DIM,false,false,true)
	nav.custom_minimum_size.x=67
	nav.horizontal_alignment=HORIZONTAL_ALIGNMENT_CENTER
	P.button(tools,"›",next_cue.bind(1),"base","Next sound")
	cue_options=P.options(tools,SOUNDS,replace_cue)
	cue_options.custom_minimum_size.x=118
	for i in Mix.SPEECH.size():cue_options.get_popup().set_item_tooltip(i+1,Mix.EXAMPLES[i])
	var bounds=P.row(edit_box,7)
	P.label(bounds,"In",13,P.DIM)
	left=make_time(bounds,false)
	P.label(bounds,"Out",13,P.DIM)
	right=make_time(bounds,true)
	P.label(bounds,"ms",13,P.MUTED)
	var cut=P.row(edit_box,6)
	audition=P.button(cut,"▶  Hear",hear,"base","Play this sound and its neighbors",true)
	split=P.button(cut,"Split",split_cue,"base","Split at the playhead or midpoint",true)
	join=P.button(cut,"Merge",merge_cue,"base","Extend this shape through the following sound",true)
	var edits=P.row(edit_box,4)
	P.label(edits,"Drag sound edges to retime",13,P.MUTED,false,true)
	P.button(edits,"Revert take",revert,"quiet","Return to the saved sounds and direction")
	var current=desk.timing
	if current.get("guesses",[]):
		P.paragraph(edit_box,"Check pronunciation    •    "+", ".join(current.guesses.slice(0,10)),13,P.GOLD)
	if current.get("estimated_lines",[]) or current.get("estimated_words",[]):
		P.paragraph(edit_box,"Some word times were estimated. Check them against the recording.",13,P.GOLD)

func make_time(line,finish:bool):
	var n=SpinBox.new()
	n.step=1
	n.min_value=0
	n.max_value=ceil(desk.timing.duration*1000.)
	n.alignment=HORIZONTAL_ALIGNMENT_RIGHT
	n.select_all_on_focus=true
	n.update_on_text_changed=false
	n.value_changed.connect(adjust_time.bind(finish))
	P.add(line,n,true)
	return n

func build_direction():
	var row=P.row(self,8)
	P.tag(row,"Delivery")
	delivery=P.options(row,["Natural","Mouth only","Warm","Focused","Use pose","Dramatic"],direct.bind("style"))
	delivery.tooltip_text="Add gaze, brows and blinks or use the current pose"
	var labels=[]
	for n in rates:labels.append(str(n)+" fps")
	fps=P.options(row,labels,direct.bind("fps"),false)
	fps.custom_minimum_size.x=100
	pose_button=P.button(self,"Capture current expression",capture_pose,"base","Use the current gaze, brows, cheeks and expression during speech")
	intensity=inspector.knob(self,"Articulation",.1,1.25,1.)
	smoothing=inspector.knob(self,"Smoothing",0.,2.,1.)
	smoothing.tooltip_text="Blend adjacent sounds while keeping lip closures"
	for pair in [[intensity,"strength"],[smoothing,"flow"]]:
		pair[0].drag_started.connect(begin_adjustment)
		pair[0].value_changed.connect(direct.bind(pair[1]))
		pair[0].drag_ended.connect(finish_adjustment)
	if actions.size():
		var body=P.row(self,6)
		P.tag(body,"Body")
		var names=["Face only"]
		for item in actions:names.append("Follow speech" if item.get("automatic",false) else item.name)
		motion=P.options(body,names,direct.bind("motion"))
		motion.tooltip_text="Follow speech adds small nods and turns. Choose a body action for a specific performance."
		manner=P.options(body,["Fit once","Cycle"],direct.bind("motion_mode"),false)
		manner.custom_minimum_size.x=106
		manner.tooltip_text="Fit the entire action once or repeat complete loops"
		action_label=P.label(self,"",13,P.MUTED,false,true)
	update_direction()

func switch_mode(edit:bool):
	if edit and not revised:return
	if edit!=editing and revised:
		if edit:
			new_settings=settings
			settings=edit_settings
		else:
			edit_settings=settings
			settings=new_settings if new_settings else settings.duplicate(true)
		update_direction()
	editing=edit
	edit_box.visible=edit
	input_box.visible=not edit
	P.tint(edit_button,"active" if edit else "tab")
	P.tint(new_button,"tab" if edit else "active")
	generate.text="Export edited take" if edit else "Create dialogue take"
	if edit and desk.take!=desk.timing.clip and desk.labels.has(desk.timing.clip) and desk.loaded and inspector.tab!="":
		activate()
	inspector.scroll.scroll_vertical=0
	set_editable()
	update_input()
	update_controls()

func set_editable():
	desk.track.editable=editing and inspector.tab=="Speech" and desk.take==desk.timing.get("clip","")
	if not desk.track.editable:
		desk.track.cut=-1
		desk.track.hover=-1
		desk.track.mouse_default_cursor_shape=Control.CURSOR_POINTING_HAND
		desk.track.queue_redraw()

func accept_files(files):
	var voice=""
	var sheet=""
	var text_path=""
	for path in files:
		var ext=path.get_extension().to_lower()
		if ext in AUDIO and not voice:voice=path
		elif ext in SHEETS and not sheet:sheet=path
		elif ext=="txt" and not text_path:text_path=path
		else:
			desk.message("Check the dialogue files","Use one recording, one transcript and one timing file per take.")
			return
	var words=""
	if text_path:
		var file=FileAccess.open(text_path,FileAccess.READ)
		if not file or file.get_length()>65536:
			desk.message("Transcript","Choose a plain UTF-8 text file up to 64 KB.")
			return
		words=file.get_as_text().trim_prefix("\ufeff").strip_edges()
		file.close()
	inspector.show_tab("Speech")
	switch_mode(false)
	if voice:wav=voice
	if sheet:cue_path=sheet
	if text_path:
		transcript.text=words
		if not sheet:cue_path=""
	update_input()

func clear_input():
	wav=""
	cue_path=""
	transcript.text=""
	update_input()

func detach(kind):
	if kind=="audio":wav=""
	else:cue_path=""
	update_input()

func update_input():
	var content=transcript.text.strip_edges()
	sample.visible=not wav and not cue_path and not content
	sample.text="▶   Play a test line" if not desk.voices_ready or desk.voice_list else "▶   Play a silent test"
	reuse.visible=sample.visible
	sample.get_parent().visible=sample.visible
	if cue_path:
		var subtitle=cue_path.get_extension().to_lower() in ["srt","vtt"]
		speech_mode.text=("Time the subtitle lines" if subtitle else "Use the supplied sound timings")+(" with this recording." if wav else " for a silent preview.")
	elif wav and content:
		speech_mode.text="Align the English words to the recording."
	elif wav:
		speech_mode.text="Estimate words offline. Add the matching English transcript for more accurate timing."
	elif has_reader():
		speech_mode.text="Read the line locally and save a WAV with editable speech timing."
	elif content:
		speech_mode.text="Estimate timing without audio." if desk.voice_list.is_empty() else "Select a text voice to hear the line or keep silent timing."
	else:
		speech_mode.text="Drop a recording and transcript together, or bring timed sounds for any language."
	voice_label.text=wav.get_file() if wav else "No recording attached"
	voice_label.tooltip_text=wav
	voice_label.add_theme_color_override("font_color",P.MINT if wav else P.MUTED)
	remove_voice.visible=not wav.is_empty()
	cue_label.get_parent().visible=not cue_path.is_empty()
	cue_label.text=cue_path.get_file()
	cue_label.tooltip_text=cue_path
	readers.get_parent().visible=not wav and not cue_path and (not desk.voices_ready or not desk.voice_list.is_empty())
	rate.get_parent().visible=not wav and not cue_path and not has_reader()
	read_rate.get_parent().visible=has_reader()
	transcript.visible=not cue_path
	transcript.editable=not cue_path
	if not editing:generate.disabled=not content and not wav and not cue_path


func update_direction():
	refreshing=true
	delivery.select(maxi(0,STYLES.find(settings.style)))
	fps.select(rates.find(settings.fps))
	intensity.value=settings.strength
	smoothing.value=settings.flow
	pose_button.visible=settings.style=="pose"
	if actions.size():
		var index=0
		for i in actions.size():
			if actions[i].name==settings.motion:index=i+1
		motion.select(index)
		var loop=index>0 and actions[index-1].loop
		manner.disabled=not loop
		manner.visible=settings.motion!="@speech"
		if not loop:settings.motion_mode="fit"
		manner.select(1 if settings.motion_mode=="cycle" else 0)
		action_label.visible=index>0
		if index>0:
			var item=actions[index-1]
			action_label.text=("%.2f s    ·    %d tracks    ·    "%[item.duration,item.tracks])+("Loop available" if loop else "Single pass")
			if settings.motion=="@speech":
				action_label.text="Nods and turns follow the rhythm of the line."
			if loop and editing and settings.motion_mode=="cycle":
				action_label.text="%.2f s    ·    %d cycles over the recording"%[item.duration,maxi(1,roundi(desk.timing.duration/item.duration))]
	refreshing=false

func direct(value,key:String):
	if refreshing:return
	var before=capture() if editing and not changing else {}
	match key:
		"style":
			settings.style=STYLES[value]
			if settings.style=="pose":settings.base=desk.values.duplicate()
			else:settings.erase("base")
		"fps":settings.fps=rates[value]
		"motion":
			settings.motion=actions[value-1].name if value else ""
			settings.motion_mode="fit"
		"motion_mode":settings.motion_mode="cycle" if value else "fit"
		_:settings[key]=float(value)
	update_direction()
	if not editing:return
	if not changing:record(before)
	else:refresh_draft()

func capture_pose():
	var before=capture()
	settings.base=desk.values.duplicate()
	if editing:record(before)
	desk.note("Expression captured. The lips will still form each sound.")

func capture():
	return {"settings":settings.duplicate(true),"cues":revised.duplicate(true),"index":chosen}

func begin_adjustment():
	if not editing or changing:return
	origin=capture()
	changing=true

func finish_adjustment(_moved=true):
	if not changing:return
	changing=false
	record(origin)
	origin={}

func record(before):
	if not editing or not before:return
	if before.settings==settings and before.cues==revised:
		update_controls()
		return
	undo_stack.append(before)
	if undo_stack.size()>LIMIT:undo_stack.pop_front()
	redo_stack.clear()
	refresh_draft()

func is_dirty():
	return unsaved

func update_controls():
	if not revised.size():return
	unsaved=selected_direction()!=initial.settings or revised!=initial.cues
	if editing:
		generate.disabled=not unsaved or preview_error
		generate.text="Export edited take" if not unsaved else "Export edited take  *"
		status.visible=pending or unsaved or preview_error
		if not preview_error:
			status.add_theme_color_override("font_color",P.GOLD if pending else P.MINT)
			status.text="Updating the preview…" if pending else "Draft preview    ·    Original take unchanged"
	else:status.visible=false
	desk.speech_state()

func restore(state):
	settings=state.settings.duplicate(true)
	revised=state.cues.duplicate(true)
	update_direction()
	update_cue(clampi(state.index,0,revised.size()-1))
	refresh_draft()
	goto_cue(chosen)

func undo():
	if not editing or not undo_stack.size():return
	redo_stack.append(capture())
	restore(undo_stack.pop_back())

func redo():
	if not editing or not redo_stack.size():return
	undo_stack.append(capture())
	restore(redo_stack.pop_back())

func revert():
	if not edited():return
	undo_stack.append(capture())
	redo_stack.clear()
	restore(initial)

func edited():
	return editing and unsaved

func active():
	return revised.size()>0 and desk.timing.get("clip","")==desk.take

func activate():
	if not active():
		var idx=desk.labels.find(desk.timing.get("clip",""))
		if idx<0:return false
		desk.clip_list.select(idx)
		desk.select_clip(idx)
	return true

func update_cue(i:int):
	if i<0 or i>=revised.size():return
	chosen=i
	var cue=revised[i]
	nav.text="%d/%d"%[i+1,revised.size()]
	current_word.text=cue.get("word","")
	var selected=SOUNDS.find(cue.viseme)
	if not current_word.text:current_word.text=Mix.EXAMPLES[selected-1] if selected>0 else "Rest"
	current_word.tooltip_text=Mix.EXAMPLES[selected-1] if selected>0 else "Rest"
	var phone=cue.get("ipa",cue.get("phone",""))
	current_label.text=(phone+"   " if phone else "")+str(roundi((cue.end-cue.start)*1000.))+" ms"
	cue_options.select(maxi(0,selected))
	left.set_value_no_signal(roundi(cue.start*1000.))
	right.set_value_no_signal(roundi(cue.end*1000.))
	split.disabled=cue.end-cue.start<.024
	join.disabled=i+1>=revised.size()
	audition.text="▶  Hear" if desk.audio else "▶  Play"

func playhead_moved():
	if not active() or changing or desk.part_end>0.:return
	var idx=desk.track.current_cue
	if idx>=0 and idx!=chosen:update_cue(idx)

func next_cue(step:int):
	goto_cue(clampi(chosen+step,0,revised.size()-1))

func goto_cue(i:int):
	if i<0 or i>=revised.size() or not activate():return
	update_cue(i)
	var cue=revised[i]
	desk.seek((cue.start+cue.end)*.5)
	desk.track.move(desk.playhead,true)

func edit_cue(i:int):
	if not active():return
	inspector.show_tab("Speech")
	switch_mode(true)
	goto_cue(i)

func replace_cue(idx:int):
	if chosen<0 or chosen>=revised.size() or not editing:return
	if revised[chosen].viseme==SOUNDS[idx]:return
	var before=capture()
	revised[chosen].viseme=SOUNDS[idx]
	revised[chosen].erase("ipa")
	revised[chosen].erase("phone")
	record(before)
	goto_cue(chosen)

func adjust_time(ms:float,finish:bool):
	if not editing or refreshing or chosen<0:return
	var i=chosen
	var before=capture()
	var cue=revised[i]
	var duration=desk.timing.duration
	var t=ms*.001
	if finish:
		var limit=duration
		if i+1<revised.size():
			var following=revised[i+1]
			if absf(cue.end-following.start)<.0008:
				limit=following.end-.006
				following.start=clampf(t,cue.start+.006,limit)
			else:limit=following.start
		cue.end=clampf(t,cue.start+.006,limit)
	else:
		var limit=0.
		if i>0:
			var previous=revised[i-1]
			if absf(cue.start-previous.end)<.0008:
				limit=previous.start+.006
				previous.end=clampf(t,limit,cue.end-.006)
			else:limit=previous.end
		cue.start=clampf(t,limit,cue.end-.006)
	record(before)
	goto_cue(i)

func change_cut(i:int,t:float,final:bool):
	if not editing or not active() or i<0 or i+1>=revised.size():return
	if not changing:
		desk.pause()
		begin_adjustment()
	var a=revised[i]
	var b=revised[i+1]
	if b.end-a.start>=.012:
		var edge=clampf(snappedf(t,.001),a.start+.006,b.end-.006)
		a.end=edge
		b.start=edge
	desk.track.cues=revised
	desk.track.queue_redraw()
	update_cue(i)
	if final:
		finish_adjustment()
		goto_cue(i)

func split_cue():
	if not editing or chosen<0 or split.disabled:return
	var i=chosen
	var before=capture()
	var cue=revised[i]
	var t=desk.playhead if active() else 0.
	if t<cue.start+.01 or t>cue.end-.01:t=.5*(cue.start+cue.end)
	var other=cue.duplicate(true)
	other.start=snappedf(t,.001)
	cue.end=other.start
	revised.insert(i+1,other)
	record(before)
	goto_cue(i+1)

func merge_cue():
	if not editing or chosen<0 or join.disabled:return
	var i=chosen
	var before=capture()
	revised[i].end=revised[i+1].end
	revised.remove_at(i+1)
	record(before)
	goto_cue(i)

func hear():
	if not activate() or chosen<0:return
	if pending:
		queued_audition=true
		return
	if preview_error:return
	var cue=revised[chosen]
	desk.play_part(maxf(0.,cue.start-.19),minf(desk.track.duration,cue.end+.21),chosen)


func selected_direction():
	if not editing and edit_settings:return edit_settings
	return settings

func selected_motion():
	var current=selected_direction()
	if not active() or not current.motion:return {}
	if current.motion=="@speech":
		if draft and gesture_draft:return gesture_draft
		var previous=desk.timing.get("motion",{})
		return previous if previous.get("mode","")=="gesture" else {}
	var index=0
	while index<actions.size() and actions[index].name!=current.motion:index+=1
	if index>=actions.size():return desk.timing.get("motion",{})
	var n=maxi(1,roundi(desk.timing.duration/actions[index].duration)) if current.motion_mode=="cycle" else 1
	return {"action":current.motion,"mode":current.motion_mode,"cycles":n,"duration":desk.timing.duration,"source_duration":actions[index].duration}

func refresh_draft():
	revision=Time.get_ticks_usec()
	preview_error=false
	update_controls()
	if not unsaved:
		timer.stop()
		pending=false
		draft=[]
		gesture_draft={}
		apply_frames()
	else:
		pending=true
		timer.start()
		if active():
			desk.track.cues=revised
			desk.track.queue_redraw()
	update_controls()

func dispatch():
	if not desk.loaded or not is_inside_tree() or not pending:return
	if desk.rehearsal.busy():
		timer.start()
		return
	working=revision
	var data=selected_direction().duplicate(true)
	data.merge({"mode":"draft","serial":working,"timing":desk.timing,"controls":desk.project.controls,"replacement":revised})
	if data.get("motion")=="@speech":
		data.gesture=desk.project.get("gesture",{})
		data.profile=desk.project.profile
	desk.rehearsal.start(data)

func success(result):
	if result.serial!=revision or not pending:return
	pending=false
	draft=result.frames
	gesture_draft=result.get("gesture",{})
	apply_frames()
	update_controls()
	if queued_audition:
		queued_audition=false
		hear()

func failed(msg):
	if working!=revision or not pending:return
	preview_error=true
	pending=false
	queued_audition=false
	status.text=msg
	status.tooltip_text=msg
	status.add_theme_color_override("font_color",P.RED)
	update_controls()

func apply_frames():
	if not active():return
	desk.keys=draft if draft else desk.project.sequences[desk.take]
	desk.track.keys=desk.keys
	desk.track.cues=revised
	desk.track.rebuild()
	desk.update_playback()
	desk.update_stage()

func sample_line():
	if editing or not sample.visible:return
	var options=settings.duplicate(true)
	options.test_line=true
	if has_reader():
		options.voice=desk.voice_list[readers.selected-1].name
		options.voice_rate=int(read_rate.value)
	if unsaved:desk.guard(desk.speech.bind(options))
	else:desk.speech(options)

func reuse_line(path):
	var data={"reuse":path}
	if settings.get("motion",""):
		data.motion=settings.motion
		data.motion_mode=settings.motion_mode
	if unsaved:desk.guard(desk.speech.bind(data))
	else:desk.speech(data)

func submit():
	if editing:
		if not unsaved or preview_error:return
		var take=settings.duplicate(true)
		take.replacement=revised.duplicate(true)
		desk.speech(take)
		return
	var data=settings.duplicate(true)
	data.speed=rate.value
	if cue_path:data.cues=cue_path
	else:data.text=transcript.text.strip_edges()
	if wav:data.wav=wav
	if has_reader():
		data.voice=desk.voice_list[readers.selected-1].name
		data.voice_rate=int(read_rate.value)
	if unsaved:
		desk.guard(desk.speech.bind(data))
		return
	desk.speech(data)
