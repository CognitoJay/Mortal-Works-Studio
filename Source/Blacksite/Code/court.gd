extends Node3D
## Shared celestial mechanism. No collision body is attached to its artwork.
var bank
var worlds
var arches:=[]
var orbit_nodes:=[]
var orb
var socket
var aura
var contact
var sky_mat:ShaderMaterial
var body_mat:ShaderMaterial
var ring_mat:ShaderMaterial
var deck_mat:ShaderMaterial
var reflection:SubViewport
var reflected:Camera3D
var polished:=true
var loaded:=-1
var frame:Node3D
var camera
var panels_invisible:=0
var landscape
var sky_node

static func rgb(c:Color)->Vector3:return Vector3(c.r,c.g,c.b)

func set_world(mat:ShaderMaterial,i:int):
    mat.set_shader_parameter("landscape",bank.skies[i])
    mat.set_shader_parameter("accent",rgb(worlds.sigil(i)))
    mat.set_shader_parameter("lamp",rgb(worlds.sigil(i)))
    mat.set_shader_parameter("gilt",rgb(worlds.gold(i)))
    mat.set_shader_parameter("basalt",rgb(worlds.stone(i)))
    mat.set_shader_parameter("pearl",rgb(worlds.ivory(i)))
    mat.set_shader_parameter("sunlight",rgb(worlds.sun(i)))
    mat.set_shader_parameter("realm",i)
    mat.set_shader_parameter("turn",worlds.heading(i))

func build(stock,j,camera_node):
    bank=stock
    worlds=bank.worlds
    camera=camera_node
    sky_mat=bank.material("sky")
    body_mat=bank.material("alloy")
    ring_mat=bank.material("alloy")
    deck_mat=bank.material("porcelain")
    var shell=SphereMesh.new()
    shell.radius=190.
    shell.height=380.
    shell.radial_segments=64
    shell.rings=32
    sky_node=bank.instance(self,shell,sky_mat,Vector3.ZERO,bank.DISTANCE)
    sky_node.name="Firmament"
    frame=bank.empty(self,"Dais")
    bank.instance(frame,"deck",deck_mat,Vector3.ZERO,bank.FLOOR)
    bank.instance(frame,"steps",body_mat,Vector3.ZERO,bank.FLOOR)
    bank.instance(frame,"dial",body_mat,Vector3.ZERO,bank.FLOOR)
    for slot in 8:
        var spoke=bank.instance(frame,"bridge",body_mat,Vector3.ZERO,bank.FLOOR)
        spoke.rotation.y=PI-slot*PI*.25
        _gateway(j,slot)
    orb=bank.empty(frame,"Armillary")
    socket=bank.instance(orb,"core",body_mat,Vector3.UP*.48)
    for i in 5:
        var wheel=bank.instance(orb,"orbit" if i in [0,2] else "astrolabe",ring_mat)
        orbit_nodes.append(wheel)
    aura=bank.pane(orb,Vector2(3.4,3.4),bank.material("aura",{"strength":.29}),Vector3.UP*1.97,bank.EFFECT)
    contact=bank.pane(orb,Vector2(3.8,3.8),bank.material("aura",{"billboard":false,"strength":.37}),Vector3.UP*.506,bank.EFFECT)
    contact.rotation.x=-PI*.5
    _reflector()
    landscape=load(bank.home+"/Code/scenery.gd").new()
    add_child(landscape)
    landscape.setup(self)
    install(j)

func _gateway(j,slot:int):
    var n:Vector3=j.radial(slot)
    var mount=bank.empty(self,"Gate_%02d"%(slot+1),j.anchor(slot))
    mount.rotation.y=-j.angle(slot)
    var piece=bank.empty(mount,"Arch")
    var colour=bank.material("alloy")
    var veil=bank.material("threshold",{"drifting":1.17*slot})
    var glow=bank.material("aura")
    var halo=bank.material("aura",{"billboard":false})
    var carving=bank.instance(piece,"threshold",colour)
    var portal=bank.pane(piece,Vector2(3.32,5.6),veil,Vector3.UP*2.8)
    var indoors=bank.empty(piece,"Gems")
    for s in [-1.,1.]:
        for dir in [-1.,1.]:
            bank.pane(indoors,Vector2(1.8,4.22),glow,Vector3(s*2.017,1.82,dir*.51),bank.EFFECT)
    var center=bank.pane(indoors,Vector2(2.97,3.15),glow,Vector3(0,5.78,.435),bank.EFFECT)
    for side in [-1,1]:
        bank.pane(indoors,Vector2(5.47,7.6),halo,Vector3(0,2.27,side*.14),bank.EFFECT)
    arches.append({"mount":mount,"piece":piece,"frame":carving,"view":portal,"struct":colour,"veil":veil,"glow":glow,"halo":halo,"normal":n,"i":slot,"dest":-1,"alpha":1.0,"intersects":false})

func _reflector():
    reflection=SubViewport.new()
    reflection.disable_3d=false
    reflection.name="Marble"
    reflection.size=Vector2i(736,460)
    reflection.render_target_update_mode=SubViewport.UPDATE_ALWAYS
    reflection.gui_disable_input=true
    reflection.handle_input_locally=false
    add_child(reflection)
    reflected=Camera3D.new()
    reflected.name="Reverse"
    reflected.environment=camera.environment
    reflected.cull_mask=bank.REFLECTED
    reflected.far=320.
    reflected.near=.06
    reflection.add_child(reflected)
    reflected.current=true
    deck_mat.set_shader_parameter("mirror_view",reflection.get_texture())

func install(j):
    var w:int=j.world
    loaded=w
    for m in [sky_mat,deck_mat,body_mat,ring_mat]:set_world(m,w)
    for a in arches:
        var k:int=j.target_world(w,a.i)
        a.dest=k
        var c=rgb(worlds.gate_light(k))
        set_world(a.struct,w)
        a.struct.set_shader_parameter("lamp",c)
        a.veil.set_shader_parameter("landscape",bank.skies[k])
        a.veil.set_shader_parameter("lamp",c)
        a.veil.set_shader_parameter("focal",[.25,.64,.48,.53,.45,.58,.58,.45,.57][k])
        a.glow.set_shader_parameter("tint",c)
        a.halo.set_shader_parameter("tint",c)
        a.alpha=1.0
    for fx in [aura,contact]:fx.material_override.set_shader_parameter("tint",rgb(worlds.sigil(w)))
    if landscape:landscape.visit(w)

func _armillary(j):
    var open:float=smoothstep(0.,1.,j.opened)
    var t:float=j.now
    var lift:float=j.hovering
    var protect:float=1.-smoothstep(3.68,6.8,j.flat().length())
    var stow:=maxf(open,protect)
    socket.position.y=.48-1.731*stow
    socket.visible=stow<.985
    socket.rotation.y=t*.17
    # While closing, each hoop takes its own inclined orbit. During approach
    # the lower pairs seat below the walkway, and the others crown it overhead.
    for i in 5:
        var wheel:MeshInstance3D=orbit_nodes[i]
        var s:=float(i)
        var a:float=t*[.237,-.218,.326,-.371,.315][i]+s*.38
        var incline:float=[1.13,.647,1.47,.59,1.431][i]+.22*sin(t*.52+2.5*s)
        var closed:=Basis(Vector3.UP,a)*Basis(Vector3.RIGHT,incline)*Basis(Vector3.UP,t*.47+.9*s)
        var crown:bool=i in [1,3]
        var deployed:=Basis(Vector3.UP,a+t*.142)*Basis(Vector3.RIGHT,(.013 if crown else .015)*sin(t*.73+s))
        var rotation_q=closed.get_rotation_quaternion().slerp(deployed.get_rotation_quaternion(),stow)
        var y_closed:float=[2.712,2.55,2.727,2.59,2.726][i]+.067*sin(t*1.27+s)
        var y_open:float=[.065,4.31,.341,4.635,.417][i]
        var width:float=lerpf([1.135,.985,.884,.74,.607][i],[1.48,1.273,1.164,1.03,.791][i],stow)
        if not crown:y_open+=lift*(.098 if i==0 else .177)
        var height=lerpf(y_closed,y_open,stow)
        var thickness=lerpf(1.,.35 if not crown else .56,stow)
        wheel.transform=Transform3D(Basis(rotation_q).scaled_local(Vector3(width,thickness,width)),Vector3.UP*height)
        var eye:Vector3=camera.global_position
        var aim:Vector3=j.position+Vector3.UP*1.08
        var intersection:Vector3=eye.lerp(aim,clampf((height-eye.y)/(aim.y-eye.y),0.,1.)) if absf(aim.y-eye.y)>.01 else eye
        var blocks:bool=absf(intersection.y-height)<.24 and absf(Vector2(intersection.x,intersection.z).length()-width*1.825)<.59
        wheel.visible=not (crown and stow>.929 and blocks)
    aura.visible=stow<.997 or lift>.001
    aura.position.y=lerpf(2.32,1.13,stow)
    aura.material_override.set_shader_parameter("strength",.36*(1.-stow)+.105*lift)
    contact.material_override.set_shader_parameter("strength",.075+.251*lift)
    ring_mat.set_shader_parameter("glint",sin(stow*PI))

func _arches(j,dt:float):
    var shown:float=smoothstep(0.,1.,j.shown)
    var cam:Vector3=camera.global_position
    var player:Vector3=j.position+Vector3.UP
    panels_invisible=0
    for a in arches:
        var piece:Node3D=a.piece
        var axis:Vector3=a.normal
        var centre:Vector3=a.mount.position
        var side:Vector3=j.right_of(axis)
        var distance:float=(j.flat()-centre).length()
        var c:Vector3=cam-centre
        var b:Vector3=player-centre
        var vn:float=c.dot(axis)
        var toward:float=(b-c).dot(axis)
        var along:float=clampf(-vn/toward,0.,1.) if absf(toward)>.0001 else 0.
        var line:Vector3=c.lerp(b,along)
        var crossing:bool=j.mode==j.CROSSING and not j.switched and j.current_gate==a.i
        var intersects:bool=absf(line.dot(axis))<.69 and absf(line.dot(side))<2.782 and line.y<6.2 and not crossing and distance>.62
        var focus:float=1.-smoothstep(.97,5.62,distance)
        if distance<.45 and j.route_lock==a.i:intersects=true
        a.intersects=intersects
        if intersects:panels_invisible+=1
        a.alpha=move_toward(a.alpha,0. if intersects else 1.,dt*8.55)
        var opacity:float=a.alpha*smoothstep(.024,.395,shown)
        piece.visible=opacity>.012
        if not piece.visible:continue
        piece.position.y=-(1.-shown)*6.83
        a.struct.set_shader_parameter("fade",opacity)
        a.struct.set_shader_parameter("phase",j.now)
        a.struct.set_shader_parameter("energized",.82+.18*focus)
        a.veil.set_shader_parameter("fade",opacity*smoothstep(.35,.95,shown))
        a.veil.set_shader_parameter("phase",j.now)
        a.veil.set_shader_parameter("attention",focus)
        a.veil.set_shader_parameter("rest",j.camera_mix)
        a.veil.set_shader_parameter("parallax",Vector2(clampf(c.dot(side)*.006,-.038,.038),clampf(c.y*-.013,-.087,.023)))
        a.glow.set_shader_parameter("strength",(.394+.55*focus)*opacity*shown*(1.-.37*j.camera_mix))
        a.halo.set_shader_parameter("strength",(.069+.093*focus)*opacity*shown)

func _mirror(j):
    if not polished:
        reflection.render_target_update_mode=SubViewport.UPDATE_DISABLED
        deck_mat.set_shader_parameter("polished",0.)
        return
    reflection.render_target_update_mode=SubViewport.UPDATE_ALWAYS
    var extent=get_viewport().get_visible_rect().size
    var w:=clampi(roundi(extent.x*.56),480,1184)
    var size:=Vector2i(w,roundi(w*extent.y/extent.x))
    if size!=reflection.size:reflection.size=size
    var h:float=j.TOP*(1.-smoothstep(1.91,3.29,j.flat().length()))
    var transform_a:Transform3D=camera.global_transform
    var b:Basis=transform_a.basis
    var scale_v=Vector3(1,-1,1)
    var flipped=Basis(b.x*scale_v,-b.y*scale_v,b.z*scale_v)
    reflected.global_transform=Transform3D(flipped,transform_a.origin*scale_v+Vector3.UP*2.*h)
    reflected.fov=camera.fov
    deck_mat.set_shader_parameter("polished",.967)
    deck_mat.set_shader_parameter("plane_y",h)

func update(j,dt:float):
    if loaded!=j.world:install(j)
    _armillary(j)
    _arches(j,dt)
    _mirror(j)
    for mat in [deck_mat,body_mat,ring_mat,sky_mat]:mat.set_shader_parameter("phase",j.now)
    deck_mat.set_shader_parameter("player",j.position)
    deck_mat.set_shader_parameter("activated",j.opened)
    deck_mat.set_shader_parameter("summoning",smoothstep(0.,1.,j.shown))
    deck_mat.set_shader_parameter("hover",j.hovering)
    deck_mat.set_shader_parameter("recall",j.elapsed/j.RISE if j.mode==j.ASCENT else 0.)
    if landscape:landscape.tick(j,dt,camera)
