extends RefCounted
## A single set of machined controls for the Nexus, desk and director.
## The concept supplies only undecorated hardware strips, corners and fittings.
## All text, states, photos, rail travel and hit rectangles are drawn live.
const TOP=Color("dad6d2")
const EDGE=Color("676567")
const DARK=Color("111113")
const PAPER=Color("ff2929")
const DIM=Color("e9413d")
const FIRE=Color("ff302f")
const INK=Color("ff2124")
const STEEL=Color("c7c5c3")
const HOT=Color("ff5244")
const BLACK=Color.BLACK
const SHADOW=Color("080809")
const FRAME=Vector2(1600./1672.,900./941.)
const BEZEL=Rect2(27,480,202,44)
const TAB=Rect2(551,2,163,50)
const SELECT=Rect2(1319,87,114,44)
const POWER=Rect2(1040,1,170,53)
const BUTTON=Rect2(1436,88,106,43)
const CLIP=Rect2(1317,223,330,43)
const WIDE=Rect2(27,529,203,42)
var h
var metal
var head
var grain
var active_ink:=[]
var check_states:=false
func bind(host,plate,crest,_font):
    h=host
    metal=plate
    head=crest
    # Fine tile at native density. It stays sharp on arbitrarily tall panels.
    var map=Image.create_empty(160,160,false,Image.FORMAT_RGB8)
    var random=RandomNumberGenerator.new()
    random.seed=1672941
    for y in 160:
        for x in 160:
            var v=21+roundi(random.randfn(0.,2.35)+1.43*sin((x+y)*PI/4.))
            map.set_pixel(x,y,Color8(v,v,v+1))
    grain=ImageTexture.create_from_image(map)
func box(x,y,w,height):
    var p=(Vector2(x,y)*FRAME).round()
    return Rect2(p,(Vector2(x+w,y+height)*FRAME).round()-p)
func piece(area:Rect2,src:Rect2,c:=Color.WHITE):
    if area.size.x<=0. or area.size.y<=0.:return
    h.draw_texture_rect_region(metal,area,src,c,false,true)
func art(x,y,w,height):
    piece(box(x,y,w,height),Rect2(x,y,w,height))
func wire(pts,col,w=1.,closed=false):
    var p=PackedVector2Array(pts)
    if closed:p.append(p[0])
    h.draw_polyline(p,col,w,true)
func edge(r:Rect2,d:float)->PackedVector2Array:
    var cut=minf(d,minf(r.size.x,r.size.y)*.4)
    var p=r.position
    var e=r.end
    return PackedVector2Array([p+Vector2(cut,0),Vector2(e.x,p.y),e-Vector2(0,cut),e-Vector2(cut,0),Vector2(p.x,e.y),p+Vector2(0,cut)])
func texture(r:Rect2,alpha:=1.):
    h.draw_texture_rect(grain,r,true,Color(1.,1.,1.,alpha))
func icon_play(r:Rect2,running:bool):
    var q=r.get_center()
    if running:
        for sign1 in [-1,1]:h.draw_rect(Rect2(q+Vector2(sign1*5.-2.4,-9.),Vector2(5.,18.)),Color.BLACK)
    else:
        h.draw_colored_polygon(PackedVector2Array([q+Vector2(-6.,-9.),q+Vector2(9.,0.),q+Vector2(-6.,9.)]),Color.BLACK)
func panel(r:Rect2,d:=7.,opacity:=1.,heat:=false):
    if r.size.x<11. or r.size.y<9.:return
    var p=edge(r,d)
    h.draw_colored_polygon(edge(Rect2(r.position+Vector2.DOWN*3.,r.size),d),Color(0.,0.,0.,opacity*.67))
    h.draw_colored_polygon(p,Color(DARK,opacity))
    if opacity>.95 and r.size.y>=65.:
        texture(r.grow(-d*.5),opacity)
    wire(p,Color(Color("09090a"),opacity),2.4,true)
    wire(edge(r.grow(-1.7),d),Color(EDGE,opacity),1.6,true)
    wire(edge(r.grow(-3.5),d),Color(Color("2f2f31"),opacity),2.,true)
    var x=r.position.x
    var y=r.position.y
    var e=r.end
    var l=minf(48.,r.size.x*.24)
    wire([Vector2(x+1,y+d+3),Vector2(x+1,y+d),Vector2(x+d+1,y+1),Vector2(x+l,y+1)],Color(TOP,opacity*.86),1.3)
    wire([Vector2(e.x-l,e.y-1),Vector2(e.x-d-1,e.y-1),Vector2(e.x-1,e.y-d),Vector2(e.x-1,e.y-d-4)],Color(STEEL,opacity*.6),1.35)
    if heat and r.size.x>100. and r.size.y>120.:
        piece(Rect2(x+9.,y+7.,15,15),Rect2(1307,69,15,15))
        piece(Rect2(e.x-23.,e.y-22.,15,15),Rect2(1299,675,16,16))
        piece(Rect2(x+30.,e.y-12.,58.,9.),Rect2(1397,683,77,11))
func strip(r:Rect2,s:Rect2,left:float,right:float,mid:float,c:=Color.WHITE):
    # Three vertical runs, each sampled away from any printed characters.
    var z=minf(r.size.y/s.size.y,r.size.x/(left+right+3.))
    var l=roundf(left*z)
    var b=roundf(right*z)
    var t=r.position
    var a=r.size.y
    piece(Rect2(t,Vector2(l,a)),Rect2(s.position,Vector2(left,s.size.y)),c)
    piece(Rect2(t.x+l,t.y,r.size.x-l-b,a),Rect2(mid,s.position.y,6.,s.size.y),c)
    piece(Rect2(r.end.x-b,t.y,b,a),Rect2(s.end.x-right,s.position.y,right,s.size.y),c)
func live_face(r:Rect2,hovered:=false,down:=false):
    # A luminous enamel face between a black cut and a red rim. The two
    # darker bands are kept outside the type. All labels use solid black.
    var d=clampf(roundf(r.size.y*.211),3.,12.)
    var a=r.grow(-clampf(r.size.y*.143,2.,6.))
    var p=edge(a,d)
    var red=Color("ff4439") if hovered else Color("ed2c26")
    if down:red=Color("eb2825")
    var top=a.position.y
    var b=a.end.y
    var u=a.position.x
    var v=a.end.x
    var height=a.size.y
    var z=minf(height*.23,7.)
    var rim=minf(1.55,height*.057)
    h.draw_colored_polygon(p,red)
    h.draw_polygon(PackedVector2Array([p[0],p[1],Vector2(v,top+z),Vector2(maxf(u,u+d-z),top+z)]),
        PackedColorArray([Color("8f030a"),Color("980309"),red,red]))
    h.draw_polygon(PackedVector2Array([Vector2(u,b-z),Vector2(minf(v,v-d+z),b-z),p[3],p[4]]),
        PackedColorArray([red,red,Color("b40b0d"),Color("b80c11")]))
    # A specular reflection along the milled top edge and red LED underglow.
    var trim=edge(a.grow(rim),d+1.)
    wire(trim,Color("ff130e68"),4.,true)
    wire(trim,Color("ff5143"),1.05,true)
    wire(p,Color("960807cc"),1.35,true)
    wire([p[5]+Vector2(-rim,0.),p[0]-Vector2(0.,rim),p[1]+Vector2(rim,-rim)],Color("ffb197df"),1.14)
    var glow_y=b+rim+1.
    var len1=a.size.x-d
    for i in [5.,3.,1.]:
        h.draw_line(Vector2(u+1,glow_y),Vector2(v-d+1.,glow_y),Color("ff02022c") if i>1. else Color("ff7462"),i,true)
    h.draw_line(Vector2(u+len1*.23,glow_y),Vector2(u+len1*.83,glow_y),Color("ffe6c8"),.72,true)
    if check_states:active_ink.append(a)
func tray(r:Rect2,over:=false):
    # Cards use a fixed bevel whatever their width or height.
    var cut=clampf(r.size.y*.119,6.,15.)
    var p=edge(r,cut)
    h.draw_colored_polygon(p,Color("1c1c1d"))
    wire(p,Color("050505"),3.2,true)
    wire(edge(r.grow(-2.),cut-.3),Color("ea3b35") if over else Color("545457"),1.1,true)
    wire([p[5]+Vector2(1,0),p[0]+Vector2(1,1),p[1]+Vector2(-1,1)],Color("929092"),1.3)
    wire([p[2]-Vector2(1,1),p[3]-Vector2(1,1),p[4]-Vector2(-1,1)],Color("454447"),1.5)
    if r.size.x>85. and r.size.y>56.:
        h.draw_line(p[0]+Vector2(2,3),p[1]+Vector2(-3,3),Color("323235"),2.)
func button(r:Rect2,active:=false,hovered:=false,kind:="key",down:=false):
    if r.size.x<9. or r.size.y<8.:return
    var c=Color(1.32,1.32,1.32) if hovered else Color.WHITE
    if active:
        if kind=="nav":strip(r,POWER,33.,34.,1071.)
        else:strip(r,SELECT,32.,21.,1347.)
        live_face(r,hovered,down)
    else:
        match kind:
            "nav":strip(r,TAB,28.,27.,577.,c)
            "tab":strip(r,BUTTON,21.,17.,1453.,c)
            "clip":strip(r,CLIP,49.,47.,1371.,c)
            "bolt":strip(r,BEZEL,34.,33.,69.,c)
            _:strip(r,WIDE,25.,25.,52.,c)
        if hovered:
            var q=edge(r.grow(-2.5),minf(r.size.y*.23,10.))
            wire(q,Color("ff4546c0"),1.,true)
func rivet(c:Vector2,r:float,_tint:Color):
    piece(Rect2(c-Vector2.ONE*r,Vector2.ONE*r*2.),Rect2(1306,69,16,16))
func rail(x:float,y:float,w:float,portion:float,active:bool):
    var cx=roundf(x+clampf(portion,0.,1.)*w)
    var cy=roundf(y)
    var f=clampf(w/293.,.68,1.)
    var height=roundf(25.*f)
    var p=roundf(cy-height*.34)
    var left=x-16.*f
    var right=x+w+16.*f
    # Only the two empty ends and the empty channel of the original slider.
    piece(Rect2(left,p,x-left,height),Rect2(1329,351,16,25))
    piece(Rect2(x,p,w,height),Rect2(1590,351,8,25))
    for ix in range(1,13):
        var line_x=roundf(x+ix*w/13.)
        h.draw_rect(Rect2(line_x,cy+7.*f,1.,(5. if ix%2 else 3.)*f),Color("999391"))
    piece(Rect2(x+w,p,right-x-w,height),Rect2(1623,351,16,25))
    var g=minf(85.*f,cx-x)
    var a=minf(85.*f,x+w-cx)
    if g>0.:piece(Rect2(cx-g,cy-3.,g,8.),Rect2(1427.-g,356,g,8))
    if a>0.:piece(Rect2(cx,cy-3.,a,8.),Rect2(1469,356,a,8))
    var span=roundf((45. if active else 40.)*f)
    var tall=roundf(span*.525)
    piece(Rect2(cx-span*.5,cy-tall*.5,span,tall),Rect2(1427,348,41,22))
    if active:wire(edge(Rect2(cx-span*.5,cy-tall*.5,span,tall),4.),Color("ffdfbbaa"),.9,true)
# The inner setting follows the supplied head silhouette. Its angular facets
# have a narrower chin, narrower crown and wider temples than a regular shield.
func setting(r:Rect2,full:=false):
    var outline=[[.365,.021],[.635,.021],[.78,.073],[.892,.18],[.923,.32],[.923,.515],[.812,.645],[.791,.737],[.596,.895],[.516,.949],[.411,.92],[.169,.736],[.16,.617],[.086,.537],[.08,.329],[.118,.206],[.214,.093]]
    var outer=PackedVector2Array()
    var inner=PackedVector2Array()
    var center=r.get_center()
    for v in outline:
        var a=r.position+Vector2(v[0],v[1])*r.size
        inner.append(a)
        outer.append(a+((a-center).normalized())*r.size.y*(.063 if full else .024))
    h.draw_colored_polygon(outer,Color("090707"))
    if full:
        wire(outer,Color("24130b"),4.,true)
        wire(outer,Color("dc954f"),1.35,true)
    for i in outer.size():
        var j=(i+1)%outer.size()
        var face=Color(["bf813c","904f19","ac6227","613e24","41200b","59311b","3d200b","9b5d25","f3b963","78431b","76421e","472411","632e13","a5693c","c88847","f4bf7c","925022"][i])
        h.draw_colored_polygon(PackedVector2Array([outer[i],outer[j],inner[j],inner[i]]),face)
    if r.size.y>=72.:wire(inner,Color("40220d"),1.12,true)
    h.draw_texture_rect(head,r,false)
func badge(r:Rect2):
    var hgt=minf(r.size.y,r.size.x*1.15)*.94
    var v=Vector2(hgt*5./6.,hgt)
    setting(Rect2(r.get_center()-v*.5,v),true)

# The side rails use the same steel and fasteners as the Director. Edge
# thickness is independent of panel aspect ratio so narrow toolboxes stay sharp.
func housing(r:Rect2):
    var x=r.position.x
    var y=r.position.y
    var w=r.size.x
    var end=r.end
    if w>620. and r.size.y<155.:
        var th=15. if r.size.y>93. else 10.
        piece(Rect2(x,y,w,8.),Rect2(0,702,1672,9))
        piece(Rect2(x,end.y-th,w,th),Rect2(0,904,1672,37))
        piece(Rect2(x,y+8.,13.,r.size.y-8.-th),Rect2(0,760,21,142))
        piece(Rect2(end.x-13.,y+8.,13.,r.size.y-8.-th),Rect2(1649,760,23,142))
        return
    if r.size.y<300. or w<120.:return
    var narrow=w<230.
    var left=9. if narrow else 13.
    var right=8. if narrow else 11.
    var top=14. if narrow else 17.
    var bottom=14. if narrow else 18.
    var th=r.size.y-top-bottom
    var tx=end.x-right
    var ty=y+top
    if narrow:
        piece(Rect2(x,y,w,top),Rect2(0,61,247,27))
        piece(Rect2(x,ty,left,th),Rect2(1,91,15,560))
        piece(Rect2(tx,ty,right,th),Rect2(236,91,13,560))
        piece(Rect2(x,end.y-bottom,w,bottom),Rect2(0,671,249,29))
    else:
        piece(Rect2(x,y,w,top),Rect2(1291,60,381,26))
        piece(Rect2(x,ty,left,th),Rect2(1291,97,16,556))
        piece(Rect2(tx,ty,right,th),Rect2(1660,97,12,556))
        piece(Rect2(x,end.y-bottom,w,bottom),Rect2(1291,675,381,26))
func vent_strip(r:Rect2):
    var x=r.position.x
    var y=r.position.y
    var w=r.size.x
    var end=r.end
    piece(Rect2(x,y,w,11.),Rect2(1309,139,351,15))
    piece(Rect2(x,y+11.,21.,r.size.y-18.),Rect2(1309,154,22,36))
    piece(Rect2(x+21.,y+11.,w-175.,r.size.y-18.),Rect2(1330,155,5,34))
    piece(Rect2(end.x-154.,y+11.,154.,r.size.y-18.),Rect2(1458,155,201,34))
    piece(Rect2(x,end.y-7.,w,7.),Rect2(1309,190,351,9))
