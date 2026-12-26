extends RefCounted
## Simulation uses metres in the horizontal XZ plane. Platforms, steps and
## threshold crossings share a single radial definition with the renderer.
enum { CREATION, DESCENT, EXPLORE, ASCENT, CROSSING }
const RADIUS := 10.5
const EDGE := 14.35
const PORTALS := 8
const WIDTH := 1.63
const TOP := 0.48
const FLOAT := 0.43
const WALK := 1.92
const RUN := 5.55
const SUMMON := 0.68
const LAND := 0.86
const RISE := 1.63
const TRANSIT := 1.14
const ENTRY := 2.80
const OUTSIDE := 3.46
const APPROACH := 7.15
const CLEAR := 4.08
const CLOSE := 7.72
const Y_OFFSET := 0.004
var mode := CREATION
var world := 0
var position := Vector3(0, TOP + FLOAT, 0)
var velocity := Vector3.ZERO
var facing := 0.0
var yaw := 0.0
var pitch := 0.098
var distance := 4.37
var first_person := false
var jump_speed := 0.0
var altitude := 0.0
var on_ground := true
var now := 0.0
var elapsed := 0.0
var hovering := 1.0
var opened := 1.0
var opening := true
var armed := false
var requested_gates := true
var shown := 1.0
var proximity := -1
var proximity_range := INF
var hint_world := -1
var destination := -1
var current_gate := -1
var route_lock := -1
var source_world := -1
var arrival_gate := -1
var switched := false
var first_step := Vector3.ZERO
var start_facing := 0.0
var editor_yaw := 0.0
var manual_return := false
var camera_mix := 1.0
var step_clock := 0.0
var motion := 0.0
var jog := 0.0
var crouch := 0.0
var event_id := 0
var visits := 0
var last_side := 1.0
var light_phase := 1.0
var leg_scale := 1.0

static func angle(slot:int)->float:
    return (float(slot)+0.5)*TAU/PORTALS

static func radial(slot:int)->Vector3:
    var a := angle(slot)
    return Vector3(sin(a),0,-cos(a))

static func right_of(n:Vector3)->Vector3:
    return Vector3(-n.z,0,n.x)

static func anchor(slot:int)->Vector3:
    return radial(slot)*RADIUS

static func target_world(start:int, slot:int)->int:
    return 0 if slot+1 == start else slot+1

static func deck(radius:float)->float:
    # Gentle ramps on the three nosings keep the step free of collision lips.
    return 0.16*(3.0-smoothstep(2.79,3.17,radius)-smoothstep(2.39,2.77,radius)-smoothstep(1.99,2.37,radius))

static func easing(x:float)->float:
    return smoothstep(0.0,1.0,x)

static func facing_angle(v:Vector3)->float:
    return atan2(v.x,v.z)

func flat()->Vector3:
    return Vector3(position.x,0.0,position.z)

func edit()->bool:
    return mode==CREATION

func exploring()->bool:
    return mode==EXPLORE

func toggle()->void:
    requested_gates=not requested_gates
    proximity=-1
    hint_world=-1
    event_id+=1
    # A gate summoned on top of the player must be left before use.
    if requested_gates:
        for i in PORTALS:
            if (flat()-anchor(i)).length()<2.05:route_lock=i

func leave()->bool:
    if not edit():return false
    elapsed=0.0
    mode=DESCENT
    start_facing=facing
    pitch=0.103
    yaw=editor_yaw
    first_person=false
    event_id+=1
    armed=false
    route_lock=-1
    motion=0.0
    jog=0.
    velocity=Vector3.ZERO
    return true

func enter(manual:bool=false)->void:
    mode=ASCENT
    first_step=flat()
    start_facing=facing
    elapsed=0.0
    armed=false
    manual_return=manual
    opening=true
    first_person=false
    jump_speed=0.0
    velocity=Vector3.ZERO
    hint_world=-1
    proximity=-1
    editor_yaw=0.0
    event_id+=1

func look(delta:Vector2)->void:
    if mode==EXPLORE:
        yaw=wrapf(yaw-delta.x*0.003,-PI,PI)
        pitch=clampf(pitch+delta.y*0.003,-1.24,1.27 if first_person else 1.06)

func jump()->void:
    if mode==EXPLORE and on_ground:
        jump_speed=4.2
        on_ground=false

func recall()->void:
    if not exploring():return
    if flat().length()<ENTRY and on_ground:
        enter()
        return
    enter(true)

func _begin_crossing(i:int, side:float)->void:
    current_gate=i
    last_side=side
    source_world=world
    destination=target_world(world,i)
    arrival_gate=(source_world-1) if source_world>0 else destination-1
    mode=CROSSING
    elapsed=0.0
    switched=false
    event_id+=1
    proximity=-1
    hint_world=-1
    on_ground=true
    jump_speed=0.0
    altitude=0.0
    velocity=Vector3.ZERO

func _arrival()->void:
    world=destination
    visits+=1
    var n := radial(arrival_gate)
    position=n*(RADIUS-2.39)
    facing=facing_angle(-n)
    yaw=wrapf(facing-PI,-PI,PI)
    pitch=0.089
    route_lock=arrival_gate
    opened=0.0
    opening=false
    armed=true
    switched=true
    event_id+=1

func _gates(before:Vector3, after:Vector3)->void:
    proximity=-1
    hint_world=-1
    proximity_range=INF
    if route_lock>=0 and (after-anchor(route_lock)).length()>2.25:route_lock=-1
    if not requested_gates or shown<0.997:return
    for i in PORTALS:
        var axis:=radial(i)
        var origin:=anchor(i)
        var d:=(after-origin).length()
        if d < 4.0 and d < proximity_range:
            proximity=i
            proximity_range=d
            hint_world=target_world(world,i)
        if i==route_lock:continue
        var a := (before-origin).dot(axis)
        var b := (after-origin).dot(axis)
        if (a<0.0 and b>=0.0) or (a>0.0 and b<=0.0):
            var across := before.lerp(after, a/(a-b))-origin
            if absf(across.dot(right_of(axis)))<=WIDTH:
                _begin_crossing(i,1.0 if b>a else -1.0)
                return

func _exploration(dt:float,stick:Vector2,running:bool)->void:
    var p:=flat()
    var steer:=stick.limit_length(1.0)
    var aim:=Basis(Vector3.UP,yaw)*Vector3(steer.x,0,steer.y)
    var speed:=RUN if running else WALK
    velocity=velocity.move_toward(aim*speed,dt*(19.0 if aim.length()>0.01 else 24.0))
    var q:=(p+velocity*dt).limit_length(EDGE)
    if q.length()>EDGE-0.0002:
        velocity-=q.normalized()*maxf(0,velocity.dot(q.normalized()))
    var travelled:=(p-q).length()
    var factor:=clampf(travelled/maxf(dt,0.0001)/WALK,0.0,1.0)
    motion=move_toward(motion,factor,dt*6.0)
    jog=move_toward(jog,clampf((velocity.length()-WALK)/(RUN-WALK),0.0,1.0),dt*4.0)
    step_clock+=travelled/(lerpf(1.49,2.37,jog)*leg_scale)
    if aim.length()>0.04:
        facing=lerp_angle(facing,facing_angle(aim),1.0-exp(-dt*14.0))
    if not on_ground:
        jump_speed-=dt*10.8
        altitude+=dt*jump_speed
        if altitude<=0.0 and jump_speed<=0.0:
            on_ground=true
            altitude=0.0
            jump_speed=0.0
            crouch=1.0
    var radius:=q.length()
    position=q+Vector3.UP*(deck(radius)+altitude)
    if radius>OUTSIDE:armed=true
    if radius<=ENTRY and armed and on_ground:
        enter()
    else:
        _gates(p,q)

func _advance(dt:float,stick:Vector2,running:bool)->void:
    now+=dt
    elapsed+=dt
    shown=move_toward(shown,1.0 if requested_gates else 0.0,dt/SUMMON)
    crouch=move_toward(crouch,0.0,dt*4.8)
    var bob:=0.026*sin(now*1.93)
    match mode:
        CREATION:
            hovering=1.0
            camera_mix=1.0
            motion=0.0
            position=Vector3.UP*(TOP+FLOAT+bob)
            facing=0.0
        DESCENT:
            var k:=elapsed/LAND
            hovering=1.0-easing(k*1.25)
            camera_mix=1.0-easing(k)
            position=Vector3.UP*(TOP+hovering*(FLOAT+bob))
            facing=lerp_angle(start_facing,wrapf(yaw+PI,-PI,PI),easing((k-.01)/.81))
            crouch=0.75*maxf(0,sin(clampf((k-0.66)/0.34,0,1)*PI))
            if elapsed>=LAND:
                mode=EXPLORE
                position=Vector3.UP*TOP
                camera_mix=0.0
                elapsed=0.0
                event_id+=1
        EXPLORE:
            _exploration(dt,stick,running)
        ASCENT:
            var k:=elapsed/RISE
            var along:=easing((k-0.015)/0.55)
            var pos:=first_step*(1.0-along)
            camera_mix=easing((k-0.12)/0.88)
            hovering=easing((k-0.50)/0.45)
            var lift:=0.0
            if manual_return:
                lift=sin(along*PI)*0.92+altitude*(1.0-along)
            else:
                step_clock+=pos.distance_to(flat())/1.55
            position=pos+Vector3.UP*(deck(pos.length())+hovering*(FLOAT+bob)+lift)
            if first_step.length()>0.05:
                var turn:=lerp_angle(start_facing,facing_angle(-first_step),easing(k*5.6))
                facing=lerp_angle(turn,0.0,easing((k-0.34)/0.5))
            motion=0.0 if manual_return else smoothstep(0.0,0.12,k)*(1.0-smoothstep(0.39,0.62,k))
            if elapsed>=RISE:
                mode=CREATION
                elapsed=0.0
                on_ground=true
                altitude=0.0
                event_id+=1
        CROSSING:
            var k:=elapsed/TRANSIT
            motion=move_toward(motion,0.0,dt*3.0)
            if not switched:
                position+=radial(current_gate)*dt*1.5*last_side
                position.y=move_toward(position.y,0.0,dt*2.3)
                if k>=0.5:_arrival()
            if k>=1.0:
                mode=EXPLORE
                elapsed=0.0
                event_id+=1
    var radius:=flat().length()
    if radius<=APPROACH or mode in [ASCENT,CREATION,DESCENT]:
        opening=true
    elif radius>CLOSE:
        opening=false
    opened=move_toward(opened,1.0 if opening else 0.0,dt/(0.48 if opening else 0.9))
    # A safety envelope handles teleports, high speed, and low frame rates.
    opened=maxf(opened,1.0-smoothstep(CLEAR,APPROACH,radius))
    light_phase=move_toward(light_phase,1.0 if opening else 0.18,dt*1.7)

func step(dt:float,stick:Vector2=Vector2.ZERO,running:bool=false)->void:
    var left:=minf(dt,0.25)
    while left>0.000001:
        var part:=minf(left,1.0/90.0)
        _advance(part,stick,running)
        left-=part
