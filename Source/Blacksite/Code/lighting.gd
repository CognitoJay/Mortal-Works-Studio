extends RefCounted
## Keep the portrait lights on layer 1. The platform has its own illumination.
const DEFAULT=[78.,-32.,26.,39.,55.,12.]
const PRESETS=[
    [78.,-32.,26.,39.,55.,12.],
    [102.,52.,14.,15.,99.,70.],
    [54.,-117.,52.,31.,92.,-69.],
    [61.,22.,-27.,26.,63.,-36.]
]
const CAPTION=["Studio","Sunset","Moonlight","Uplight"]
const BOUNDS=[[0.,180.],[-180.,180.],[-75.,89.],[0.,150.],[0.,180.],[-100.,100.]]
const LABELS=["Key intensity","Azimuth","Elevation","Fill","Rim","Warmth"]
var settings:=[]
var lock_camera:=false
var active:=0
var lights:=[]
var scene_env:=Environment.new()
var hue:=Color.WHITE
var world_data
var key_direction:=Vector3.ZERO
var source:=Vector3.ZERO
var enabled:=[true,true,true,true,true,true,true,true,true]
var emitter:OmniLight3D
var emitter_angle:=0.

func _init():
    for i in 9:settings.append(DEFAULT.duplicate())

func setup(parent,worlds):
    world_data=worlds
    scene_env.background_mode=Environment.BG_COLOR
    scene_env.background_color=Color("061025")
    scene_env.ambient_light_source=Environment.AMBIENT_SOURCE_COLOR
    scene_env.reflected_light_source=Environment.REFLECTION_SOURCE_DISABLED
    scene_env.ambient_light_color=Color("d4e4ff")
    scene_env.ambient_light_energy=.27
    scene_env.tonemap_mode=Environment.TONE_MAPPER_LINEAR
    # Local bounce from the focus in the dais. It stays on the platform as
    # the player walks away. The three long-range lights keep the avatar legible.
    emitter=OmniLight3D.new()
    emitter.name="Dais reflector"
    emitter.omni_range=4.7
    emitter.omni_attenuation=1.28
    emitter.shadow_enabled=false
    emitter.light_cull_mask=1
    parent.add_child(emitter)
    for label in ["Key","Fill","Rim"]:
        var n=DirectionalLight3D.new()
        n.name=label
        n.light_cull_mask=1
        n.shadow_enabled=false
        parent.add_child(n)
        lights.append(n)

func val(i:int)->float:
    return settings[active][i]

func change(i:int,v:float):
    settings[active][i]=clampf(v,BOUNDS[i][0],BOUNDS[i][1])

func preset(which:int):
    enabled[active]=true
    settings[active]=PRESETS[which].duplicate()

func apply_all():
    var current: Array=settings[active].duplicate()
    for i in settings.size():
        settings[i]=current.duplicate()
        enabled[i]=enabled[active]

func read(data):
    if data is Array and data.size()==9:
        for w in 9:
            if not (data[w] is Array and data[w].size()==6):continue
            active=w
            for k in 6:
                var value=data[w][k]
                if (value is float or value is int) and is_finite(float(value)):change(k,value)
    active=0

func _aim(which:int,d:Vector3,pivot:Vector3,energy:float,tint:Color):
    var n=lights[which]
    n.position=pivot+d*3.35
    n.light_color=tint
    n.light_energy=maxf(energy,0.0)
    n.look_at(pivot,Vector3.UP)

func update(j,cam:Camera3D,court):
    active=j.world
    var pivot:Vector3=j.position+Vector3.UP*.93
    var a=deg_to_rad(val(1))
    if lock_camera:
        var vec=cam.global_basis.z
        a+=atan2(vec.x,vec.z)
    var e=deg_to_rad(val(2))
    var d:=Vector3(sin(a)*cos(e),sin(e),cos(a)*cos(e))
    var side:=Vector3(sin(a+PI*.618),.15,cos(a+PI*.618)).normalized()
    var back:=Vector3(-sin(a-.36),.48,-cos(a-.36)).normalized()
    var warm=val(5)*.01
    var sky=world_data.sun(active)
    var border=world_data.glow(active)
    hue=Color.WHITE.lerp(Color("ffbd76") if warm>0. else Color("79bfff"),absf(warm))
    hue=hue.lerp(sky,.124)
    var weight:float=(.69+j.light_phase*.31) if enabled[active] else 0.
    key_direction=d
    source=pivot+d*3.35
    emitter_angle=a
    var foot=Vector3(sin(a),0.,cos(a))*1.785
    emitter.position=foot+Vector3.UP*.584
    emitter.light_color=hue.lerp(world_data.sigil(active),.236)
    emitter.light_energy=.00481*val(0)*weight*(1.-.486*sin(e))*j.light_phase
    emitter.visible=enabled[active] and val(0)>.01 and j.light_phase>.25
    _aim(0,d,pivot,val(0)*.0147*weight,hue)
    _aim(1,side,pivot,val(3)*.0159*weight,Color("d3e7ff").lerp(sky,.23))
    _aim(2,back,pivot,val(4)*.022*weight,border.lerp(Color.WHITE,.24))
    scene_env.ambient_light_color=Color("d6deee").lerp(sky,.37)
    scene_env.ambient_light_energy=.134+minf(1.,val(3)/100.)*.48 if enabled[active] else .21
    court.deck_mat.set_shader_parameter("key_angle",PI-a)
    court.deck_mat.set_shader_parameter("key_colour",Vector3(hue.r,hue.g,hue.b))
    court.deck_mat.set_shader_parameter("power",val(0)*weight/100.)
