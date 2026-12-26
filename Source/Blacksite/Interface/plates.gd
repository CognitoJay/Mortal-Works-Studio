extends RefCounted
## Atlas-based hardware for the four workspaces. All layout points are measured
## in the design's native coordinates. Round shared edges exactly once for
## painting, picking, slider travel and projection into the 1600 x 900 canvas.
const RED=Color("ff2625")
const FIRE=Color("ff5140")
const SILVER=Color("d9d7d4")
const VOID=Color("080809")
const FRAME=Vector2(1600./1672.,900./941.)
var host
var k
var iron
var atlases:=[]
var art
var scale=FRAME
var mode=-1
func setup(h,root):
    host=h
    k=h.desk.ink
    iron=k.forge
    for key in ["Create","Body-Rig","Face-Rig","Motion"]:
        var bitmap=Image.load_from_file(root+"/Interface/Targets/"+key+".png")
        if not bitmap or bitmap.is_empty() or bitmap.get_size()!=Vector2i(1670 if key=="Create" else 1672,941):return false
        atlases.append(ImageTexture.create_from_image(bitmap))
    return true
func begin(which:int):
    mode=which
    art=atlases[mode]
    scale=Vector2(1600.,900.)/Vector2(art.get_size())
func point(x,y):
    return (Vector2(x,y)*scale).round()
func rect(x,y,w,l):
    var start=point(x,y)
    return Rect2(start,point(x+w,y+l)-start)
func blit(r,src,mask=Color.WHITE,sheet=null):
    if not r.has_area() or not src.has_area():return
    host.draw_texture_rect_region(art if sheet==null else sheet,r,src,mask,false,true)
func part(x,y,w,l,color=Color.WHITE):
    blit(rect(x,y,w,l),Rect2(x,y,w,l),color)
func bevel(points):
    # The header plates have angled ends against a live, moving 3D scene.
    var pos=PackedVector2Array()
    var uv=PackedVector2Array()
    for xy in points:
        pos.append(point(xy[0],xy[1]))
        uv.append(Vector2(xy[0],xy[1])/Vector2(art.get_size()))
    host.draw_polygon(pos,PackedColorArray([Color.WHITE]),uv,art)
func dark(x,y,w,l):
    host.draw_rect(rect(x,y,w,l),VOID)
func well(x,y,w,l):
    iron.texture(rect(x,y,w,l))
func edge(x,y,w,l,a,b,c,e):
    part(x,y,w,b)
    part(x,y+b,a,l-b-e)
    part(x+w-c,y+b,c,l-b-e)
    part(x,y+l-e,w,e)
func line(x,y,x2,y2,col=RED,width=1.):
    host.draw_line(point(x,y),point(x2,y2),col,width,true)
func text(v,x,y,size,w=0,align=0,col=RED,heavy=false):
    var p=point(x,y)
    k.studio_text(str(v),p.x,p.y,roundi(size*scale.y),col,roundf(w*scale.x),align,true,heavy)
func label(v,x,y,w,l,pt=20,col=RED,bold=false):
    k.center(v,rect(x,y,w,l),roundi(pt*scale.y),col,bold,2.)
func hot(r):return r.has_point(host.pos)
func hit(id,r,kind=""):
    if id=="" or not r.has_area():return
    if kind=="":host.targets.append([r,id])
    else:host.targets.append([r,id,kind])
func focus(r):
    if hot(r):
        iron.wire(iron.edge(r.grow(-2.),minf(9.,r.size.y*.19)),Color("ff9881d6"),1.2,true)
func touch(id,x,y,w,l,highlight=true):
    var r=rect(x,y,w,l)
    hit(id,r)
    if highlight:focus(r)
    return r
func fixed(id,x,y,w,l):
    var r=rect(x,y,w,l)
    hit(id,r)
    part(x,y,w,l,Color(1.23,1.23,1.23) if hot(r) else Color.WHITE)
    focus(r)
# A key carries its own hardware, label and pictogram. A changed selection
# redraws the bevel and ink. No live value is embedded in a key.
func key(id,title,x,y,w,l,state=false,lit=false,pt=20,icon=0):
    var r=rect(x,y,w,l)
    hit(id,r)
    if state==lit:
        part(x,y,w,l,Color(1.18,1.18,1.18) if hot(r) else Color.WHITE)
        focus(r)
    else:
        iron.button(r,state,hot(r),"key")
        var pad=0
        if icon>0:
            var symbol=Rect2(x+10,y+7,icon-12,l-14)
            if x<230 and mode!=0:
                var offset=23 if art==atlases[3] else 15
                symbol=Rect2(x+offset,y+6,45,l-12)
            var p=rect(symbol.position.x,symbol.position.y,symbol.size.x,symbol.size.y)
            var tint=Color8(229,107,173,233) if state else Color8(100,207,181,239)
            if lit and x<220 and art==atlases[1]:tint=Color8(215,160,211,234)
            blit(p,symbol,tint)
            pad=roundi((icon-4)*scale.x)
        k.center(title,Rect2(r.position+Vector2(pad,0),r.size-Vector2(pad,0)),pt,Color.BLACK if state else RED,state,4.)
func fresh(id,title,x,y,w,l,state,pt=19,style="key"):
    var r=rect(x,y,w,l)
    hit(id,r)
    iron.button(r,state,hot(r),style)
    k.center(title,r,pt,Color.BLACK if state else RED,state,4.)
# Slider bodies are sliced at their feet and grip. The post, knurled thumb
# and end caps keep their dimensions throughout the full live stroke.
func slide_skin(box,x,w,portion,hot_state=false):
    var l=box[0]
    var r=box[1]
    var y=box[2]
    var height=box[3]
    var mid=box[4]
    var thumb=box[5]
    var centre=clampi(roundi(x+clampf(portion,0.,1.)*w),l+thumb+1,r-thumb-1)
    if absf(centre-mid)<=1:centre=mid
    var cap=mini(8,mini(mid-thumb-l,r-mid-thumb))
    var cut0=l+cap
    var cut1=r-cap
    if cap>0:
        part(l,y,cap,height)
        part(cut1,y,cap,height)
    if centre-thumb>cut0:
        var src=Rect2(cut0,y,mid-thumb-cut0,height) if mid-thumb>cut0+4 else Rect2(mid+thumb+68,y,200,height)
        blit(rect(cut0,y,centre-thumb-cut0,height),src)
    if centre+thumb<cut1:
        blit(rect(centre+thumb,y,cut1-centre-thumb,height),Rect2(mid+thumb,y,cut1-mid-thumb,height))
    var grip=rect(centre-thumb,y,thumb*2,height)
    blit(grip,Rect2(mid-thumb,y,thumb*2,height),Color(1.24,1.24,1.24) if hot_state else Color.WHITE)
    if hot_state:iron.wire(iron.edge(grip.grow(-1.5),4.),Color("ffd5c590"),1.2,true)
func pin(id,x,y,w,height,portion,hover=false,hardware=[]):
    var r=rect(x,y-height*.5,w,height)
    hit(id,r,"sliding")
    if hardware:slide_skin(hardware,x,w,portion,hover or hot(r))
    else:iron.rail(r.position.x,roundf(r.get_center().y),r.size.x,clampf(portion,0.,1.),hover or hot(r))
    return r
func nav():
    var tabs=[[390,160],[550,164],[714,162],[876,161],[1037,178]]
    if mode==0:tabs=[[370,177],[547,164],[711,159],[870,162],[1032,181]]
    if mode==2:tabs=[[390,164],[554,157],[711,166],[877,161],[1038,174]]
    if mode==3:tabs=[[389,172],[561,156],[717,162],[879,161],[1040,174]]
    var first=tabs[0][0]
    var last=tabs.back()[0]+tabs.back()[1]
    part(0,0,first,61)
    hit("mw/library",rect(0,0,205,59))
    for i in 5:
        var x=tabs[i][0]
        var w=tabs[i][1]
        part(x,0,w,61)
        touch("mw/mode"+str(i),x+2,2,w-4,51)
    part(last,0,1250-last,61)
    for button in [["library",1250,64],["save",1314,68],["options",1434,70],["export",1504,art.get_width()-1504]]:
        part(button[1],0,button[2],61)
        touch("mw/"+button[0],button[1],4,button[2],50)
    var r=rect(1382,4,52,50)
    hit("mw/mute",r)
    part(1382,0,52,61)
    if host.desk.rig_menu.muted if host.desk.rig_menu.has_voice() else host.desk.audio.muted:
        host.draw_rect(r.grow(-5.),Color("08080aeb"))
        line(1393,20,1422,40,SILVER,2.)
        line(1393,40,1422,20,SILVER,2.)
    focus(r)
