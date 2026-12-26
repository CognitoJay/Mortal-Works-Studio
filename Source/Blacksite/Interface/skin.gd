extends "../Code/hud.gd"
## The size roles use one face. Keep hit tests in the original controller.
const WHITE=Color("f4f4f2")
const CHARCOAL=Color("0d1116")
const BONE=Color("ffeac0")
const PAGES=["Form","Style","Light","Worlds"]
var kit
var ironwork
var logo
var iron
var static_gradients:={}
var audit_text:=[]
var audit_fit:=[]
var audit_on:=false
var image_ok:=false
var accent:=BONE
var main_ink:=WHITE
var dim:=WHITE
var divider:=BRASS
var invert:=WHITE
var chosen_title:=""
var body_index:=0
var sizes_seen:={}
var text_bounds:=[]
func read_png(path:String):
    var im=Image.load_from_file(s.home+"/Interface/"+path)
    if not im or im.is_empty():return null
    if not path.contains("Concepts/"):im.generate_mipmaps()
    return ImageTexture.create_from_image(im)

func bind(controller):
    s=controller
    j=s.j
    art=s.bank.worlds
    mouse_filter=Control.MOUSE_FILTER_IGNORE
    set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    kit=load(s.home+"/Interface/lettering.gd").new()
    if not kit.open(s.home):
        push_error("Could not start the type system")
        return
    regular=kit.face
    strong=kit.face
    serif=kit.face
    sm_caps=kit.face
    logo=read_png("Brand/Mortal-Works.png")
    iron=read_png("Concepts/Blacksite.png")
    ironwork=load(s.home+"/Interface/ironwork.gd").new()
    ironwork.bind(self,iron,logo,kit.face)
    image_ok=logo!=null and iron!=null
    if not image_ok:push_error("Missing design texture")
    set_process(false)
    queue_redraw()

func theme_start():
    accent=ironwork.FIRE
    main_ink=ironwork.PAPER
    dim=ironwork.DIM
    divider=ironwork.EDGE
    invert=ironwork.HOT
    body_index=0 if s.avatar.rig.female else 1
    chosen_title=["Elara","Cael"][body_index]
func font(_kind:int):return kit.face
func extent(st,pt:int,face:int)->float:
    var k=str(face,"|",pt,"|",st)
    if not sizes_seen.has(k):
        if sizes_seen.size()>1400:sizes_seen.clear()
        sizes_seen[k]=kit.face.get_string_size(str(st),HORIZONTAL_ALIGNMENT_LEFT,-1,pt).x
    return sizes_seen[k]

func label(st,x:float,y:float,pt:int,tint:Color,face:int=0,w:float=-1.,align:int=0,sh:=false):
    var value=str(st)
    if value.is_empty():return
    if pt<=16:pt+=2
    elif pt<=22:pt+=1
    if tint==Color.BLACK:sh=false
    elif tint!=dim and tint!=accent and tint!=invert:
        tint=Color(ironwork.INK if pt>23 else ironwork.PAPER,tint.a)
    sh=(sh or tint==invert or pt>=22) and tint!=Color.BLACK
    var f=kit.face
    var pixels=pt
    var measure:float=extent(value,pixels,face)
    if w>0.:
        while measure>w-.6 and pixels>11:
            pixels-=1
            measure=extent(value,pixels,face)
    var xx=x
    if w>0. and align==1:xx+=(w-measure)*.5
    if w>0. and align==2:xx+=(w-measure)
    var base=Vector2(roundf(xx),roundf(y+pixels*.344))
    if sh:
        draw_string_outline(f,base,value,0,-1.,pixels,3 if pixels>=24 else 2,Color("100502dc",.86*tint.a))
        draw_string(f,base+Vector2(0,1.5),value,0,-1.,pixels,Color("0b0301ed",.93*tint.a))
    draw_string(f,base,value,0,-1.,pixels,tint)
    if audit_on:
        if measure>w+.9 and w>0.:audit_fit.append([value,w,measure,pixels])
        if xx<-.5 or xx+measure>size.x+.5 or base.y>size.y+.5 or base.y-pixels*.73<-.5:
            audit_fit.append([value,"bleed",xx,measure,base.y])
        audit_text.append(value)
        text_bounds.append([value,Rect2(xx+1.,base.y-pixels*.706,measure-2.,pixels*.76)])

func text(st,x:float,y:float,pt:int=17,tint:Color=PARCHMENT,kind:int=0,w:float=-1.,align:int=0,shadow:=false):
    label(st,x,y,pt,tint,kind,w,align,shadow)

func stamp(st,r:Rect2,pt:int,col:Color,face:=1,sh:=false,margin:=8.):
    label(st,r.position.x+margin,r.get_center().y,pt,col,face,r.size.x-margin*2.,1,sh)

func brand_icon(r:Rect2):
    ironwork.badge(r)
func gradient(r:Rect2,a:Color,b:Color,vertical:=false):
    var k=str(a.to_rgba32(),".",b.to_rgba32(),".",vertical)
    if not static_gradients.has(k):
        var tex=GradientTexture2D.new()
        var g=Gradient.new()
        g.colors=PackedColorArray([a,b])
        tex.gradient=g
        tex.width=4 if vertical else 128
        tex.height=128 if vertical else 4
        tex.fill_to=Vector2(0,1) if vertical else Vector2(1,0)
        tex.fill_from=Vector2.ZERO
        static_gradients[k]=tex
    draw_texture_rect(static_gradients[k],r,false)
func symbol(key:String,c:Vector2,col:Color,sz:=1.):
    var pts:=[]
    match key:
        "Form","form":
            ring(c+Vector2(0,-6)*sz,4.7*sz,col,1.7*sz)
            pts=[[-10,10],[-9,4],[-3,1],[3,1],[9,4],[10,10],[-10,10]]
        "Style","style":
            pts=[[-10,-6],[-4,-10],[0,-6],[4,-10],[10,-6],[13,-1],[8,2],[6,0],[7,10],[-7,10],[-6,0],[-8,2],[-13,-1],[-10,-6]]
        "Light","light":
            ring(c,5.6*sz,col,1.63*sz)
            for i in 8:
                var a=Vector2.from_angle(i*PI/4.)
                draw_line(c+sz*a*8.1,c+sz*a*12.,col,1.8*sz,true)
        "Worlds","worlds":
            ring(c,9.*sz,col,1.74*sz)
            var arc=PackedVector2Array()
            for n in 43:
                var p=Vector2.from_angle(TAU*n/42.)
                arc.append(c+Vector2(p.x*14,p.y*3.8).rotated(-.56)*sz)
            draw_polyline(arc,col,1.36*sz,true)
            draw_circle(c+Vector2(11,-7)*sz,sz*2.2,col)
        "next":pts=[[-4,-6],[3,0],[-4,6]]
        "x":
            draw_line(c-Vector2(7,-7)*sz,c+Vector2(7,-7)*sz,col,sz*1.8,true)
            pts=[[-7,-7],[7,7]]
        "walk":
            draw_circle(c+Vector2(2,-9)*sz,2.65*sz,col)
            draw_line(c+Vector2(-3,0)*sz,c+Vector2(-9,10)*sz,col,2.*sz,true)
            pts=[[-9,1],[-5,-4],[0,-4],[-2,1],[4,4],[6,10]]
            draw_polyline(PackedVector2Array([c+Vector2(0,-4)*sz,c+Vector2(4,0)*sz,c+Vector2(10,0)*sz]),col,2*sz,true)
        "menu":
            for n in 3:
                var q=c+Vector2(0,n*6-6)*sz
                draw_line(q-Vector2(10,0)*sz,q+Vector2(10,0)*sz,col,1.6*sz,true)
                draw_rect(Rect2(q+Vector2(2 if n==1 else -7,-2.3)*sz,Vector2(5,4.6)*sz),col)
        "fill":
            for k in 4:
                var u=Vector2.from_angle(k*PI*.5)
                var v=u.orthogonal()
                draw_polyline(PackedVector2Array([c+sz*(u*4+v*9),c+sz*(u*9+v*9),c+sz*(u*9+v*4)]),col,1.84*sz,true)
        "play":pts=[[-6,-9],[9,0],[-6,9],[-6,-9]]
        _:
            icon(key,c,col)
            return
    if not pts.is_empty():
        var p=PackedVector2Array()
        for t in pts:p.append(c+Vector2(t[0],t[1])*sz)
        draw_polyline(p,col,1.6*sz,true)
func hot(id:String)->bool:return id==down or id==hover

func highlight(id:String,title:String,r:Rect2,on:=false,force:=false,pt:=16,face:=1):
    var h=hot(id)
    var main=on or force
    var fg=Color.BLACK if main else main_ink
    ironwork.button(r,main,h,"key",down==id)
    if not title.is_empty():stamp(title,r,pt,fg,face,false,6.)
    hit(id,r)
func tool_icon(key:String,x:float,y:float,tooltip:String,col:=Color("c5c4c4")):
    var r=Rect2(x,y,38.,39.)
    var ready=not ((key=="redo" and s.main.future.is_empty()) or (key=="undo" and s.main.past.is_empty()))
    if ready:
        hit(key,r)
        if hot(key):
            ironwork.button(r,false,true)
            s.hover_hint=tooltip
    icon(key,r.get_center(),accent if ready and hot(key) else Color(col,1. if ready else .41))
func strip(x:float,y:float,col:=WHITE):
    for n in 3:tool_icon(["undo","redo","save"][n],x+n*42,y,["Undo","Redo","Save session"][n],col)
func tools(x:float,y:float):
    var r=Rect2(x,y,178.,45.)
    ironwork.panel(r,6.,.92)
    for i in 4:tool_icon(["camera","shot","clean","pause"][i],x+6+i*43.,y+3,["Reset camera","Take photo","Hide interface","Options"][i])
