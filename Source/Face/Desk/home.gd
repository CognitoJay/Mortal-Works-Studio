extends MarginContainer
const P=preload("res://paint.gd")
const Diagram=preload("res://diagram.gd")
signal choose(mode:String)
signal launch(path:String)
signal browse_folder()
signal example()
var recent:HBoxContainer
var heading:Label
var demo:Button
var character:OptionButton
var voice_check:CheckBox

func _ready():
	add_theme_constant_override("margin_left",66)
	add_theme_constant_override("margin_right",66)
	add_theme_constant_override("margin_top",16)
	add_theme_constant_override("margin_bottom",38)
	var body=P.col(self,22)
	var top=P.row(body,48,true,true)
	var intro=P.col(top,17,true)
	intro.size_flags_vertical=SIZE_SHRINK_CENTER
	intro.size_flags_stretch_ratio=1.16
	var mark=P.row(intro,10)
	var stripe=ColorRect.new()
	stripe.color=P.MINT
	stripe.custom_minimum_size=Vector2(30,2)
	stripe.size_flags_vertical=SIZE_SHRINK_CENTER
	mark.add_child(stripe)
	P.tag(mark,"Facial rigging    /    Speech",P.MINT)
	var title=P.label(intro,"Give a character\na voice.",55,P.INK,true)
	title.add_theme_constant_override("line_spacing",-9)
	P.paragraph(intro,"Drop a 3D character anywhere to fit facial controls. Preview expressions and time the mouth to a recording or a line of dialogue.",19)
	P.spacer(intro,true,3)
	var buttons=P.row(intro,12)
	var action=P.button(buttons,"  Rig a character   ↗  ",func():choose.emit("source"),"go","Choose one or more characters  •  Ctrl+O")
	action.custom_minimum_size=Vector2(202,50)
	action.add_theme_font_size_override("font_size",17)
	P.button(buttons,"Open project",func():choose.emit("project"),"base","Reopen a .mwface session").custom_minimum_size=Vector2(149,50)
	P.button(buttons,"Fit options",func():choose.emit("options"),"quiet","Choose anatomy or correct the orientation")
	voice_check=CheckBox.new()
	voice_check.text="Play a test line after rigging"
	voice_check.tooltip_text="Apply a local voice to your own character. An attached recording or cue sheet takes priority."
	P.add(intro,voice_check)
	voice_check.toggled.connect(func(enabled):
		action.text="  Rig & speak   ↗  " if enabled else "  Rig a character   ↗  ")
	P.label(intro,"GLB   /   VRM   /   glTF   /   FBX   /   BLEND   /   OBJ   /   PLY   /   STL",13,P.MUTED,false,false,true)
	var art=P.col(top,0,true,true)
	P.add(art,Diagram.new(),true,true)
	var cap=P.row(art,10)
	cap.alignment=BoxContainer.ALIGNMENT_CENTER
	P.tag(cap,"Try it",P.GOLD)
	character=P.options(cap,["Moss   ·   Creature","Aster   ·   Robot","Nia   ·   Human"],Callable(),false)
	character.select(2)
	character.custom_minimum_size.x=159
	character.tooltip_text="Choose one of the original example characters"
	demo=P.button(cap,"▶   Rig & speak",func():example.emit(),"base","Fit an example and play a line using a local voice")
	P.rule(body)
	var recent_title=P.row(body,12)
	heading=P.label(recent_title,"Recent projects",19,P.INK,true,true)
	P.button(recent_title,"Open output folder  ↗",func():browse_folder.emit(),"quiet")
	recent=P.row(body,14)
	recent.custom_minimum_size.y=108

func refresh(projects:Array):
	P.clear(recent)
	if not projects.size():
		heading.text="Working locally"
		for line in [["01","Choose the mesh","Use a neutral face, with or without a body rig."],["02","Inspect the fit","Check eyelids, jaw travel and lip contact in 3D."],["03","Add speech","Export a new GLB take. The source file stays intact."]]:
			var tile=P.panel(recent,P.PANEL,9,true)
			var note=P.col(P.pad(tile,18,14),6)
			var h=P.row(note)
			P.tag(h,line[0],P.GOLD)
			P.label(h,line[1],16,P.INK,true)
			P.paragraph(note,line[2],14)
		return
	heading.text="Recent projects"
	for info in projects.slice(0,3):
		var tile=P.panel(recent,P.PANEL,9,true,false,P.EDGE)
		var line=P.row(P.pad(tile,12),14)
		var preview=Image.load_from_file(info.image) if FileAccess.file_exists(info.image) else null
		if preview and not preview.is_empty():
			var thumb=TextureRect.new()
			thumb.texture=ImageTexture.create_from_image(preview)
			thumb.expand_mode=TextureRect.EXPAND_IGNORE_SIZE
			thumb.stretch_mode=TextureRect.STRETCH_KEEP_ASPECT_CENTERED
			thumb.custom_minimum_size=Vector2(82,82)
			line.add_child(thumb)
		var copy=P.col(line,4,true)
		copy.size_flags_vertical=SIZE_SHRINK_CENTER
		P.tag(copy,info.profile+"  /  "+info.type,P.MUTED)
		P.label(copy,info.name,18,P.INK,true,true)
		var open=P.button(copy,"Open  →",launch.emit.bind(info.path),"quiet",info.path)
		open.size_flags_horizontal=SIZE_SHRINK_BEGIN
	for i in range(3-projects.size()):P.spacer(recent)
