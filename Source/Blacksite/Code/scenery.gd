extends Node3D
## At least one layer of solid, moving silhouettes before the distant panorama.
const HAZE=["315888","cf9168","478c69","157194","8f3321","acc6ee","432968","679bcc","403e76"]
const DUST=["a5dfff","ffe3a9","dcff74","84ebff","ffae44","fff2ce","eb92fc","dafffc","ffb5b1"]
var court
var bank
var sets
var materials:=[]
var stream=[]
var props=[]
var particles=[]
var root
var index:=-1
var rng=RandomNumberGenerator.new()

func setup(parent):
    court=parent
    bank=court.bank
    sets=bank.worlds
    for mode in 4:
        materials.append(bank.material("distant",{"moving":mode}))
    _motes(839,false)
    _motes(127,true)

func _motes(count:int,spinning:bool):
    rng.seed=400+count
    var mesh=MultiMesh.new()
    mesh.transform_format=MultiMesh.TRANSFORM_3D
    mesh.use_custom_data=true
    var q=QuadMesh.new()
    q.size=Vector2(2.,2.)
    mesh.mesh=q
    mesh.instance_count=count
    for i in count:
        var p=Vector3(rng.randf_range(-21.,21.),rng.randf_range(-6.,10.),rng.randf_range(-21.,21.))
        mesh.set_instance_transform(i,Transform3D(Basis.IDENTITY,p if not spinning else Vector3.ZERO))
        mesh.set_instance_custom_data(i,Color(rng.randf(),rng.randf(),rng.randf(),1.))
    var motes=MultiMeshInstance3D.new()
    motes.custom_aabb=AABB(Vector3(-24,-11,-24),Vector3(48,27,48))
    motes.layers=bank.EFFECT
    motes.multimesh=mesh
    motes.material_override=bank.material("motes",{"spiral":spinning})
    motes.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    add_child(motes)
    particles.append(motes)

func _node(id:String,p:Vector3,span:Vector3,kind:int=0,mode:int=0,angle:float=0.):
    var n=bank.instance(root,id,materials[mode],p,bank.DISTANCE)
    n.scale=span
    n.rotation.y=angle
    if kind!=0:props.append({"n":n,"start":p,"kind":kind,"offset":rng.randf()*TAU,"turn":angle,"scale":span,"pace":rng.randf_range(.75,1.35)})
    return n

func _at(angle:float,r:float,y:float)->Vector3:
    return Vector3(sin(angle)*r,y,-cos(angle)*r)

func _falls(top:Vector3,wide:float,height:float):
    var mat=bank.material("falls",{"realm":index,"shift":rng.randf()*10.,"rapid":rng.randf_range(.53,1.13),"tint":court.rgb(Color("a7dcf6") if index==0 else Color("ebf9fb"))})
    var n=bank.pane(root,Vector2(wide,height),mat,top-Vector3.UP*height*.5,bank.DISTANCE)
    n.rotation.y=atan2(-top.x,-top.z)
    stream.append({"n":n,"material":mat})

func _land(i:int,w:int):
    var n=16 if w==0 else 12
    var angle=TAU*(i+rng.randf_range(-.33,.33)+.36)/n
    var distance=rng.randf_range(34.,68.)
    var level=rng.randf_range(-10.,7.)
    var size=rng.randf_range(1.63,5.42)
    var drift=0
    if w==0:
        if i==0:angle=.226;distance=48.;level=9.63;size=1.76
        if i==1:angle=.753;distance=53.;level=7.67;size=3.35
        if i==15:angle=-.562;distance=42.;level=6.23;size=2.93
        if i==14:angle=-.914;distance=54.;level=11.78;size=2.85
    elif w==4:
        level-=5.
        size*=1.61
    else:
        level-=4.2
        size*=.89
    var p=_at(angle,distance,level)
    var mesh="isle"
    if w==4:mesh="basalt"
    if w in [1,5,7]:mesh="spire"
    _node(mesh,p,Vector3(size,size*rng.randf_range(.67,1.53),size*.831),drift,0,-angle)
    if w in [0,4,5] and (i%2==1 or w==0):
        var k=2 if i%3==0 else 1
        var v=Vector3(cos(angle),0,sin(angle))
        var lip=p+Vector3.UP*size*.034-_at(angle,size*.708,0.)
        for j in k:
            var offset=v*size*(.043+.103*j)
            _falls(lip+offset,size*(.124 if j==0 else .051),size*rng.randf_range(4.64,8.91))
    if w in [1,5] and i%2==1:
        _node("temple",p+Vector3.UP*size*.476,Vector3.ONE*size*.548,0,0,-angle)

func visit(w:int):
    index=w
    if is_instance_valid(root):
        root.hide()
        root.queue_free()
    root=bank.empty(self,"Far_"+sets.key(w))
    rng.seed=65901+w*161
    props.clear()
    stream.clear()
    for m in materials:
        court.set_world(m,w)
        m.set_shader_parameter("mist",court.rgb(Color(HAZE[w])))
    for v in particles:
        v.material_override.set_shader_parameter("realm",w)
        v.material_override.set_shader_parameter("tint",court.rgb(Color(DUST[w])))
    match w:
        0:
            for i in 16:_land(i,w)
            for i in 17:
                var t=rng.randf()*TAU
                _node("isle",_at(t,rng.randf_range(38.,71.),rng.randf_range(-4.,20.)),Vector3.ONE*rng.randf_range(.31,1.51),1,0,t)
        1:
            for i in 12:_land(i,w)
            for i in 6:
                var a=i*TAU/6.-.58
                var p=_at(a,36.+i*2.1,rng.randf_range(4.,11.8))
                for n in 3:_node("astrolabe",p,Vector3.ONE*(1.46-.251*n),4,0,a+n*1.928)
        2:
            for i in 7:
                var a=(i+.561)*TAU/7.
                var r=rng.randf_range(46.,64.)
                var h=rng.randf_range(8.16,12.24)
                var p=_at(a,r,-h*.79)
                _node("bough",p,Vector3.ONE*h,0,3,a)
                _node("isle",p,Vector3(h*.735,8.,h*.823),0,0,-a)
                if i%2==0:_falls(p+_at(a,-h*.66,1.5),h*.315,19.)
        3:
            for i in 11:
                var a=(i+.475)*TAU/11.
                var d=rng.randf_range(29.,51.)
                var h=rng.randf_range(1.,11.6)
                _node("medusa",_at(a,d,h),Vector3.ONE*rng.randf_range(.56,1.58),2,1,a)
                if i%2==1:
                    _node("temple",_at(a,d+9.,-13.5),Vector3.ONE*rng.randf_range(4.13,9.7),0,0,-a)
            for i in 8:
                var a=(i+.26)*TAU/8.
                _node("school",_at(a,rng.randf_range(24.,38.),rng.randf_range(-3.,9.5)),Vector3.ONE*4.9,3,2,-a)
        4:
            for i in 12:_land(i,w)
            for i in 6:
                var a=(i+.5)*TAU/6.
                _node("chain",_at(a,36.,rng.randf_range(-2.,6.1)),Vector3.ONE*20.78,0,0,-a)
        5:
            for i in 12:_land(i,w)
            for i in 8:
                var a=(i-.659)*TAU/8.
                _node("vessel",_at(a,38.+i*1.53,rng.randf_range(1.45,10.31)),Vector3.ONE*rng.randf_range(1.17,3.67),3,0,-a+.31)
        6:
            for i in 17:
                var a=(i+.5)*TAU/17.
                var h=rng.randf_range(6.11,16.53)
                _node("neon",_at(a,rng.randf_range(53.,86.),rng.randf_range(-25.,-12.25)),Vector3.ONE*h,0,0,0.)
        7:
            for i in 18:
                var a=(i+.327)*TAU/18.
                var p=_at(a,rng.randf_range(38.,65.),rng.randf_range(-18.,-7.9))
                _node("spire",p,Vector3.ONE*rng.randf_range(4.,9.21))
                _node("crystals",p,Vector3.ONE*rng.randf_range(4.,9.5),0,0,-a)
            for i in 11:
                var a=(i+.16)*TAU/11.
                _node("crystals",_at(a,33.,rng.randf_range(1.14,10.76)),Vector3.ONE*rng.randf_range(.42,1.176),1,0,a)
        8:
            var light=bank.material("aura",{"tint":Vector3(1.,.36,.118),"strength":.582})
            for i in 57:
                var a=rng.randf()*TAU
                var height=rng.randf_range(-6.,14.)
                var span=rng.randf_range(.123,.441)
                var n=_node("lantern",_at(a,rng.randf_range(20.,48.),height),Vector3.ONE*span,5,0,-a)
                bank.pane(n,Vector2.ONE*span*7.64,light,Vector3.ZERO,bank.EFFECT)

func tick(j,dt,camera):
    var t:float=j.now
    for mat in materials:mat.set_shader_parameter("phase",t)
    for drop in stream:drop.material.set_shader_parameter("phase",t)
    for fx in particles:
        fx.material_override.set_shader_parameter("phase",t)
    particles[0].material_override.set_shader_parameter("energy",1.01 if index in [0,6,7,8] else .83)
    particles[1].material_override.set_shader_parameter("activation",.14+1.03*j.hovering+1.43*sin(j.opened*PI))
    for entry in props:
        var n:Node3D=entry.n
        var turn:float=entry.turn
        var time:float=t*entry.pace
        var phase:float=entry.offset
        var p:Vector3=entry.start
        match entry.kind:
            1:
                n.position.y=p.y+.411*sin(time*.42+phase)
                n.rotation.y=turn+time*.053
            2:
                n.position.y=p.y+.63*sin(time*.762+phase)
                n.position.x=p.x+2.35*cos(time*.118+phase)
                n.rotation.z=.152*cos(time*.492+phase)
            3:
                var theta=time*(.043 if index==3 else .019)
                n.position=Basis(Vector3.UP,-theta)*p+Vector3.UP*sin(time*.75+phase)*.297
                n.rotation.y=turn-theta
                n.rotation.z=.036*cos(time*.81+phase)
            4:
                n.transform=Transform3D((Basis(Vector3.UP,time*.21+turn)*Basis(Vector3.RIGHT,.68+turn)*Basis(Vector3.UP,time*.17)).scaled_local(entry.scale),p)
            5:
                n.position.y=p.y+1.965*sin(phase+time*.131)
                n.position.x=p.x+.691*cos(phase+time*.253)
                n.rotation.z=.084*sin(phase+time*.67)
                n.rotation.y=turn+time*.173
