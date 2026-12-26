extends Control
const P=preload("res://paint.gd")
signal scrub(t:float)
signal finished_scrub()
signal quick_cue(index:int)
signal change_cut(index:int,t:float,final:bool)
var keys=[]
var cues=[]
var pos=0.
var duration=1.
var wave=PackedFloat32Array()
var scroll=0.
var zoom=1.
var held=false
var font=P.font(false,true)
var curve=PackedVector2Array()
var highlights=PackedVector2Array()
var peaks=PackedVector2Array()
var current_cue=-1
var show_edit=false
var tail=0.
var cut=-1
var hover=-1
var editable=false

func _ready():
	mouse_default_cursor_shape=Control.CURSOR_POINTING_HAND
	custom_minimum_size.y=85
	tooltip_text="Drag to scrub    •    Scroll to zoom    •    Double-click a sound to select it"
	resized.connect(rebuild)

func load_clip(frames:Array,markers:Array,data:PackedFloat32Array):
	keys=frames
	cues=markers
	wave=data
	duration=keys[-1][0] if keys.size() else 1.
	pos=0.
	scroll=0.
	zoom=1.
	current_cue=-1
	cut=-1
	hover=-1
	rebuild()

func span() -> float:return duration/zoom
func pixel(t:float) -> float:return (t-scroll)*size.x/span()
func at(x:float) -> float:return clampf(scroll+span()*x/maxf(1.,size.x),0.,duration)

func move(t:float,follow:=false):
	pos=clampf(t,0.,duration)
	if follow and (pos>scroll+span() or pos<scroll):
		scroll=clampf(pos-span()*.1,0.,duration-span())
		rebuild()
	var lo=0
	var hi=cues.size()
	while hi>lo:
		var mid=(lo+hi)>>1
		if cues[mid].end<=t:lo=mid+1
		else:hi=mid
	current_cue=lo if lo<cues.size() and cues[lo].start<=t else -1
	queue_redraw()

func rebuild():
	curve.clear()
	highlights.clear()
	peaks.clear()
	if not size.x or not keys or not duration:return
	var step=maxi(1,int(float(keys.size())/zoom/size.x))
	for k in range(0,keys.size(),step):
		var point=keys[k]
		if point[0]<scroll-.1:continue
		if point[0]>scroll+span()+.1:break
		var v=point[1]
		var x=pixel(point[0])
		var jaw=v.get("jawOpen",0.)
		var top=max(v.get("eyeBlinkLeft",0.),v.get("eyeBlinkRight",0.),v.get("mouthSmileLeft",0.),v.get("browInnerUp",0.),v.get("eyeLookInRight",0.),v.get("eyeLookInLeft",0.),v.get("eyeLookDownLeft",0.),v.get("eyeLookUpLeft",0.))
		curve.append(Vector2(x,77.-jaw*44.))
		highlights.append(Vector2(x,77.-top*44.))
	if wave.size():
		for x in range(0,int(size.x),2):
			var left=clampi(int(at(x)*wave.size()/duration),0,wave.size()-1)
			var right=mini(wave.size(),maxi(left+1,int(at(x+2)*wave.size()/duration)))
			var peak=0.
			for i in range(left,right):peak=maxf(peak,wave[i])
			peaks.append(Vector2(x,34.-peak*12.))
			peaks.append(Vector2(x,34.+peak*12.))
	queue_redraw()

func boundary(point:Vector2) -> int:
	if not editable or point.y<(48. if peaks.size() else 24.) or cues.size()<2:return -1
	var lo=0
	var hi=cues.size()-1
	while hi>lo:
		var mid=(lo+hi)>>1
		if pixel(cues[mid].end)<point.x:lo=mid+1
		else:hi=mid
	for i in [lo,lo-1]:
		if i<0 or i+1>=cues.size():continue
		if absf(cues[i].end-cues[i+1].start)>.001:continue
		if absf(pixel(cues[i].end)-point.x)<5.:return i
	return -1

func _gui_input(e):
	if e is InputEventMouseButton:
		if e.button_index==MOUSE_BUTTON_LEFT:
			if e.pressed and not e.double_click:cut=boundary(e.position)
			if cut>=0:
				change_cut.emit(cut,at(e.position.x),not e.pressed)
				if not e.pressed:cut=-1
				accept_event()
				return
			held=e.pressed
			if held:
				scrub.emit(at(e.position.x))
				if e.double_click and current_cue>=0:quick_cue.emit(current_cue)
			else:finished_scrub.emit()
			accept_event()
		elif e.button_index in [MOUSE_BUTTON_WHEEL_UP,MOUSE_BUTTON_WHEEL_DOWN] and e.pressed:
			var fixed=at(e.position.x)
			zoom=clampf(zoom*(1.4 if e.button_index==MOUSE_BUTTON_WHEEL_UP else 1./1.4),1.,maxf(1.,duration/.25))
			scroll=clampf(fixed-e.position.x*span()/size.x,0.,duration-span())
			rebuild()
			accept_event()
	elif e is InputEventMouseMotion and cut>=0:
		var released=not (e.button_mask & MOUSE_BUTTON_MASK_LEFT)
		change_cut.emit(cut,at(e.position.x),released)
		if released:cut=-1
		accept_event()
	elif e is InputEventMouseMotion and held:
		if not e.button_mask:held=false;return
		scrub.emit(at(e.position.x))
		accept_event()
	elif e is InputEventMouseMotion:
		var i=boundary(e.position)
		if i!=hover:
			hover=i
			mouse_default_cursor_shape=Control.CURSOR_HSIZE if i>=0 else Control.CURSOR_POINTING_HAND
			queue_redraw()

func _draw():
	draw_rect(Rect2(Vector2.ZERO,size),P.WELL)
	if not keys:return
	var unit=pow(10.,floor(log(maxf(.001,span()*85./size.x))/log(10.)))
	for v in [1.,2.,5.,10.]:
		if v*unit*size.x/span()>=72.:
			unit*=v
			break
	var t=ceil(scroll/unit)*unit
	while t<=scroll+span()+.0001:
		var x=pixel(t)
		draw_line(Vector2(x,0),Vector2(x,size.y),Color(P.EDGE,.85),1.)
		if x+45<size.x:
			draw_string(font,Vector2(x+5,15),("%.2f" if unit<.1 else "%.1f")%t+"s",HORIZONTAL_ALIGNMENT_LEFT,-1,12,P.MUTED)
		t+=unit
	if peaks.size():draw_multiline(peaks,Color(P.MINT,.7),1.55)
	if cues.size():
		var y=51. if peaks.size() else 27.
		for i in cues.size():
			var c=cues[i]
			if c.end<scroll:continue
			if c.start>scroll+span():break
			var left=maxf(0.,pixel(c.start))
			var right=minf(size.x,pixel(c.end))
			var w=maxf(.6,right-left-1.)
			var tone=P.SEA
			if c.viseme in ["MBP","FV","L","TH","TDN","KG","S","CH"]:tone=Color("45372d")
			if c.viseme=="Neutral":tone=P.TILE
			if i==current_cue:tone=P.MINT
			draw_rect(Rect2(left,y,w,80.-y),tone)
			var word=c.viseme if c.viseme!="Neutral" else "·"
			if w>word.length()*7.+4.:
				draw_string(font,Vector2(left,(80.+y)*.5+4.),word,HORIZONTAL_ALIGNMENT_CENTER,w,12,P.DARK if i==current_cue else P.INK)
		var active=cut if cut>=0 else hover
		if editable and active>=0 and active<cues.size():
			var edge=pixel(cues[active].end)
			draw_line(Vector2(edge,y-3.),Vector2(edge,82.),P.GOLD,3.,true)
			draw_circle(Vector2(edge,y),4.,P.GOLD)
	elif curve.size()>1:
		draw_polyline(highlights,Color(P.GOLD,.8),1.8,true)
		draw_polyline(curve,P.MINT,2.,true)
	var x=clampf(pixel(pos),0.,size.x-1.)
	if pos>=scroll and pos<=scroll+span():
		draw_line(Vector2(x,0),Vector2(x,size.y),P.INK,1.5,true)
		draw_colored_polygon(PackedVector2Array([Vector2(x-5,0),Vector2(x+5,0),Vector2(x,7)]),P.INK)
