extends Control
const P=preload("res://paint.gd")
signal changed
var image:ImageTexture
var original={}
var features={}
var has_fit=false
var hot=""
var dragging=""
var scale_px=1.
var center=Vector2.ZERO
var shift=Vector2.ZERO
var zoom=1.
var moving_view=false
var text=P.font(true,true)

func _ready():
	clip_contents=true
	mouse_filter=Control.MOUSE_FILTER_STOP
	resized.connect(refresh)
	mouse_default_cursor_shape=Control.CURSOR_CROSS

func clear():
	image=null
	features={}
	original={}
	has_fit=false
	dragging=""
	hot=""
	zoom=1.
	shift=Vector2.ZERO
	queue_redraw()

func set_guide(path:String,data:Dictionary):
	clear()
	if not FileAccess.file_exists(path):return
	var im=Image.load_from_file(path)
	if im==null or im.is_empty():return
	image=ImageTexture.create_from_image(im)
	original=data.duplicate(true)
	features=original.duplicate(true)
	has_fit=true
	refresh()

func reset():
	features=original.duplicate(true)
	zoom=1.
	shift=Vector2.ZERO
	refresh()
	changed.emit()

func refresh():
	scale_px=minf(size.x,size.y)*zoom/176.
	center=size*.5+shift
	queue_redraw()

func pixel(x:float,y:float):return center+Vector2(x,-y)*scale_px
func point(arr:Array):return pixel(arr[0],arr[1])
func face_at(xy:Vector2):return (xy-center)*Vector2(1,-1)/maxf(.00001,scale_px)
func shared_eye():
	return features.get("evidence",{}).get("single_eye",false) or features.get("evidence",{}).get("sensor_count",0)==1
func eye_handles():
	if features.get("evidence",{}).get("eyeless",false):return []
	if shared_eye():return ["L"]
	return features.eyes.keys()
func anchors():
	var k={}
	if not has_fit:return k
	var f=features
	for side in eye_handles():
		var eye=f.eyes[side]
		k[side]=point(eye)
		k[side+" width"]=pixel(eye[0]+eye[2]*(1. if eye[0]>=0 else -1.),eye[1])
		if "globes" not in f and "assembly" not in f:
			k[side+" height"]=pixel(eye[0],eye[1]+eye[3])
	k["Nose"]=point(f.nose)
	k["Lips"]=point(f.mouth)
	k["Chin"]=point(f.chin)
	k["Width L"]=pixel(f.mouth[0]+f.mouth[2],f.mouth[1])
	k["Width R"]=pixel(f.mouth[0]-f.mouth[2],f.mouth[1])
	return k

func pick(xy:Vector2):
	var best=13.
	var which=""
	var handles=anchors()
	for k in handles:
		var d=xy.distance_to(handles[k])
		if d<best:best=d;which=k
	return which

func update_handle(xy:Vector2):
	var q=face_at(xy).clamp(Vector2(-75,-85),Vector2(75,80))
	var f=features
	var slot=dragging.get_slice(" ",0)
	if f.eyes.has(slot):
		var eye=f.eyes[slot]
		if dragging.ends_with(" width"):
			eye[2]=clampf(absf(q.x-eye[0]),.5,32.)
			if "globes" in f or "assembly" in f:eye[3]=eye[2]
		elif dragging.ends_with(" height"):
			eye[3]=clampf(absf(q.y-eye[1]),.5,28.)
		else:
			if shared_eye() or slot.begins_with("Aux"):eye[0]=q.x
			else:eye[0]=clampf(q.x,-60.,-1.) if slot=="R" else clampf(q.x,1.,60.)
			eye[1]=clampf(q.y,-29.,64.)
		if shared_eye():f.eyes.R=f.eyes.L.duplicate()
	match dragging:
		"Nose":
			f.nose[0]=q.x
			f.nose[1]=q.y
		"Chin":
			f.chin[0]=q.x
			f.chin[1]=minf(f.mouth[1]-4.,q.y)
		"Lips":
			f.mouth[0]=clampf(q.x,-33.,33.)
			f.mouth[1]=clampf(q.y,maxf(-76.,f.chin[1]+4.),-5.)
		"Width L","Width R":
			f.mouth[2]=clampf(absf(q.x-f.mouth[0]),3.,43.)
	queue_redraw()
	changed.emit()

func _gui_input(event):
	if not has_fit:return
	if event is InputEventMouseButton:
		match event.button_index:
			MOUSE_BUTTON_LEFT:
				if event.pressed:dragging=pick(event.position)
				else:dragging=""
			MOUSE_BUTTON_MIDDLE,MOUSE_BUTTON_RIGHT:moving_view=event.pressed
			MOUSE_BUTTON_WHEEL_UP,MOUSE_BUTTON_WHEEL_DOWN:
				if event.pressed:
					var target=face_at(event.position)
					zoom=clampf(zoom*(1.24 if event.button_index==MOUSE_BUTTON_WHEEL_UP else 1./1.24),.78,6.)
					refresh()
					shift+=event.position-pixel(target.x,target.y)
					refresh()
		accept_event()
	elif event is InputEventMouseMotion:
		if not event.button_mask:moving_view=false;dragging=""
		if moving_view:shift+=event.relative;refresh()
		elif dragging:update_handle(event.position)
		else:
			hot=pick(event.position)
			mouse_default_cursor_shape=Control.CURSOR_DRAG if hot else Control.CURSOR_CROSS
			queue_redraw()
		accept_event()

func _draw():
	draw_rect(Rect2(Vector2.ZERO,size),P.BASE)
	if not has_fit:return
	var extent=scale_px*176.
	draw_texture_rect(image,Rect2(center-Vector2.ONE*extent*.5,Vector2.ONE*extent),false)
	var f=features
	for side in eye_handles():
		var e=f.eyes[side]
		var path=PackedVector2Array()
		for i in 41:
			var q=Vector2(e[2]*cos(i*TAU/40.),e[3]*sin(i*TAU/40.))
			q=q.rotated(e[4])
			path.append(pixel(e[0]+q.x,e[1]+q.y))
		draw_polyline(path,Color(P.MINT,.93),1.75,true)
	var lip=PackedVector2Array()
	for xy in original.curve:
		lip.append(pixel(f.mouth[0]+(xy[0]-original.mouth[0])*f.mouth[2]/original.mouth[2],xy[1]+f.mouth[1]-original.mouth[1]))
	if lip.size()>1:draw_polyline(lip,P.GOLD,2.,true)
	var pins=anchors()
	for name in pins:
		var v=pins[name]
		var picked=name==hot or name==dragging
		var radius=6. if name in f.eyes or name in ["Lips","Nose","Chin"] else 4.
		var clr=P.MINT if name.get_slice(" ",0) in f.eyes else P.GOLD
		draw_circle(v,radius+2.,P.BASE,true,-1,true)
		draw_circle(v,radius,P.INK if picked else clr,true,-1,true)
		if picked:
			draw_circle(v,radius+5.,P.INK,false,1.5,true)
			var label=name.replace("Aux","Eye ") if name.begins_with("Aux") else name
			if shared_eye() and name.begins_with("L") and name!="Lips":label="Eye"+name.substr(1)
			var tip=Rect2(v+Vector2(13,-30),Vector2(24+label.length()*8,23))
			draw_rect(tip,P.PANEL)
			draw_string(text,tip.position+Vector2(8,16),label,HORIZONTAL_ALIGNMENT_LEFT,-1,13,P.INK)
