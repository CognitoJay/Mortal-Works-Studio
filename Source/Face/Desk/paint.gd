extends RefCounted
# Typography, contrast, keyboard focus and the shared workstation controls.
const BASE = Color("0e0e10")
const PANEL = Color("1d1c1e")
const WELL = Color("0d0d0f")
const TILE = Color("262628")
const HOVER = Color("3d3b3a")
const EDGE = Color("575354")
const INK = Color("f0ebea")
const DIM = Color("c9c3bf")
const MUTED = Color("a59d99")
const MINT = Color("ff3936")
const DARK = Color("060606")
const SEA = Color("f33230")
const GOLD = Color("ff9863")
const RED = Color("ff544c")
const EXPAND = Control.SIZE_EXPAND_FILL

static func box(c: Color, radius:=7, x:=0, y:=0, edge:=Color.TRANSPARENT) -> StyleBoxFlat:
	var b=StyleBoxFlat.new()
	b.bg_color=c
	b.set_corner_radius_all(mini(2,radius))
	b.content_margin_left=x
	b.content_margin_top=y
	b.content_margin_right=x
	b.content_margin_bottom=y
	if edge.a:
		b.set_border_width_all(1)
		b.border_color=edge
	b.anti_aliasing=radius>0
	return b

static var fonts={}
static func font(bold:=false, mono:=false) -> Font:
	if bold and not mono:
		if fonts.has("strong"):return fonts.strong
		var file=FontFile.new()
		if file.load_dynamic_font(OS.get_environment("MW_NEXUS")+"/Interface/Type/MWSector-Bold.ttf")==OK:
			fonts.strong=file
			return file
	var f=SystemFont.new()
	f.font_names=["Consolas","Cascadia Mono","Courier New"] if mono else ["Segoe UI Variable Text","Segoe UI","Inter","Arial"]
	f.font_weight=650 if bold else 420
	f.allow_system_fallback=true
	return f

static func style() -> Theme:
	var t=Theme.new()
	t.default_font=font()
	t.default_font_size=15
	var focus=box(Color.TRANSPARENT,6,0,0,MINT)
	for type in ["Button","OptionButton","MenuButton","CheckButton","CheckBox"]:
		t.set_stylebox("normal",type,box(TILE,6,12,8))
		t.set_stylebox("hover",type,box(HOVER,6,12,8))
		t.set_stylebox("pressed",type,box(SEA,6,12,8))
		t.set_stylebox("hover_pressed",type,box(SEA.lightened(.07),6,12,8))
		t.set_stylebox("disabled",type,box(TILE.darkened(.25),6,12,8))
		t.set_stylebox("focus",type,focus)
		t.set_color("font_color",type,INK)
		t.set_color("font_hover_color",type,Color.WHITE)
		t.set_color("font_disabled_color",type,MUTED)
		t.set_color("font_pressed_color",type,DARK)
		t.set_color("font_hover_pressed_color",type,DARK)
		t.set_constant("h_separation",type,8)
	for type in ["TextEdit","LineEdit"]:
		t.set_stylebox("normal",type,box(WELL,6,12,10,EDGE))
		t.set_stylebox("focus",type,box(WELL,6,12,10,MINT))
		t.set_color("font_color",type,INK)
		t.set_color("font_placeholder_color",type,MUTED)
		t.set_color("caret_color",type,MINT)
		t.set_color("selection_color",type,SEA)
	t.set_color("font_color","Label",INK)
	t.set_stylebox("panel","PopupMenu",box(TILE,7,6,6,EDGE))
	t.set_stylebox("hover","PopupMenu",box(SEA,5))
	t.set_constant("v_separation","PopupMenu",12)
	t.set_color("font_color","PopupMenu",INK)
	t.set_stylebox("panel","PanelContainer",box(PANEL,0))
	t.set_stylebox("background","ProgressBar",box(EDGE,2))
	t.set_stylebox("fill","ProgressBar",box(MINT,2))
	t.set_stylebox("slider","HSlider",box(EDGE,3,0,3))
	t.set_stylebox("grabber_area","HSlider",box(MINT.darkened(.14),3,0,3))
	t.set_stylebox("grabber_area_highlight","HSlider",box(MINT,3,0,3))
	for mode in ["grabber","grabber_highlight","grabber_disabled"]:
		var img=Image.create(16,16,false,Image.FORMAT_RGBA8)
		for y in 16:
			for x in 16:
				var r=maxf(absf(x-7.5),absf(y-7.5))
				var c=Color("efeeee").lerp(Color("696665"),float(y)/15.) if mode=="grabber" else MINT
				if mode=="grabber_disabled":c=MUTED
				img.set_pixel(x,y,Color(c,clampf(7.5-r,0,1)))
		t.set_icon(mode,"HSlider",ImageTexture.create_from_image(img))
	t.set_stylebox("scroll","VScrollBar",box(PANEL,2,3))
	t.set_stylebox("grabber","VScrollBar",box(HOVER,3,3,12))
	t.set_stylebox("grabber_highlight","VScrollBar",box(MUTED,3,3,12))
	t.set_stylebox("grabber_pressed","VScrollBar",box(DIM,3,3,12))
	return t

static func add(parent: Node, child: Control, h:=false, v:=false) -> Control:
	if h:child.size_flags_horizontal=EXPAND
	if v:child.size_flags_vertical=EXPAND
	parent.add_child(child)
	return child

static func panel(p:Node, color:=PANEL, radius:=0, h:=false, v:=false, edge:=Color.TRANSPARENT) -> PanelContainer:
	var n=PanelContainer.new()
	n.add_theme_stylebox_override("panel",box(color,radius,0,0,edge))
	add(p,n,h,v)
	return n

static func pad(p:Node, x:int, y:int=-1, h:=false, v:=false) -> MarginContainer:
	if y<0:y=x
	var n=MarginContainer.new()
	for side in ["left","right","top","bottom"]:
		n.add_theme_constant_override("margin_"+side,x if side in ["left","right"] else y)
	add(p,n,h,v)
	return n

static func row(p:Node, gap:=8, h:=false, v:=false) -> HBoxContainer:
	var n=HBoxContainer.new()
	n.add_theme_constant_override("separation",gap)
	add(p,n,h,v)
	return n

static func col(p:Node, gap:=8, h:=false, v:=false) -> VBoxContainer:
	var n=VBoxContainer.new()
	n.add_theme_constant_override("separation",gap)
	add(p,n,h,v)
	return n

static func grid(p:Node, columns:=2, gap:=8) -> GridContainer:
	var n=GridContainer.new()
	n.columns=columns
	n.add_theme_constant_override("h_separation",gap)
	n.add_theme_constant_override("v_separation",gap)
	add(p,n)
	return n

static func spacer(p:Node, vertical:=false, amount:=0) -> Control:
	var n=Control.new()
	n.mouse_filter=Control.MOUSE_FILTER_IGNORE
	n.custom_minimum_size=Vector2(0,amount) if vertical else Vector2(amount,0)
	add(p,n,not vertical and not amount,vertical and not amount)
	return n

static func rule(p:Node, vertical:=false) -> ColorRect:
	var n=ColorRect.new()
	n.color=EDGE
	n.custom_minimum_size=Vector2(1,0) if vertical else Vector2(0,1)
	add(p,n)
	return n

static func label(p:Node, text:String, size:=15, color:=INK, bold:=false, h:=false, mono:=false) -> Label:
	var n=Label.new()
	n.text=text
	n.add_theme_font_size_override("font_size",size)
	n.add_theme_color_override("font_color",color)
	if mono or bold:n.add_theme_font_override("font",font(bold,mono))
	if h:
		n.clip_text=true
		n.text_overrun_behavior=TextServer.OVERRUN_TRIM_ELLIPSIS
	add(p,n,h)
	return n

static func paragraph(p:Node, text:String, size:=15, color:=DIM) -> Label:
	var n=label(p,text,size,color)
	n.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
	n.add_theme_constant_override("line_spacing",4)
	return n

static func tag(p:Node, text:String, color:=MUTED) -> Label:
	var n=label(p,text.to_upper(),12,color,true,false,true)
	return n

static func tint(n:Button, kind:String):
	for mode in ["normal","hover","pressed","hover_pressed","disabled"]:
		var c=INK
		var bg=TILE
		if mode=="hover":bg=HOVER
		elif mode in ["pressed","hover_pressed"]:bg=SEA;c=DARK
		match kind:
			"go":
				c=DARK
				bg=MINT.lightened(.15) if mode=="hover" else MINT
				if mode=="pressed":bg=MINT.darkened(.16)
			"active":
				c=DARK
				bg=SEA.lightened(.04) if mode=="hover" else SEA
			"quiet","tab":
				c=INK if mode=="hover" else DIM
				bg=HOVER if mode=="hover" else Color.TRANSPARENT
			"danger":
				c=RED
		if mode=="disabled":
			c=MUTED.darkened(.26)
			bg=Color.TRANSPARENT if kind=="quiet" else WELL
		var compact=kind in ["tab","quiet","active"]
		var plate=box(bg,2,9 if compact else 12,8)
		if bg.a and mode!="disabled":
			plate.set_border_width_all(1)
			plate.border_color=Color("fe7372") if c==DARK else Color("706a66")
			plate.border_width_bottom=2
			plate.shadow_size=2
			plate.shadow_color=Color("000000b5")
		n.add_theme_stylebox_override(mode,plate)
		n.add_theme_color_override("font_color" if mode=="normal" else "font_"+mode+"_color",c)

static func button(p:Node, title:String, cb:Callable, kind:="base", hint:="", h:=false) -> Button:
	var n=Button.new()
	n.text=title
	n.tooltip_text=hint
	n.mouse_default_cursor_shape=Control.CURSOR_POINTING_HAND
	n.focus_mode=Control.FOCUS_CLICK if kind=="tab" else Control.FOCUS_ALL
	n.add_theme_font_size_override("font_size",14)
	n.add_theme_font_override("font",font(true))
	tint(n,kind)
	if cb.is_valid():n.pressed.connect(cb)
	add(p,n,h)
	return n

static func options(p:Node, items:Array, cb:Callable, h:=true) -> OptionButton:
	var n=OptionButton.new()
	for item in items:n.add_item(item)
	n.mouse_default_cursor_shape=Control.CURSOR_POINTING_HAND
	n.fit_to_longest_item=false
	if not items.is_empty():n.select(0)
	if cb.is_valid():n.item_selected.connect(cb)
	add(p,n,h)
	return n

static func clear(p:Node):
	for n in p.get_children():
		p.remove_child(n)
		n.queue_free()

static func fill(n:Control):
	n.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
