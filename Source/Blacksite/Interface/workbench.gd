extends "res://studio/desk.gd"
## Loaded into this session's existing desk. The pack remains authoritative
## for character data, native dialogs, project I/O, scene changes and fits.
var path=""
var rig_menu
var v
var room
var lens
var work=[]
var timebar
var raw_fov:=25.
var painted_fov:=-1.
var connected=false
var layout_visible=false
var last_camera=Vector2.ZERO
var click_origin=Vector2.ZERO
var work_drag=""
var drag_from=0.
func install(s):
    path=get_script().resource_path.get_base_dir()
    var plugin=load(path+"/fit_session.gd")
    if not plugin or not plugin.can_instantiate():return false
    if session.get_script()!=plugin:
        var state={}
        for field in session.get_property_list():
            if field.usage&PROPERTY_USAGE_SCRIPT_VARIABLE:state[field.name]=session.get(field.name)
        session.set_script(plugin)
        for key in state:session.set(key,state[key])
    session.adaptor=path.get_base_dir()+"/Bridge"
    lens=load(path+"/review_lens.gd").new()
    v=load(path+"/plates.gd").new()
    if not v.setup(h,s.home) or not find_chamber():return false
    rig_menu=load(path+"/rig_menu.gd").new()
    rig_menu.setup(self,v)
    for part in ["creation","bones","expressions","motion_view","transport"]:
        var module=load(path+"/"+part+".gd")
        if not module or not module.can_instantiate():return false
        var section=module.new()
        section.setup(self,v)
        if part=="transport":timebar=section
        else:work.append(section)
    connected=true
    h.queue_redraw()
    return true
func find_chamber():
    var image=Image.load_from_file(path+"/Chamber.png")
    if not image or image.is_empty():return false
    var texture=ImageTexture.create_from_image(image)
    for item in g.studio_stage.get_children():
        if not item is MeshInstance3D or not item.mesh is QuadMesh:continue
        var mat=item.get_active_material(0)
        if not mat is ShaderMaterial or not mat.shader or not "uniform int theme" in mat.shader.code:continue
        var code=FileAccess.get_file_as_string("res://studio/stage.gdshader")
        var uniforms="uniform sampler2D console_room: source_color, filter_linear, repeat_disable;\nuniform vec4 console_bounds=vec4(0.,0.,1.,1.);\nuniform vec2 console_look;\nuniform float console_width;\nuniform float console_ground;\nuniform int console_mode;\n"
        var shader=Shader.new()
        shader.code=code.replace("void fragment(){",uniforms+"void fragment(){").replace("ALBEDO=c;",FileAccess.get_file_as_string(path+"/backdrop.gdshaderinc")+"\n ALBEDO=c;")
        mat.shader=shader
        mat.set_shader_parameter("console_room",texture)
        room=mat
        return true
    return false
func align_lens():
    var viewport=[[256,89,924,740],[259,117,977,625],[275,97,953,673],[258,82,955,568]][mode]
    var origin=v.point(viewport[0],viewport[1])
    var size=v.point(viewport[2],viewport[3])
    room.set_shader_parameter("console_bounds",Vector4(origin.x/1600.,origin.y/900.,size.x/1600.,size.y/900.))
    room.set_shader_parameter("console_mode",mode)
    room.set_shader_parameter("console_width",[1.,.45,.75,.94][mode])
    room.set_shader_parameter("console_ground",1. if stage.framing==2 else 0.)
    room.set_shader_parameter("console_look", Vector2(.045*sin(stage.yaw),clampf(.065*stage.tilt,-.03,.03)))
    var cam=g.cam
    var fac=[1.114,1.165,1.046,1.369][mode]
    var mid=origin+size*.5
    if mode==0:mid+=Vector2(-9.,-22.)
    if mode==1:mid+=Vector2(7.,-10.)
    if mode==2:mid+=Vector2(-6.,12.)
    if mode==3:
        mid.y-=9.
        if not live.has_data and stage.framing==2 and clip_name()=="Greeting":
            mid.x-=23.
            fac=1.345
    if stage.framing!=2 and mode!=2:fac=1.04
    if not live.has_data:lens.reset(cam)
    if live.has_data:
        if focus==2:mid=origin+size*.5
        fac=lens.projection(live,cam,focus,fac)
    # Derive coverage directly from the active orbit camera. Zoom and pan
    # still use physical stage units, even for very short imported characters.
    var base_angle=cam.fov if absf(cam.fov-painted_fov)>.00001 else raw_fov
    raw_fov=base_angle
    cam.fov=clampf(rad_to_deg(2.*atan(tan(deg_to_rad(base_angle)*.5)*fac)),4.,110.)
    painted_fov=cam.fov
    var view_span=maxf(.01,stage.current_height)*fac
    if live.has_data or stage.hand_focus:
        var focus_at=lens.focal_point(live,focus) if live.has_data else stage.aim_now
        var distance=absf((cam.global_position-focus_at).dot(cam.global_basis.z))
        view_span=2.*tan(deg_to_rad(cam.fov)*.5)*distance
    cam.h_offset=(800.-mid.x)*view_span/900.
    cam.v_offset=(mid.y-450.)*view_span/900.

func rig_pos(j):
    if connected and mode==3 and not live.has_data and stage.clip==2:
        var modifier=work[3].gesture
        if is_instance_valid(modifier) and modifier.valid and j>=0 and j<modifier.projected.size():
            return modifier.projected[j]
    return super.rig_pos(j)
func set_mode(i):
    if not connected:return super.set_mode(i)
    end_custom()
    if lens:lens.reset(g.cam)
    var before=mode
    if before==3 and i!=3:work[3].close_strip()
    super.set_mode(i)
    preview_visibility()
    layout_visible=false
    if mode==4 or mode!=i:return
    if mode==0:
        h.switch(3)
        stage.frame(2)
        stage.spin(0.)
    if before!=i:work[i].entered()
    timebar.on_mode(i)
    h.queue_redraw()
func eligible():
    return connected and mode in [0,1,2,3] and not on_start and not maker.active and (not showing or (mode!=0 and live.has_data)) and not g.picker_open and not g.iris_open and not g.draft_editor and not g.open_export and not session.busy and not g.quitting and h.modal=="" and stage.show_ui
func draw():
    layout_visible=false
    if not eligible() or panel not in ["","library","options","build","info","creator_actions","output","export"] or (mode==0 and h.page!=3):
        return super.draw()
    layout_visible=true
    h.targets.clear()
    reads.clear()
    handles.clear()
    v.begin(mode)
    align_lens()
    work[mode].paint()
    v.nav()
    if mode!=0:timebar.paint()
    if panel!="":
        h.targets.clear()
        reads.clear()
        handles.clear()
        if panel=="build":rig_menu.panel()
        else:popup()
    else:
        if seconds>0. and caption!="":
            var pos=[[280,776,396],[279,691,371],[291,720,392],[280,595,337]][mode]
            var pad=v.rect(pos[0],pos[1],pos[2],34)
            h.draw_rect(pad,Color("09090bf2"))
            h.draw_rect(Rect2(pad.position,Vector2(3.,pad.size.y)),v.RED)
            ink.center(caption,pad,16,Color("ffc8bc"))
        if mode==2:work[mode].top_layer()
    return true
func footer():
    super.footer()
    if eligible() and mode==0 and h.page!=3 and panel=="":
        v.begin(0)
        work[0].secondary()
        v.nav()
# A saved Creator actor and a custom imported model share the original
# viewport. Keep the creator out of wide, oblique and nonhuman closeups.
var curtain
func preview_visibility():
    var active=live.has_data and showing and mode in [1,2,3] and not maker.active
    if not active:
        if is_instance_valid(curtain):curtain.show()
        curtain=null
        return
    if not is_instance_valid(g.actor._head):return
    var scene=g.actor._head
    while is_instance_valid(scene.get_parent()) and scene.get_parent()!=g:
        scene=scene.get_parent()
    if scene==g or not scene is Node3D or scene==live.model or scene.is_ancestor_of(live.model):return
    if scene.visible:
        if is_instance_valid(curtain) and curtain!=scene:curtain.show()
        curtain=scene
        curtain.hide()

func tick(delta):
    super.tick(delta)
    if not connected:return
    preview_visibility()
    rig_menu.tick(delta)
    if mode<4 and mode>=0 and h.opened and layout_visible:
        timebar.advance(delta)
        work[mode].advance(delta)
func command(id):
    if not connected or mode==4 or maker.active or on_start:return super.command(id)
    if panel=="build" and rig_menu.choose(id):return
    if panel!="":return super.command(id)
    if id in ["build","fitface"]:
        super.command(id)
        if panel=="build":rig_menu.build()
        return
    if id in ["mute","voice_sound"] and rig_menu.has_voice():
        rig_menu.toggle_mute()
        return
    if id=="more" and mode==2 and live.has_data:
        rig_menu.show_editor(rig_menu.path_of_face(),"Controls")
        return
    if mode==2 and id=="more" and not live.has_data:
        set_mode(0)
        h.switch(0)
        stage.frame(0)
        h.queue_redraw()
        return
    if mode==0 and id=="dressing":return super.command("wardrobe")
    if mode==0 and id=="calibrate":
        h.click("ruler")
        return
    if mode==0 and id in ["cael_create","elara_create"]:
        h.hero(1 if id=="cael_create" else 0,true)
        h.switch(3)
        stage.frame(2)
        stage.spin(0.)
        h.queue_redraw()
        return
    if mode<4 and work[mode].action(id):return
    if mode!=0 and timebar.action(id):return
    return super.command(id)
func input(e):
    if not connected:return super.input(e)
    if e is InputEventKey and e.pressed and not e.echo and e.keycode==KEY_F9 and rig_menu.has_voice():
        rig_menu.toggle_mute()
        return true
    if mode<4 and panel=="" and eligible() and (layout_visible or mode==0):
        if e is InputEventMouse:
            h.pos=e.position
        if e is InputEventMouseButton or e is InputEventMouseMotion:
            if timebar.pointer(e):return true
            if work[mode].pointer(e):return true
        if e is InputEventKey and mode>0 and timebar.keypress(e):return true
        if e is InputEventKey and e.pressed and mode>0:
            if work[mode].key(e):return true
    if e is InputEventMouseButton and not e.pressed:end_custom()
    return super.input(e)
func end_custom():
    work_drag=""
    if timebar:timebar.hold=""
func pick(where):
    for it in h.targets:
        if it[0].has_point(where):return str(it[1]).trim_prefix("mw/")
    return ""
func bounds_of(id):
    for it in h.targets:
        if it[1]==id:return it[0]
    return Rect2()

func value(id):
    if live.has_data and id in ["Brow","Blink"]:
        var side="BrowUp" if id=="Brow" else "Blink"
        return (float(live.pose.get(side+"L",0.))+float(live.pose.get(side+"R",0.)))*.5
    return super.value(id)

func change_value(key,amount):
    if live.has_data and key in ["Brow","Blink"]:
        var side="BrowUp" if key=="Brow" else "Blink"
        var request=live.pose.duplicate()
        if live.playing:live.neutral()
        for suffix in ["L","R"]:
            if side+suffix in live.controls:request[side+suffix]=clampf(amount,0.,1.)
        if key=="Brow" and "BrowDown" in request:request.BrowDown=0.
        live.mix_pose(request)
        current_pose=-1
        h.queue_redraw()
        return
    super.change_value(key,amount)
