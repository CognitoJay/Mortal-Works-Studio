extends "workspace.gd"
const NAMES=["NEUTRAL","SMILE","SURPRISE","CONCERN","ANGER","BLINK"]
const LEVELS=["Smile","Brow","Blink"]
var menu=false
var skin
func entered():
    menu=false
    if d.guide==0:d.guide=1
    prepare_mesh()
func prepare_mesh():
    if d.live.has_data or not is_instance_valid(g.actor._head):return
    var face=g.actor._head.find_child("Skin",true,false)
    if not face or not face is MeshInstance3D:return
    var mat=face.get_active_material(0)
    if not mat is ShaderMaterial or not mat.shader or mat.shader==skin:return
    var code=mat.shader.code
    if not "EMISSION=cage.rgb*cage.a*1.04;" in code:return
    var shader=Shader.new()
    # The actual guide still follows the rest chart, deformed landmarks and
    # portrait UVs. Only the silver wire finish and grab colour change.
    shader.code=code.replace("EMISSION=cage.rgb*cage.a*1.04;","EMISSION=(mw_press ? vec3(1.,.20,.14) : vec3(.92,.95,1.))*cage.a;")
    skin=shader
    mat.shader=skin
func paint():
    if d.live.has_data and d.live.controls.is_empty():
        unavailable()
        return
    prepare_mesh()
    if d.guide!=0:
        if d.live.has_data:d.fitted_markers()
        else:d.face_markers()
        for item in d.handles:
            var p=item[0]
            if not v.rect(272,96,954,673).has_point(p):continue
            var grab=h.pos.distance_to(p)<12.
            h.draw_circle(p,12. if grab else 10.,Color("fa212632"))
            h.draw_circle(p,6.3,Color("f61a16be"))
            h.draw_circle(p,3.45 if grab else 2.84,Color("fff7eb"),true,-1.,true)
    v.dark(0,61,258,738)
    v.well(25,81,213,689)
    v.edge(0,61,257,738,30,91,16,44)
    for i in 6:
        var y=[157,255,351,447,543,639][i]
        var chosen=i==maxi(0,d.current_pose)
        var id="mw/expr"+str(i)
        if chosen==(i==0) and not d.live.has_data and hero()=="CAEL":
            v.fixed(id,36,y,206,94)
        else:
            var r=v.rect(36,y,206,94)
            v.hit(id,r)
            if chosen:steel.live_face(r,v.hot(r))
            else:steel.tray(r,v.hot(r))
            if d.live.has_data:
                var thumbnail=d.live.proofs[i] if i<d.live.proofs.size() else null
                if thumbnail is Texture2D:h.draw_texture_rect(thumbnail,v.rect(45,y+7,76,80),false)
                else:v.label("%02d"%(i+1),45,y+7,76,80,26,Color.BLACK if chosen else v.SILVER)
            elif hero()=="CAEL":
                v.part(46,y+8,74,77)
            else:
                var tex=load("res://studio/previews/Elara"+str(i)+".png")
                if tex:h.draw_texture_rect(tex,v.rect(45,y+8,76,77),false)
            v.label(NAMES[i],126,y+4,109,85,20,Color.BLACK if chosen else v.RED,chosen)
    v.dark(256,61,995,33)
    v.dark(255,92,23,691)
    v.dark(1225,92,31,691)
    v.dark(255,775,1001,24)
    v.edge(254,61,996,731,23,35,26,21)
    v.bevel([[277,94],[524,94],[486,139],[277,139]])
    if actor_name()!="CAEL":
        v.well(292,98,169,32)
        v.text(actor_name(),308,124,23,145)
    v.bevel([[948,94],[1225,94],[1225,139],[993,139]])
    v.touch("mw/guide_menu",1005,94,213,40)
    if d.guide not in [1,3]:
        v.well(1100,98,77,30)
        v.text("FULL" if d.guide else "OFF",1115,120,18,60,1)
    inspector()
func inspector():
    v.dark(1248,61,424,738)
    v.well(1270,86,379,680)
    v.edge(1249,61,423,738,23,95,21,48)
    pad()
    for i in 3:
        var y=[394,462,531][i]
        v.part(1283,y-44,162,31)
        var val=d.value(LEVELS[i])
        v.text("%.2f" % val,1561,y-18,22,71,2)
        v.pin("mw/"+LEVELS[i],1304,y,316,38,val,false,[1276,1645,y-12,29,1304,21])
    v.part(1283,553,110,53)
    for i in 3:
        v.key("mw/grid"+str(i),["OFF","HALF","FULL"][i],[1392,1467,1551][i],560,[70,80,82][i],40,(d.guide==i or (i==1 and d.guide==3)),i==1)
    v.fixed("mw/flip",1280,613,167,61)
    v.fixed("mw/more",1452,613,190,61)
    v.fixed("mw/build",1284,685,357,62)
func top_layer():
    if not menu:return
    var r=v.rect(1044,135,172,158)
    steel.panel(r,7.,1.)
    for i in 3:v.fresh("mw/grid"+str(i),["OFF","HALF","FULL"][i],1050,142+48*i,160,43,d.guide==i or (i==1 and d.guide==3))
func pad():
    var r=v.rect(1287,157,355,185)
    steel.panel(r,7.,1.)
    h.draw_rect(r.grow(-5.),Color("0b0b0d"))
    var box=v.rect(1312,172,302,163)
    v.hit("mw/pad",box,"sliding")
    for i in 22:
        for j in 11:
            var p=box.position+Vector2(i/21.,j/10.)*box.size
            h.draw_circle(p,.86,Color("aa3431"))
    var smile=d.value("Smile")
    var opening=clampf((g.state.face[10]-1)/99.,0.,1.) if not d.live.has_data else float(d.live.pose.get("JawAh",0.))
    if not d.live.has_data and smile<.001 and absf(opening-.455)<.015 and not v.hot(box):
        v.part(1275,155,365,191)
        return
    var open=opening if d.live.has_data else absf(opening-.5)*1.85
    var mid=box.get_center()
    v.line(1463,164,1463,335,Color("82201f"))
    v.line(1303,253,1623,253,Color("82201f"))
    var upper=[]
    var lower=[]
    var p0=Vector2.ZERO
    for i in 67:
        var t1=i/33.-1.
        var arc=1.-t1*t1
        var y=mid.y-27.*t1*t1*smile
        var x=mid.x+t1*box.size.x*.43
        var a=Vector2(x,y-(34.-9.*exp(-t1*t1*54.))*arc)
        var b=Vector2(x,y+(30.+26.*open)*arc)
        var center=Vector2(x,y)
        var hole=arc*(4.8+21.*open)
        if i>0:
            h.draw_line(p0,a,Color("f62222"),1.6,true)
            h.draw_line(lower.back(),b,Color("f62222"),1.6,true)
        p0=a
        upper.append(a)
        lower.append(b)
        h.draw_line(a,center-Vector2(0,hole),Color("e62623"),.8,true)
        h.draw_line(b,center+Vector2(0,hole),Color("d12522"),.8,true)
    for frac in [.27,.55,.82]:
        for pts in [upper,lower]:
            var line=PackedVector2Array()
            for p in pts:
                var f=(p.x-mid.x)/(box.size.x*.43)
                var dir=-1. if pts==upper else 1.
                line.append(p.lerp(Vector2(p.x,mid.y-27.*f*f*smile+dir*(1.-f*f)*(4.8+21.*open)),frac))
            h.draw_polyline(line,v.RED,.9,true)
    var pin=box.position+Vector2(smile,1.-opening)*box.size
    for rad in [17,11,8]:h.draw_circle(pin,rad,Color("ff201c25"))
    h.draw_circle(pin,6.,v.RED)
    h.draw_circle(pin,3.,Color.WHITE)
    h.draw_arc(pin,9.,0.,TAU,26,v.RED,1.,true)
func action(id):
    if id=="guide_menu":
        menu=not menu
        h.queue_redraw()
        return true
    if id.begins_with("grid"):menu=false
    if id.begins_with("expr"):
        d.expression(int(id.substr(4)))
        if id=="expr2":
            d.change_value("Brow",.97)
            if d.live.has_data:d.change_value("JawAh",.58)
            if not d.live.has_data:
                g.state.face[33]=8
                g.actor.edit(33,8)
            d.current_pose=2
        return true
    return false
func pointer(e):
    if menu and e is InputEventMouseButton and e.pressed:
        if not v.rect(1005,94,213,201).has_point(e.position):
            menu=false
            h.queue_redraw()
            return true
    return false
func key(e):
    if e.keycode==KEY_ESCAPE and menu:
        menu=false
        return true
    return false
func unavailable():
    menu=false
    # A body-only import has no shape keys yet. Only actions it can perform
    # are presented, including the original add-face-to-rig path.
    v.art=v.atlases[1]
    camera()
    v.art=v.atlases[2]
    v.well(29,575,193,173)
    v.text("FITTED",39,634,24,161,1,v.SILVER)
    v.text(str(d.live.bones.get_bone_count())+" JOINTS",40,672,19,161,1)
    v.dark(248,61,1003,35)
    v.dark(248,96,30,699)
    v.dark(1227,96,24,699)
    v.edge(251,61,1000,735,25,35,24,26)
    v.well(280,96,364,38)
    v.text(actor_name(),287,123,21,347)
    v.dark(1249,61,423,736)
    v.well(1270,88,379,666)
    v.edge(1249,61,423,738,23,95,21,48)
    v.text("BODY RIG LOADED",1291,229,25,344,0,v.RED,true)
    v.text("This model has no facial controls.",1291,274,20,342,0,v.SILVER)
    v.text("Fit Face keeps the existing skeleton.",1291,304,20,342,0,v.SILVER)
    v.fresh("mw/info","RIG DETAILS",1289,424,343,48,false)
    v.fresh("mw/mode1","BACK TO BODY",1289,484,343,48,false)
    v.fresh("mw/fitface","FIT FACE",1284,685,357,62,true,24)
