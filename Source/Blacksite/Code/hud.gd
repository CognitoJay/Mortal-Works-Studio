extends Control
## In-world creator overlay. One coordinate system for rendering and picking.
const PARCHMENT=Color("f2ecdf")
const GOLD=Color("eed098")
const MUTED=Color("a7b9ce")
const SMOKE=Color("546578")
const BRASS=Color("977b54")
const LINE=Color("35465b")
const AQUA=Color("87e4f7")
const DARK=Color("060e19")
const MIDDLE=Color("162638ee")
const DYES=["241b24","51352f","79432e","bf713d","e0b278","eae1c9","92758f","414968"]
const BODY=["Height","Shoulders","Waist","Hips","Legs","Arms"]
const STOCK=[6,7,0,2]
const STYLE=["Suncourt","Wayfarer","Greenwarden","Pact notary"]
const HAIR=["Sweep","High knot","Waves","None","Curls","Cascade"]
const RACE=["Human","Elf","Dwarf","Orc"]
const CAP=["Form","Style","Light","Worlds"]
const TITLES=["","Wardrobe","Dais lighting","The eight arches"]
var s
var j
var art
var serif
var regular
var strong
var sm_caps
var targets:=[]
var panels:=[]
var area:Rect2
var px:=0.
var py:=0.
var width:=404.
var inside:=352.
var hover:=""
var down:=""
var drag:={}
var pointer:=Vector2(-100.,-100.)
var boxes:={}
var text_shadow:=Color("040911d9")

func bind(controller):
    s=controller
    j=s.j
    art=s.bank.worlds
    set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    mouse_filter=Control.MOUSE_FILTER_IGNORE
    regular=s.main.atelier.sans
    strong=s.main.atelier.bold
    var type=SystemFont.new()
    type.font_names=PackedStringArray(["Constantia","Georgia","Cambria","Times New Roman"])
    type.fallbacks=[regular]
    serif=type
    var upper=FontVariation.new()
    upper.base_font=strong
    upper.spacing_glyph=2
    sm_caps=upper
    set_process(false)
    queue_redraw()

func refresh():
    queue_redraw()

func dragging()->bool:return not drag.is_empty()

func cancel_drag():
    down=""
    drag={}
    hover=""
    if not s.test_mode:Input.set_default_cursor_shape(Input.CURSOR_ARROW)
    queue_redraw()

func hit(key:String,r:Rect2,kind:="",lo:=0.,hi:=1.):
    targets.append({"key":key,"rect":r,"kind":kind,"lo":lo,"hi":hi})

func target_at(pos:Vector2)->Dictionary:
    for i in range(targets.size()-1,-1,-1):
        if targets[i].rect.has_point(pos):return targets[i]
    return {}

func contains(pos:Vector2)->bool:
    if not visible:return false
    for part in panels:
        if part.has_point(pos):return true
    return not target_at(pos).is_empty()

func update_drag(pos:Vector2):
    if drag.is_empty():return
    var rect:Rect2=drag.rect
    if drag.kind=="slide":
        var t=clampf((pos.x-rect.position.x)/rect.size.x,0.,1.)
        s.adjust(drag.key,lerpf(drag.lo,drag.hi,t))
    elif drag.kind=="dial":
        var relative=pos-rect.get_center()
        if relative.length()>4.:
            s.adjust("light1",rad_to_deg(atan2(relative.x,relative.y)))
    elif drag.kind=="elevation":
        var t=clampf((rect.end.y-pos.y)/rect.size.y,0.,1.)
        s.adjust("light2",lerpf(-75.,89.,t))

func motion(pos:Vector2)->bool:
    pointer=pos
    if dragging():
        update_drag(pos)
        queue_redraw()
        return true
    var t=target_at(pos)
    var key=t.get("key","")
    if key!=hover:
        hover=key
        if not s.test_mode and not s.captured:
            var shape=Input.CURSOR_ARROW
            if not t.is_empty():shape=Input.CURSOR_POINTING_HAND if t.kind=="" else (Input.CURSOR_HSIZE if t.kind=="slide" else Input.CURSOR_MOVE)
            Input.set_default_cursor_shape(shape)
        queue_redraw()
    return false

func press(pos:Vector2)->bool:
    pointer=pos
    var t=target_at(pos)
    if t.is_empty():return contains(pos)
    down=t.key
    if t.kind!="":
        drag=t
        s.begin_adjust(t.key)
        update_drag(pos)
    queue_redraw()
    return true

func release(pos:Vector2):
    pointer=pos
    var activated=down
    var trigger=drag.is_empty() and not down.is_empty() and target_at(pos).get("key","")==down
    if dragging():update_drag(pos)
    down=""
    drag={}
    if trigger:s.action(activated)
    queue_redraw()

func font(kind:int):
    return [regular,strong,serif,sm_caps][kind]

func text(label,x:float,y:float,pt:int=17,tint:Color=PARCHMENT,kind:int=0,w:float=-1.,align:int=0,shadow:=false):
    var f=font(kind)
    var base=Vector2(roundf(x),roundf(y+(f.get_ascent(pt)-f.get_descent(pt))*.5))
    if shadow:draw_string(f,base+Vector2(1,2),str(label),align,w,pt,text_shadow)
    draw_string(f,base,str(label),align,w,pt,tint)

func centred(label,r:Rect2,pt:=17,tint:=PARCHMENT,kind:=1):
    text(label,r.position.x,r.get_center().y,pt,tint,kind,r.size.x,HORIZONTAL_ALIGNMENT_CENTER)

func rule(x1:float,y1:float,x2:float,y2:float,col:Color=LINE,weight:=1.):
    draw_line(Vector2(x1,y1),Vector2(x2,y2),col,weight,true)

func shape(r:Rect2,fill:Color,edge:=Color.TRANSPARENT,radius:=5,stroke:=1):
    var key=str(fill.to_rgba32())+"."+str(edge.to_rgba32())+"."+str(radius)+"."+str(stroke)
    if not boxes.has(key):
        var b=StyleBoxFlat.new()
        b.bg_color=fill
        b.set_corner_radius_all(radius)
        b.border_color=edge
        b.set_border_width_all(0 if edge.a<.002 else stroke)
        b.anti_aliasing=true
        boxes[key]=b
    draw_style_box(boxes[key],r)

func diamond(c:Vector2,r:float,col:Color,hollow:=false):
    var pts=PackedVector2Array([c+Vector2.UP*r,c+Vector2.RIGHT*r,c+Vector2.DOWN*r,c+Vector2.LEFT*r,c+Vector2.UP*r])
    if hollow:draw_polyline(pts,col,1.25,true)
    else:draw_colored_polygon(pts,col)

func ring(c:Vector2,r:float,col:Color,w:=1.):
    draw_arc(c,r,0,TAU,64,col,w,true)

func star(c:Vector2,r:float,col:Color,n:int=4):
    var v=PackedVector2Array()
    for i in n*2:
        v.append(c+Vector2.from_angle(-PI*.5+i*PI/n)*r*(.267 if i%2 else 1.))
    draw_colored_polygon(v,col)

func emblem(c:Vector2,r:float,col:Color,w:int):
    var n:int=art.GLYPHS[w]
    ring(c,r*.82,Color(col,.63),1.1)
    ring(c,r*.56,col,1.)
    for i in n:
        var dir=Vector2.from_angle(-PI*.5+TAU*i/n)
        var side=dir.orthogonal()
        draw_polyline(PackedVector2Array([c+dir*r*.47+side*r*.174,c+dir*r,c+dir*r*.47-side*r*.174]),col,1.2,true)
    star(c,r*.39,col,4)
    draw_circle(c,r*.075,Color.WHITE)

func icon(key:String,c:Vector2,k:Color):
    if key in ["undo","redo"]:
        var d=-1. if key=="redo" else 1.
        draw_arc(c+Vector2(0,2),7.5,-PI*.5 if d>0 else PI*.5,PI*.5 if d>0 else PI*1.5,30,k,1.5,true)
        draw_polyline(PackedVector2Array([c+Vector2(0,-10),c+Vector2(-6*d,-5.5),c+Vector2(0,-1)]),k,1.5,true)
        draw_line(c+Vector2(-6*d,-5.5),c+Vector2(1*d,-5.5),k,1.4,true)
    elif key=="save":
        shape(Rect2(c-Vector2(8,9),Vector2(16,18)),Color.TRANSPARENT,k,2)
        rule(c.x-4,c.y-8,c.x-4,c.y-3,k,1.4)
        rule(c.x-4,c.y-3,c.x+4,c.y-3,k,1.4)
        rule(c.x+4,c.y-8,c.x+4,c.y-3,k,1.4)
        shape(Rect2(c+Vector2(-4,2),Vector2(8,7)),Color.TRANSPARENT,k,1)
    elif key=="shot":
        shape(Rect2(c-Vector2(10,6),Vector2(20,14)),Color.TRANSPARENT,k,3)
        ring(c+Vector2(0,1),4.,k,1.4)
        rule(c.x-4,c.y-8,c.x+4,c.y-8,k,2.)
    elif key=="pause":
        ring(c,7.,k,1.5)
        ring(c,2.,k,1.5)
        for n in 8:
            var v=Vector2.from_angle(n*PI*.25)
            draw_line(c+v*7,c+v*10,k,2.3,true)
    elif key in ["gates","world"]:
        draw_arc(c,7.,PI,TAU,22,k,1.38,true)
        rule(c.x-7,c.y,c.x-7,c.y+9,k,1.4)
        rule(c.x+7,c.y,c.x+7,c.y+9,k,1.4)
        star(c+Vector2(0,2),4.,k)
    elif key=="camera":
        ring(c,7.,k,1.5)
        for n in 4:
            var a=Vector2.from_angle(n*PI*.5)
            draw_line(c+5.*a,c+11.*a,k,1.5,true)
    elif key=="clean":
        draw_polyline(PackedVector2Array([c+Vector2(-11,0),c+Vector2(-5,-5),c+Vector2(4,-5),c+Vector2(11,0),c+Vector2(5,5),c+Vector2(-5,5),c+Vector2(-11,0)]),k,1.3,true)
        ring(c,3.,k,1.2)

func keycap(label,c:Vector2,w:=31.,h:=26.,dark:=false):
    var r=Rect2(c-Vector2(w,h)*.5,Vector2(w,h))
    shape(r,Color("55442921") if dark else Color("172a3c"),Color("695834aa") if dark else Color("556a80"),4)
    centred(label,r,14,Color("352b1e") if dark else Color("dae5ef"),1)

func button(key:String,label:String,r:Rect2,selected:=false,primary:=false,pt:=16):
    var h=hover==key or down==key
    var bg=Color("223949") if selected else MIDDLE
    var fg=AQUA if selected else Color("dbe2e9")
    var bar=Color("5c99ac") if selected else LINE
    if h:
        bg=Color("29465d")
        bar=GOLD
        fg=PARCHMENT
    if primary:
        fg=Color("2b2013")
        bg=Color("f2dbad") if h else GOLD
        bar=Color("f8dfaf")
    shape(r,bg,bar,5)
    centred(label,r,pt,fg,1)
    hit(key,r)

func group(labels:Array,prefix:String,chosen:int,y:float,cols:int,ht:=38.,values:=[]):
    var span=(inside-7.*(cols-1))/cols
    for i in labels.size():
        var val=values[i] if not values.is_empty() else i
        var x=px+(span+7.)*(i%cols)
        var yy=y+floorf(float(i)/cols)*(ht+7.)
        button(prefix+str(val),labels[i],Rect2(x,yy,span,ht),chosen==val,false,15 if cols>3 else 16)

func caption(label:String,y:float):
    text(label,px,y,12,GOLD,3)

func slider(id:String,label:String,value:float,lo:float,hi:float,y:float,suffix:="",x0:float=-1.,wide:float=-1.):
    var left=px if x0<0. else x0
    var span=inside if wide<0. else wide
    var hot=hover==id or down==id
    var col=GOLD if hot else AQUA
    text(label,left,y,16,PARCHMENT,0)
    text(str(roundi(value))+suffix,left,y,16,col,1,span,HORIZONTAL_ALIGNMENT_RIGHT)
    var r=Rect2(left+4,y+11,span-8,23)
    var mid=r.get_center()
    var knob=Vector2(r.position.x+r.size.x*inverse_lerp(lo,hi,value),mid.y)
    rule(r.position.x,mid.y,r.end.x,mid.y,SMOKE,2.)
    rule(r.position.x,mid.y,knob.x,mid.y,col,2.)
    if lo<0.:rule(mid.x,mid.y-3,mid.x,mid.y+3,SMOKE)
    diamond(knob,hot_radius(hot)+1.3,Color("0b1421"))
    diamond(knob,hot_radius(hot),col)
    diamond(knob,2.,DARK)
    hit(id,r,"slide",lo,hi)

func hot_radius(hot:bool)->float:return 7.7 if hot else 6.

func small_control(key:String,x:float,y:float,tooltip:String,enabled:=true,plate:=false):
    var r=Rect2(x,y,37.,36.)
    var h=hover==key
    if plate or h:shape(r,Color("253749fa") if h else Color("091523da"),BRASS if h else LINE,6)
    icon(key,r.get_center(),GOLD if h else (MUTED if enabled else SMOKE))
    if enabled:hit(key,r)
    if h and enabled:s.hover_hint=tooltip

func form(y:float):
    var state=s.main.state
    caption("BASE MODEL",y)
    group(["Elara","Cael"],"hero",0 if s.avatar.rig.female else 1,y+19.,2,40.)
    caption("ANCESTRY",y+92.)
    group(RACE,"race",state.race,y+111.,4,38.)
    caption("PROPORTIONS",y+187.)
    var reset=Rect2(px+inside-70.,y+172.,70.,30.)
    text("Reset",reset.position.x,reset.get_center().y,15,AQUA if hover=="resetbody" else MUTED,0,70.,HORIZONTAL_ALIGNMENT_RIGHT)
    hit("resetbody",reset)
    for i in 6:
        slider("body"+str(i),BODY[i],state.body[i],1.,100.,y+222.+i*49.)

func wardrobe(y:float):
    var state=s.main.state
    caption("OUTFIT",y)
    group(STYLE,"cloth",state.outfit,y+21.,2,44.,STOCK)
    caption("HAIR",y+152.)
    group(HAIR,"hair",state.hair,y+174.,3,42.)
    caption("HAIR DYE",y+305.)
    var chosen=Color.from_hsv(state.hair_hsv[0]/360.,state.hair_hsv[1]/100.,state.hair_hsv[2]/100.)
    text("#"+chosen.to_html(false).to_upper(),px+inside-110.,y+304.,15,MUTED,1,110.,HORIZONTAL_ALIGNMENT_RIGHT)
    for i in DYES.size():
        var r=Rect2(px+(inside-36.)*i/7.,y+329.,36.,36.)
        var key="dye"+str(i)
        var col=Color(DYES[i])
        var picked=absf(col.r-chosen.r)+absf(col.g-chosen.g)+absf(col.b-chosen.b)<.028
        draw_circle(r.get_center(),15.7,col)
        ring(r.get_center(),15.7,SMOKE)
        if picked or hover==key:ring(r.get_center(),18.7,GOLD if picked else MUTED,2.)
        hit(key,r.grow(3.))
    var card=Rect2(px,y+411.,inside,86.)
    shape(card,Color("142336"),Color("2b4057"),6)
    text("More in Studio",px+16,y+438.,18,GOLD,1)
    text("Tailoring, portraits and fine details",px+16,y+469.,16,MUTED)
    hit("studio",card)

func lights(y:float):
    var rig=s.lighting
    caption("PRESETS",y)
    var enabled=rig.enabled[j.world]
    var switch=Rect2(px+inside-127.,y-14.,127.,27.)
    text("Dais lights",switch.position.x+8.,y,14,AQUA if hover=="dais" else MUTED,1)
    var track=Rect2(switch.end.x-35.,y-8.,35.,16.)
    shape(track,Color("2e6671") if enabled else LINE,Color.TRANSPARENT,8)
    draw_circle(Vector2(track.position.x+(26. if enabled else 9.),y),6.,AQUA if enabled else MUTED)
    hit("dais",switch)
    group(rig.CAPTION,"preset",-1,y+17.,4,35.)
    var dial=Rect2(px+2.,y+76.,122.,122.)
    var c=dial.get_center()
    var base=Color("162c3d")
    draw_circle(c,52.,Color("071422"))
    ring(c,52.,Color("486274"),1.)
    ring(c,37.,base,1.)
    for i in 24:
        var ray=Vector2.from_angle(i*TAU/24.)
        draw_line(c+ray*(43. if i%6==0 else 47.),c+ray*52.,SMOKE,1.4,true)
    var radial=Vector2(sin(deg_to_rad(rig.val(1))),cos(deg_to_rad(rig.val(1))))
    var spot=c+radial*42.
    draw_circle(spot,13.,Color(GOLD,.114))
    draw_circle(spot,9.,GOLD)
    star(spot,5.5,DARK)
    draw_line(c+radial*13.,spot-radial*11.,GOLD,1.4,true)
    draw_circle(c,6.,AQUA)
    draw_colored_polygon(PackedVector2Array([c+Vector2(-3,8),c+Vector2(3,8),c+Vector2(0,13)]),AQUA)
    hit("light1dial",dial,"dial")
    var x=px+151.
    slider("light1","Azimuth",rig.val(1),-180.,180.,y+88.,"°",x,inside-151.)
    slider("light2","Elevation",rig.val(2),-75.,89.,y+147.,"°",x,inside-151.)
    rule(px,y+209.,px+inside,y+209.)
    var indices=[0,3,4,5]
    for k in 4:
        var i=indices[k]
        var limits=rig.BOUNDS[i]
        slider("light"+str(i),rig.LABELS[i],rig.val(i),limits[0],limits[1],y+236.+k*51.,"%" if i!=5 else "")
    button("lock","Follow camera" if rig.lock_camera else "Fixed in world",Rect2(px,y+445.,inside*.49,40.),rig.lock_camera,false,15)
    button("link","Copy to all worlds",Rect2(px+inside*.51,y+445.,inside*.49,40.),false,false,15)
    text("Saved separately for each world",px,y+506,14,MUTED,0,inside,HORIZONTAL_ALIGNMENT_CENTER)

func worlds(y:float):
    caption("CHOOSE A HEADING",y)
    text("Face an arch, then walk through it.",px,y+30.,16,MUTED)
    for i in 8:
        var id=j.target_world(j.world,i)
        var k="aim"+str(i)
        var picked=s.follow_target==i
        var r=Rect2(px,y+58.+i*50.,inside,44.)
        var a=art.gate_light(id)
        shape(r,Color("203546") if hover==k or picked else MIDDLE,a if picked else LINE,5)
        var mid=r.get_center().y
        emblem(Vector2(px+24.,mid),14.,a,id)
        text(art.title(id),px+50.,mid,17,PARCHMENT,1)
        text("%03d°"%roundi(rad_to_deg(j.angle(i))),px+inside-81.,mid,15,a if picked else MUTED,0,65.,HORIZONTAL_ALIGNMENT_RIGHT)
        hit(k,r)
    button("gates","Dismiss arches" if j.requested_gates else "Summon arches",Rect2(px,y+468.,inside,40.),j.requested_gates)

func parchment(r:Rect2):
    shape(r.grow(6.),Color("03071132"),Color.TRANSPARENT,15)
    shape(r,Color("081220f6"),Color("57616a"),10)
    shape(r.grow(-4.),Color.TRANSPARENT,Color("263849b6"),7)
    var tl=r.position
    var tr=Vector2(r.end.x,tl.y)
    for end in [tl,tr]:
        var d=1. if end==tl else -1.
        rule(end.x+8*d,end.y+25,end.x+8*d,end.y+12,BRASS)
        rule(end.x+12*d,end.y+8,end.x+25*d,end.y+8,BRASS)
        diamond(end+Vector2(10*d,10),2.45,GOLD)
    rule(tl.x+32.,tl.y,tr.x-32.,tr.y,Color("ceae77"),1.4)
    panels.append(r)

func editor(only_light:bool):
    var tab=2 if only_light else s.page
    var h=753. if not only_light else 674.
    var x=size.x-width-32.
    py=roundf((size.y-h)*.5)
    area=Rect2(x,py,width,h)
    parchment(area)
    px=x+26.
    var state=s.main.state
    var name_text="Elara" if s.avatar.rig.female else "Cael"
    var label=TITLES[tab] if tab!=0 else name_text
    text(label,px,py+44.,32,PARCHMENT,2)
    if tab<2:
        small_control("undo",px+inside-113,py+25,"Undo   Ctrl Z",not s.main.past.is_empty())
        small_control("redo",px+inside-75,py+25,"Redo   Ctrl Y",not s.main.future.is_empty())
        small_control("save",px+inside-37,py+25,"Save session   Ctrl S",true)
    else:
        small_control("save",px+inside-37,py+25,"Save session   Ctrl S",true)
    rule(px,py+74,px+inside,py+74)
    if not only_light:
        for i in 4:
            var r=Rect2(px+i*inside/4.,py+76.,inside/4.,45.)
            var active=tab==i
            var k="tab"+str(i)
            centred(CAP[i],r,17,GOLD if active else (PARCHMENT if hover==k else MUTED))
            rule(r.position.x,r.end.y,r.end.x,r.end.y,GOLD if active else LINE,2. if active else 1.)
            hit(k,r)
        var y=py+151.
        match tab:
            0:form(y)
            1:wardrobe(y)
            2:lights(y)
            3:worlds(y)
        rule(px,py+683,px+inside,py+683)
        var back=Rect2(px,py+696.,146.,39.)
        var exit=Rect2(px+156.,py+696.,inside-156.,39.)
        button("studio","",back)
        text("Studio",px+17.,back.get_center().y,17,PARCHMENT,1)
        keycap("F8",Vector2(back.end.x-32.,back.get_center().y),39.,24.)
        button("leave","",exit,false,true)
        text("Explore",exit.position.x+28.,exit.get_center().y,18,Color("332617"),1)
        keycap("Tab",Vector2(exit.end.x-39.,exit.get_center().y),44.,25.,true)
    else:
        lights(py+100.)
        button("light","Return to exploration    L",Rect2(px,py+619.,inside,37.),false,true)
    if not s.hover_hint.is_empty():tip(s.hover_hint)

func location():
    var c=Vector2(63.,69.)
    var col=art.sigil(j.world)
    var title=art.title(j.world)
    var tw=serif.get_string_size(title,HORIZONTAL_ALIGNMENT_LEFT,-1,35).x
    var r=Rect2(23,25,tw+113.,88.)
    shape(r,Color("061120bd"),Color("b899635c"),9)
    emblem(c,26.,GOLD,j.world)
    text("MORTAL WORKS",104,49,12,GOLD,3)
    text(title,103,82,35,PARCHMENT,2,-1.,0,true)
    if not s.quick_light:
        var b=Rect2(25,127,210,42)
        shape(b,Color("081526de"),Color("7c7968") if hover=="gates" else Color("3c5368"),6)
        keycap("Q",Vector2(b.position.x+24,b.get_center().y))
        text("Hide arches" if j.requested_gates else "Show arches",b.position.x+49,b.get_center().y,16,PARCHMENT,1)
        icon("gates",b.end-Vector2(23,21),col if j.requested_gates else MUTED)
        hit("gates",b)

func corner():
    var base=Vector2(26,size.y-64.)
    for i in 4:
        small_control(["camera","shot","clean","pause"][i],base.x+45.*i,base.y,["Reset view   R","Take photo   P","Hide interface   H","Options   Esc"][i],true,true)
    var width_left=size.x-width-48.
    if width_left>843.:
        var rect=Rect2(roundf((width_left-438.)*.5+28),base.y,438.,36.)
        shape(rect,Color("091420d9"),Color("364862a9"),6)
        centred("Drag to orbit    ·    Right drag to pan    ·    Wheel to zoom",rect,15,Color("d1dce6"),0)

func tip(caption_text):
    var length=regular.get_string_size(caption_text,HORIZONTAL_ALIGNMENT_LEFT,-1,15).x+30
    var tl=Vector2(clampf(pointer.x-length*.5,13.,size.x-length-15.),pointer.y-53)
    var r=Rect2(tl,Vector2(length,35))
    shape(r,Color("040d19"),BRASS,5)
    centred(caption_text,r,15,PARCHMENT,0)

func capsule(label:String,y:float,colour:Color=PARCHMENT,pt:=17):
    var w=strong.get_string_size(label,HORIZONTAL_ALIGNMENT_LEFT,-1,pt).x+48.
    var rect=Rect2((size.x-w)*.5,y-21,w,42.)
    shape(rect,Color("081321ec"),Color("766951"),7)
    centred(label,rect,pt,colour)

func navigation():
    var pad=27.
    var map=Vector2(85.,size.y-89.)
    var bg=Color("06121ed9")
    draw_circle(map,64.,bg)
    ring(map,60.,Color("5a6b7d"),1.)
    ring(map,33.,Color("40556a77"),1.)
    var arrow_angle=-j.yaw
    for i in 8:
        var point=map+Vector2.from_angle(j.angle(i)-arrow_angle-PI*.5)*43.
        var col=art.gate_light(j.target_world(j.world,i))
        if j.requested_gates:diamond(point,5.2,col)
        else:diamond(point,3.8,SMOKE,true)
        if j.proximity==i or s.follow_target==i:ring(point,8.,GOLD,1.5)
    var p=j.flat()
    var pos=map+Vector2(p.x,p.z).rotated(-arrow_angle)*4.05
    diamond(map,5.,GOLD,true)
    draw_colored_polygon(PackedVector2Array([pos+Vector2(0,-8),pos+Vector2(-5,5),pos+Vector2(0,3),pos+Vector2(5,5)]),Color.WHITE)
    var tag=Rect2(pad,pad,252,45)
    shape(tag,bg,Color("354354ae"),6)
    emblem(tag.position+Vector2(25,22.5),14.,GOLD,j.world)
    text(art.title(j.world),tag.position.x+48.,tag.get_center().y,21,PARCHMENT,2)
    var looking_at_gate=false
    if j.proximity!=-1 and j.requested_gates:
        var aim=j.anchor(j.proximity)-j.flat()
        looking_at_gate=aim.normalized().dot(-s.camera.global_basis.z)>-.18
    if looking_at_gate:
        var k=j.hint_world
        if k>=0:
            var prompt="Walk through to enter"
            if j.route_lock==j.proximity:prompt="Step away to rearm this arch"
            var r=Rect2((size.x-356.)*.5,59.,356.,85.)
            shape(r,Color("06101fea"),Color(art.sigil(k),.78),8)
            text(art.title(k),r.position.x,r.position.y+29,27,PARCHMENT,2,r.size.x,HORIZONTAL_ALIGNMENT_CENTER)
            text(prompt,r.position.x,r.position.y+61,16,art.sigil(k),0,r.size.x,HORIZONTAL_ALIGNMENT_CENTER)
    if s.banner>0. and not looking_at_gate and s.life<=0.:
        capsule(s.world_name,116.,art.sigil(j.world),23)
    elif j.armed and j.flat().length()<6.3:
        capsule("Step onto the dais to resume creation",size.y-110.,GOLD)
    var tips=[["WASD","Move",64],["Shift","Run",49],["Q","Arches",29],["F","View",29],["L","Light",29],["Tab","Recall",42],["Esc","Options",41]]
    var span=0.
    for item in tips:span+=item[2]+strong.get_string_size(item[1],HORIZONTAL_ALIGNMENT_LEFT,-1,15).x+32.
    var r=Rect2(size.x-span-23.,size.y-68.,span+2,44.)
    shape(r,bg,Color("445369"),6)
    var left=r.position.x+12.
    for item in tips:
        keycap(item[0],Vector2(left+item[2]*.5,r.get_center().y),item[2],25.)
        text(item[1],left+item[2]+8,r.get_center().y,15,PARCHMENT,1)
        left+=item[2]+strong.get_string_size(item[1],HORIZONTAL_ALIGNMENT_LEFT,-1,15).x+32.

func overlay_pause():
    draw_rect(Rect2(Vector2.ZERO,size),Color("030913a6"))
    var r=Rect2((size.x-502.)*.5,(size.y-636.)*.5,502.,636.)
    parchment(r)
    var x=r.position.x+35.
    var y=r.position.y
    var span=r.size.x-70.
    text("Options",x,y+50,34,PARCHMENT,2)
    keycap("Esc",Vector2(r.end.x-57,y+48),48.,26.)
    rule(x,y+82,x+span,y+82)
    slider("sense","Mouse sensitivity",s.sensitivity,25.,220.,y+112.,"%",x,span)
    slider("volume","Sound effects",s.volume,0.,100.,y+172.,"%",x,span)
    button("polish","Reflections   "+("On" if s.court.polished else "Off"),Rect2(x,y+224,211,39),s.court.polished)
    button("invert","Invert Y   "+("On" if s.invert_y else "Off"),Rect2(x+221,y+224,211,39),s.invert_y)
    button("effects","Lens effects   "+("On" if s.effects else "Off"),Rect2(x,y+274,211,39),s.effects)
    button("fullscreen","Windowed    F11" if s.fullscreen else "Fullscreen    F11",Rect2(x+221,y+274,211,39),s.fullscreen)
    y+=50.
    text("Space   Jump      ·      P   Photo      ·      H   Hide interface",x,y+303.,16,MUTED,0,span,HORIZONTAL_ALIGNMENT_CENTER)
    text("Q   Arches      ·      L   Light      ·      Tab   Leave or return",x,y+335.,16,MUTED,0,span,HORIZONTAL_ALIGNMENT_CENTER)
    rule(x,y+367,x+span,y+367)
    button("resume","Resume",Rect2(x,y+391.,span,43),false,true,18)
    button("home" if j.exploring() else "save","Recall to dais" if j.exploring() else "Save session",Rect2(x,y+448.,211,40))
    button("photos","Open photos",Rect2(x+221.,y+448.,211,40))
    button("quit","Save and quit",Rect2(x,y+504.,span,40.))

func transition():
    if j.mode==j.CROSSING:
        var x=clampf(j.elapsed/j.TRANSIT,0.,1.)
        var alpha=smoothstep(.161,.398,x)*(1.-smoothstep(.6,.87,x))
        var c=art.gate_light(j.destination)
        if alpha<.12:return
        var mid=size*.5
        if alpha>.06:
            for n in 3:ring(mid,36.+x*x*550.+n*19.,Color(c,alpha*(1.-x)*.63),1.7)
            emblem(mid-Vector2(0,37),33.,Color(GOLD,alpha),j.destination)
            text(art.title(j.destination),0,mid.y+48.,37,Color(PARCHMENT,alpha),2,size.x,HORIZONTAL_ALIGNMENT_CENTER)
    elif j.mode==j.ASCENT and j.manual_return:
        draw_rect(Rect2(Vector2.ZERO,size),Color(art.sigil(j.world),sin(j.elapsed*PI/j.RISE)*.094))

func _draw():
    if not s or not j:return
    targets.clear()
    panels.clear()
    s.hover_hint=""
    if s.native:
        if s.can_return() and s.main.atelier.stage.show_ui:
            var r=Rect2(179.,75.,173.,38.)
            shape(r,Color("0a1526ee"),GOLD if hover=="studio" else BRASS,6)
            emblem(r.position+Vector2(19.,19.),12.,GOLD,j.world)
            text("Nexus",r.position.x+43,r.get_center().y,17,PARCHMENT,1)
            keycap("F8",r.end-Vector2(29.,19.),39.,24.)
            hit("studio",r)
        return
    if s.paused:
        overlay_pause()
        if s.life>0.:capsule(s.status,52.,GOLD)
    elif not s.clean:
        if j.edit():
            location()
            corner()
            editor(false)
        elif s.quick_light:
            location()
            editor(true)
        elif j.exploring():
            navigation()
        if s.life>0.:capsule(s.status,52.,GOLD)
    transition()
