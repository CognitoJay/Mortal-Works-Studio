extends "skin.gd"
func chart(id:String,st:String,val:float,lo:float,hi:float,r:Rect2,suffix:=""):
    var h=hot(id)
    var y=r.position.y
    var start=r.position.x
    var right=r.end.x
    var width_r=r.size.x
    var level=inverse_lerp(lo,hi,val)
    var t=roundi(val)
    var value=str(t)+suffix
    var pt=16 if r.size.y<55 else 18
    var slid=Rect2(start+5.,r.end.y-23,width_r-10,22.)
    var centre=slid.get_center()
    label(st,start,y+11.,pt,main_ink,0,width_r-64.)
    label(value,right-70.,y+11.,pt+1,accent,3,70.,2)
    ironwork.rail(slid.position.x,centre.y,slid.size.x,level,h)
    hit(id,slid,"slide",lo,hi)

func small_head(title:String,x:float,y:float,w:float=228.):
    label(title.to_upper(),x,y,14,accent,6,w)
func restore_box(x:float,y:float):
    var r=Rect2(x-77,y-15,77,30)
    label("Reset",x-77,y,14,accent if hot("resetbody") else dim,1,77,2)
    hit("resetbody",r)

func choices(id:String,items:Array,x:float,y:float,w:float,h:float,cols:int,selected:int,order:=[],gap:=7.):
    var cell=(w-(cols-1)*gap)/cols
    var count=items.size()
    for n in count:
        var k=order[n] if not order.is_empty() else n
        var title=items[n]
        var chosen=selected==k
        if id=="cloth" and k==2 and body_index==1:
            title="Training"
            chosen=s.main.actor._outfit==5
        var r=Rect2(x+(cell+gap)*(n%cols),y+(h+gap)*floorf(n/cols),cell,h)
        highlight(id+str(k),title,r,chosen,false,16 if cell<134 else 18,1)

func build_form(x:float,y:float,w:float,h:float):
    var state=s.main.state
    var k=h/505.
    small_head("Base model",x,y)
    choices("hero",["Elara","Cael"],x,y+17*k,w,43*k,2,body_index)
    small_head("Ancestry",x,y+90*k)
    choices("race",RACE,x,y+107*k,w,41*k,4,state.race)
    small_head("Proportions",x,y+181*k)
    restore_box(x+w,y+181*k)
    for i in 6:
        chart("body"+str(i),BODY[i],state.body[i],1,100,Rect2(x,y+(202.+50.*i)*k,w,46*k))

func dyes(x:float,y:float,w:float):
    var hue=s.main.state.hair_hsv
    var cur=Color.from_hsv(hue[0]/360.,hue[1]/100.,hue[2]/100.)
    small_head("Hair colour",x,y,w-96.)
    label("#"+cur.to_html(false).to_upper(),x+w-100.,y,14,dim,3,100.,2)
    var d=minf(w/8.-6.,40.)
    for i in DYES.size():
        var a=Color(DYES[i])
        var key="dye"+str(i)
        var sel=absf(cur.r-a.r)+absf(cur.g-a.g)+absf(cur.b-a.b)<.03
        var r=Rect2(x+i*(w-d)/7.,y+20,d,d)
        var col=accent if hot(key) or sel else divider
        draw_circle(r.get_center(),d*.431,a)
        ring(r.get_center(),d*.431,divider)
        ring(r.get_center(),d*.51,col,2. if sel else 1.)
        if sel:stamp("✓",r,17,WHITE if a.get_luminance()<.46 else CHARCOAL,1)
        hit(key,r.grow(2))
func build_style(x:float,y:float,w:float,h:float):
    var state=s.main.state
    var k=h/506.
    small_head("Outfit",x,y)
    choices("cloth",STYLE,x,y+21*k,w,56*k,2,state.outfit,STOCK)
    small_head("Hairstyle",x,y+178*k)
    choices("hair",HAIR,x,y+199*k,w,47*k,3,state.hair)
    dyes(x,y+338*k,w)
    var r=Rect2(x,y+434.*k,w,58.*k)
    highlight("studio","",r)
    symbol("Style",r.position+Vector2(27,r.size.y*.5),main_ink,1.)
    label("Full wardrobe in Studio",r.position.x+54,r.get_center().y,17,main_ink,1,w-91)
    symbol("next",r.end-Vector2(21,r.size.y*.5),main_ink)

func lamp_button(x:float,y:float,w:=138.):
    var on=s.lighting.enabled[j.world]
    var r=Rect2(x-w,y-16.,w,32.)
    label("Dais lights",x-w,y,15,main_ink,1,w-54.,2)
    var track=Rect2(x-43,y-10.,43.,20.)
    ironwork.button(track,on,hot("dais"))
    ironwork.rivet(Vector2(x-11 if on else x-32,y),7.1,ironwork.STEEL)
    hit("dais",r)
func polar_dial(r:Rect2):
    var c=r.get_center()
    var rad=minf(r.size.y,r.size.x)*.43
    draw_circle(c,rad+5.,Color("0a0706d9"))
    ring(c,rad,divider,1.3)
    ring(c,rad*.663,Color(divider,.52))
    var a=deg_to_rad(s.lighting.val(1))
    var pos=Vector2(sin(a),cos(a))
    for n in 36:
        var v=Vector2.from_angle(n/36.*TAU)
        draw_line(c+v*rad*(.83 if n%9==0 else .904),c+v*rad,dim if n%3==0 else divider,1.35,true)
    var tgt=c+pos*(rad*.74)
    draw_line(c,tgt,accent,1.6,true)
    draw_circle(c,6.,main_ink)
    draw_circle(tgt,12.,Color(accent,.22))
    draw_circle(tgt,8.1,accent)
    star(tgt,5.,invert)
    hit("light1dial",r,"dial")
func lamp_slider(ix:int,r:Rect2):
    var l=s.lighting
    var lim=l.BOUNDS[ix]
    var st=l.LABELS[ix]
    chart("light"+str(ix),st,l.val(ix),lim[0],lim[1],r,"°" if ix in [1,2] else "" if ix==5 else "%")
func lamp_links(x:float,y:float,w:float,h:=39.):
    var active=s.lighting.lock_camera
    highlight("lock","Follow camera" if active else "Fixed in world",Rect2(x,y,(w-9)*.478,h),active,false,15)
    highlight("link","Copy to all worlds",Rect2(x+(w-9)*.478+9,y,(w-9)*.522,h),false,false,15)
func build_lamp(x:float,y:float,w:float,h:float):
    var l=s.lighting
    var k=h/503.
    small_head("Presets",x,y)
    lamp_button(x+w,y)
    choices("preset",l.CAPTION,x,y+18*k,w,38*k,4,-1,[],5.)
    var d=122.*k
    polar_dial(Rect2(x,y+70*k,d,d))
    for n in 2:lamp_slider(n+1,Rect2(x+d+18.,y+(77.+n*58)*k,w-d-18.,48.*k))
    rule(x,y+204*k,x+w,y+204*k,Color(divider,.78))
    for i in 4:lamp_slider([0,3,4,5][i],Rect2(x,y+(220+i*52)*k,w,46*k))
    lamp_links(x,y+437*k,w,39*k)
    label("Saved separately for each world",x,y+496*k,14,dim,0,w,1)

func vista(id:int,r:Rect2):
    var k="aim"+str(id)
    var picked=s.follow_target==id
    var target=j.target_world(j.world,id)
    var tex=s.bank.skies[target]
    var native_size=tex.get_size()
    var ratio=r.size.x/r.size.y
    var part=Vector2(minf(native_size.x,native_size.y*ratio),minf(native_size.y,native_size.x/ratio))
    draw_texture_rect_region(tex,r,Rect2((native_size-part)*.5,part))
    gradient(r,Color("13080212"),Color("070303fc"),true)
    var glow=art.gate_light(target)
    draw_rect(r,accent if picked or hot(k) else Color("bc8a504e"),false,2.5 if picked or hot(k) else 1.)
    var plate=Rect2(r.position+Vector2(6.,6.),Vector2(65.,22.))
    shape(plate,Color("0d0804e8"),Color.TRANSPARENT,1)
    label("%05.1f°"%rad_to_deg(j.angle(id)),plate.position.x+5.,plate.get_center().y,13,glow,3,55.,1)
    if picked:label("✓",r.end.x-32,r.position.y+20.,20,WHITE,1,24,1,true)
    label(art.title(target),r.position.x+9.,r.end.y-19.,16,WHITE,1,r.size.x-18.,0,true)
    hit(k,r)
func build_worlds(x:float,y:float,w:float,h:float):
    small_head("Align with an arch",x,y,w)
    label("Choose a view, then explore to walk through.",x,y+29,16,dim,0,w)
    var ww=(w-11)*.5
    var hh=(h-110-30)*.25
    for i in 8:vista(i,Rect2(x+(ww+11)*(i%2),y+58+floorf(i*.5)*(hh+10.),ww,hh))
    highlight("gates","Hide arches" if j.requested_gates else "Raise arches",Rect2(x,y+h-38.,w,38.),j.requested_gates)
func build_fields(tab:int,x:float,y:float,w:float,h:float):
    match tab:
        0:build_form(x,y,w,h)
        1:build_style(x,y,w,h)
        2:build_lamp(x,y,w,h)
        3:build_worlds(x,y,w,h)
func black_toast(tt:String,x:float,y:float,w:float,h:=43.):
    var r=Rect2(x,y,w,h)
    ironwork.panel(r,5.,.94)
    label(tt,x+3,y+h*.5,15,Color("ececec"),1,w-6.,1)
func gate_control(x:float,y:float,w:float,h:float):
    var r=Rect2(x,y,w,h)
    var fg=main_ink
    var c=ironwork.TOP
    var enabled=j.requested_gates
    ironwork.panel(r,6.,.945)
    if hot("gates"):ironwork.button(r,false,true)
    symbol("gates",Vector2(x+23,r.get_center().y),c)
    label("Hide arches" if enabled else "Show arches",x+43,r.get_center().y,16,fg,1,w-85.)
    stamp("Q",Rect2(r.end.x-37.,y,32,h),15,c,3)
    hit("gates",r)
func hover_label():
    if not s.hover_hint.is_empty():
        var rect_width=extent(s.hover_hint,15,1)+32.
        var yy=pointer.y-53. if pointer.y>70 else pointer.y+34.
        black_toast(s.hover_hint,clampf(pointer.x-rect_width*.5,10.,size.x-rect_width-10.),yy,rect_width,34.)
func command_ends(x:float,y:float,w:float,h:float,quick:bool):
    if quick:
        highlight("light","Back to exploration",Rect2(x,y,w,h),true,true,19)
        return
    var right_start=x+w*.42+9
    highlight("studio","Studio",Rect2(x,y,w*.42,h),false,false,18,1)
    var r=Rect2(right_start,y,w*.58-9,h)
    highlight("leave","",r,true,true)
    label("Explore",r.position.x+8,r.get_center().y,21,Color.BLACK,2,r.size.x-48,1)
    symbol("next",Vector2(r.end.x-26,r.get_center().y),Color.BLACK,1.35)
