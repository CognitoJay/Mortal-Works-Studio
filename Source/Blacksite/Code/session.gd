extends Node3D
var main
var bank
var home
var j
var avatar
var lighting
var court
var hud
var sound
var camera:Camera3D
var native:=false
var manual:=false
var stopped:=false
var edit_zoom:=1.0
var edit_tilt:=.086
var edit_pan:=0.
var initial={}
var main_transform
var raw_aspect
var raw_mode
var raw_size
var test_mode:=OS.get_environment("NX_TEST")=="yes"
var status:=""
var life:=0.
var world_name:=""
var banner:=0.
var profile
var effects:=true
var volume:=45.
var sensitivity:=100.
var invert_y:=false
var dirty:=false
var after_change:=0.
var orbiting:=false
var panning:=false
var captured:=false
var page:=0
var old_page:=0
var clean:=false
var quick_light:=false
var paused:=false
var follow_target=-1
var hover_hint=""
var snap_pending:=false
var profile_on:=true
var last_view:=0
var post
var glass
var fullscreen:=false
var composition:=1.
var aim_from:=0.
var aim_left:=0.
var aim_zoom_from:=1.
var deterministic:=false

func script(name_text):
    var source=load(home+"/Code/"+name_text+".gd")
    if not source or not source.can_instantiate():return null
    return source.new()

func setup(studio_scene,stock):
    bank=stock
    home=stock.home
    main=studio_scene
    main_transform=main.actor.transform
    var root=get_window()
    raw_aspect=root.content_scale_aspect
    raw_mode=root.content_scale_mode
    raw_size=root.content_scale_size
    initial={"mode":main.process_mode,"stage":main.studio_stage.visible,"room":main.room.visible,"overlay":main.overlay.visible,"ui":main.ui.visible}
    j=script("journey")
    avatar=script("avatar")
    lighting=script("lighting")
    court=script("court")
    if not j or not avatar or not lighting or not court:return false
    profile=script("profile")
    if not profile:return false
    profile.setup()
    profile_on=not (test_mode and OS.get_environment("NX_PROFILE")!="persist")
    disable_studio()
    lighting.setup(self,bank.worlds)
    if profile_on and not (test_mode and OS.get_environment("NX_FRESH")=="yes"):restore()
    camera=Camera3D.new()
    add_child(camera)
    camera.name="Traveller"
    camera.environment=lighting.scene_env
    camera.near=.033
    camera.far=320.
    camera.current=true
    avatar.bind(main.actor)
    add_child(court)
    court.build(bank,j,camera)
    post=CanvasLayer.new()
    post.layer=14
    post.name="Optics"
    add_child(post)
    glass=ColorRect.new()
    glass.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    glass.mouse_filter=Control.MOUSE_FILTER_IGNORE
    glass.material=bank.material("lens")
    post.add_child(glass)
    glass.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    var overlay=CanvasLayer.new()
    overlay.name="NexusHUD"
    overlay.layer=29
    add_child(overlay)
    hud=script("hud")
    if not hud:return false
    overlay.add_child(hud)
    hud.bind(self)
    root.focus_exited.connect(focus_lost)
    root.close_requested.connect(closing)
    root.min_size=Vector2i(960,600)
    root.msaa_3d=Viewport.MSAA_4X
    if not profile.writable:notice("Local profile could not be read. Saving is paused.")
    if file_sound():
        sound=script("effects")
        add_child(sound)
        sound.setup(self)
    root.title="Mortal Works   /   Celestial Nexus"
    set_process(true)
    sync(.016)
    return true

func disable_studio():
    var root=get_window()
    root.content_scale_mode=Window.CONTENT_SCALE_MODE_CANVAS_ITEMS
    root.content_scale_size=Vector2i(1600,900)
    root.content_scale_aspect=Window.CONTENT_SCALE_ASPECT_EXPAND
    main.process_mode=Node.PROCESS_MODE_DISABLED
    main.overlay.hide()
    main.studio_stage.hide()
    main.room.hide()
    main.actor.visible=true
    native=false
    show()

func _camera():
    var height:float=avatar.height
    var ed:float=j.camera_mix
    var pov:bool=j.first_person and j.mode in [j.EXPLORE,j.CROSSING]
    var orbit_y:float=lerp_angle(j.yaw,j.editor_yaw,ed)
    var easing=smoothstep(0.,.84,aim_left)
    orbit_y+=aim_from*easing
    var distance:float=lerpf(j.distance,height*1.922*lerpf(edit_zoom,aim_zoom_from,easing),ed)
    var elevation:float=lerpf(j.pitch,edit_tilt,ed)
    var at:Vector3=j.position
    var focus:float=.36*(1.-smoothstep(.255,.93,edit_zoom))
    at.y=lerpf(at.y+height*.674,j.TOP+j.FLOAT+height*(.523+focus)+edit_pan,ed)
    var forward:Vector3=Basis(Vector3.UP,orbit_y)*Vector3.BACK
    var eye:=at+distance*(cos(elevation)*forward+sin(elevation)*Vector3.UP)
    if not pov:
        var safe_y:float=j.deck(Vector2(eye.x,eye.z).length())+.223
        if j.flat().length()<3.13:safe_y=maxf(safe_y,.7)
        eye.y=maxf(eye.y,lerpf(safe_y,.974,ed))
    else:
        eye=j.position+Vector3.UP*avatar.head_height
        at=eye-forward*cos(elevation)-Vector3.UP*sin(elevation)
    main.actor.visible=not pov
    camera.global_position=eye
    var side=forward.cross(Vector3.UP).normalized()
    camera.look_at(at-side*ed*distance*.121*composition,Vector3.UP)
    camera.fov=lerpf(78. if pov else 60.,39.9,ed)
    camera.h_offset=0.
    if j.mode==j.CROSSING:camera.fov+=sin(j.elapsed*PI/j.TRANSIT)*12.

func sync(dt:float):
    if native:return
    avatar.animate(j)
    aim_left=maxf(0.,aim_left-dt)
    composition=move_toward(composition,0. if clean else 1.,dt*3.5)
    _camera()
    lighting.update(j,camera,court)
    court.update(j,dt)
    var travel:float=clampf(j.elapsed/j.TRANSIT,0.,1.) if j.mode==j.CROSSING else 0.
    post.visible=effects or travel>0.
    glass.material.set_shader_parameter("travel",travel)
    glass.material.set_shader_parameter("tone",court.rgb(bank.worlds.sigil(j.destination if travel>0. else j.world)))
    glass.material.set_shader_parameter("focus",j.camera_mix)
    glass.material.set_shader_parameter("grade",1. if effects else 0.)
    glass.material.set_shader_parameter("pulse",j.elapsed/j.RISE if effects and j.mode==j.ASCENT else 0.)
    if hud:hud.refresh()

func simulate(dt:float,stick:=Vector2.ZERO,fast:=false):
    var before:int=j.mode
    var prev:int=j.world
    if quick_light:stick=Vector2.ZERO
    j.leg_scale=avatar.stride
    j.step(dt,stick,fast)
    if j.world!=prev:
        lighting.active=j.world
        banner=2.3
        world_name=bank.worlds.title(j.world)
        follow_target=-1
        mark()
    if before!=j.mode or last_view!=j.mode:
        mode_changed()
        last_view=j.mode
    sync(dt)

func _process(dt:float):
    if not j or not camera or not court or stopped:return
    if not deterministic:advance_interface(dt)
    if manual or native or paused:return
    var stick=input_direction() if not quick_light else Vector2.ZERO
    simulate(dt,stick,Input.is_physical_key_pressed(KEY_SHIFT))

func file_sound():
    return FileAccess.file_exists(home+"/Code/effects.gd")

func number(data,key,default_value:float,lo:float,hi:float):
    var v=data.get(key,default_value)
    if (v is float or v is int) and is_finite(v):return clampf(v,lo,hi)
    return default_value

func restore():
    var data=profile.read()
    if data.is_empty():return
    j.world=int(number(data,"world",0.,0.,8.))
    j.requested_gates=bool(data.get("gates",true))
    j.shown=float(j.requested_gates)
    j.distance=number(data,"distance",4.37,1.66,10.6)
    lighting.read(data.get("lights",[]))
    var lamps=data.get("active_lights",[])
    if lamps is Array and lamps.size()==9:
        for w in 9:
            if lamps[w] is bool:lighting.enabled[w]=lamps[w]
    lighting.active=j.world
    lighting.lock_camera=bool(data.get("follow",false))
    court.polished=bool(data.get("reflections",true))
    effects=bool(data.get("effects",true))
    volume=number(data,"volume",45.,0.,100.)
    sensitivity=number(data,"mouse",100.,25.,220.)
    invert_y=bool(data.get("inverted",false))
    if profile.valid_actor(data.get("actor"),main.state):
        main.state=data.actor.duplicate(true)
        main.apply_state()
        main.past.clear()
        main.future.clear()

func save_profile(show_toast:=true):
    if not profile_on:return false
    var ok=profile.write(self)
    if ok:dirty=false
    if show_toast or not ok:notice("Nexus session saved" if ok else "Could not write the local profile")
    if not ok:after_change=45.
    return ok

func closing():
    if is_instance_valid(profile) and profile_on:save_profile(false)
    mouse(false)

func notice(label:String):
    status=label
    life=2.4
    if hud:hud.queue_redraw()

func mark():
    dirty=true
    after_change=.73

func focus_lost():
    if not test_mode and not native and is_instance_valid(j) and captured:
        pause_menu(true)
    orbiting=false
    panning=false
    if hud:hud.cancel_drag()

func mouse(enable:bool):
    if captured==enable:return
    captured=enable
    if not test_mode:
        Input.mouse_mode=Input.MOUSE_MODE_CAPTURED if enable else Input.MOUSE_MODE_VISIBLE
    orbiting=false
    panning=false

func pause_menu(enable:bool):
    if not j or native:return
    if enable:
        quick_light=false
        clean=false
    paused=enable
    mouse(not enable and j.exploring())
    if hud:hud.cancel_drag()
    if sound:sound.mute(paused)
    if hud:hud.refresh()

func advance_interface(dt:float):
    if life>0:life=maxf(0.,life-dt)
    if banner>0:banner=maxf(0.,banner-dt)
    if dirty and profile_on and not manual:
        after_change-=dt
        if after_change<=0. and not hud.dragging():save_profile(false)
    if native:
        hud.visible=not main.atelier.desk.on_start and not main.atelier.desk.showing and main.atelier.modal=="" and main.atelier.stage.show_ui and main.atelier.desk.mode==0
        hud.refresh()
        return
    if paused:hud.refresh()
    if sound and not manual:sound.update(dt)

func mode_changed():
    if j.edit():
        if page==3:page=0
        quick_light=false
        clean=false
        mouse(false)
        j.editor_yaw=0.
        hud.cancel_drag()
    elif j.mode==j.ASCENT:
        quick_light=false
        mouse(false)
        reset_view()
    elif j.mode==j.DESCENT:
        life=0.
        clean=false
        quick_light=false
        mouse(not paused)
    elif j.exploring():
        mouse(not paused and not quick_light)
    elif j.mode==j.CROSSING:
        life=0.
        hud.cancel_drag()
    if sound:sound.changed(j.mode)

func input_direction()->Vector2:
    var x=int(Input.is_physical_key_pressed(KEY_D) or Input.is_key_pressed(KEY_RIGHT))-int(Input.is_physical_key_pressed(KEY_A) or Input.is_key_pressed(KEY_LEFT))
    var z=int(Input.is_physical_key_pressed(KEY_S) or Input.is_key_pressed(KEY_DOWN))-int(Input.is_physical_key_pressed(KEY_W) or Input.is_key_pressed(KEY_UP))
    return Vector2(x,z)

func reset_view():
    aim_left=0.
    edit_zoom=1.
    edit_tilt=.086
    edit_pan=0.
    j.editor_yaw=0.

func advance():
    if j.edit():
        if hud:hud.cancel_drag()
        j.leave()
    elif j.exploring():
        j.recall()
    else:return
    mode_changed()
    last_view=j.mode

func edit_actor(id:String):
    if not j.edit() or native:return
    if id=="hero0" and avatar.rig.female or id=="hero1" and not avatar.rig.female:return
    avatar.clear()
    var a=main.atelier
    if id.begins_with("hero"):
        var who=int(id.right(1))
        a.hero(who,true)
    elif id.begins_with("dye"):
        var k=int(id.trim_prefix("dye"))
        var rgb_value=Color(hud.DYES[k])
        main.remember()
        main.state.hair_hsv=[roundi(rgb_value.h*360.),roundi(rgb_value.s*100.),roundi(rgb_value.v*100.)]
        main.repaint()
    elif id in ["undo","redo"] or id.begins_with("cloth") or id.begins_with("hair") or id.begins_with("race"):
        a.click(id)
    elif id=="resetbody":
        main.remember()
        for i in 6:
            main.state.body[i]=50
            main.actor.body(i,50.)
    avatar.refresh()
    main.overlay.hide()
    main.studio_stage.hide()
    main.room.hide()
    main.actor.visible=true
    mark()
    sync(0.)

func begin_adjust(id:String):
    if id.begins_with("body"):main.remember()

func adjust(id:String,v:float):
    if id.begins_with("body"):
        var i=int(id.right(1))
        avatar.clear()
        main.state.body[i]=clampi(roundi(v),1,100)
        main.actor.body(i,main.state.body[i])
        avatar.refresh()
    elif id.begins_with("light"):
        lighting.change(int(id.right(1)),roundf(v))
    elif id=="volume":
        volume=clampf(roundf(v),0.,100.)
    elif id=="sense":
        sensitivity=clampf(roundf(v),25.,220.)
    mark()
    sync(0.)

func open_light():
    if paused:return
    if j.edit():
        page=old_page if page==2 and old_page!=2 else 2
        clean=false
    elif j.exploring():
        quick_light=not quick_light
        clean=false
        mouse(not quick_light)
    hud.cancel_drag()
    hud.refresh()

func can_return():
    var a=main.atelier
    var d=a.desk
    return d.mode==0 and not d.session.busy and not d.session.dialog_active and not d.showing and not d.on_start and a.modal=="" and not main.draft_editor and not main.picker_open and not main.iris_open and not main.open_export and not d.maker.active and not main.quitting

func toggle_studio():
    if paused or not j.edit():return
    hud.cancel_drag()
    mouse(false)
    clean=false
    if not native:
        if profile_on and dirty:save_profile(false)
        avatar.clear()
        var root=get_window()
        root.content_scale_mode=raw_mode
        root.content_scale_size=raw_size
        root.content_scale_aspect=raw_aspect
        post.hide()
        court.reflection.render_target_update_mode=SubViewport.UPDATE_DISABLED
        hide()
        main.actor.transform=main_transform
        main.studio_stage.visible=initial.stage
        main.overlay.visible=initial.overlay
        main.ui.visible=initial.ui
        main.room.visible=initial.room
        main.actor.visible=true
        main.cam.current=true
        main.process_mode=initial.mode
        main.atelier.desk.on_start=false
        main.atelier.desk.set_mode(0)
        main.atelier.stage.show_ui=true
        main.atelier.switch(2 if page==1 else 3)
        main.atelier.stage.frame(2)
        main.atelier.queue_redraw()
        native=true
        get_window().title="Mortal Works   /   Studio   /   F8 to return"
        if sound:sound.mute(true)
    elif can_return():
        main.atelier.stage.stop_motion()
        main.atelier.desk.clear_rotations()
        main.atelier.stage.breathing=false
        disable_studio()
        main.actor.rig.shape(main.actor._proportions)
        avatar.refresh()
        camera.current=true
        hud.show()
        sync(.016)
        get_window().title="Mortal Works   /   Celestial Nexus"
        notice("Back on the dais")
        mark()
        if sound:sound.mute(false)
    else:
        main.atelier.desk.tell("Close dialogs and return to Create before pressing F8.",2.4)
    hud.refresh()

func toggle_gates():
    j.toggle()
    mark()
    follow_target=-1
    if sound:sound.summon(j.requested_gates)
    if j.exploring():notice("Arches summoned" if j.requested_gates else "Arches hidden")
    hud.refresh()

func select_gate(slot:int):
    if not j.requested_gates:toggle_gates()
    follow_target=slot
    var old:float=j.editor_yaw+aim_from*smoothstep(0.,.84,aim_left)
    aim_zoom_from=edit_zoom
    aim_left=.84
    j.editor_yaw=-j.angle(slot)
    aim_from=wrapf(old-j.editor_yaw,-PI,PI)
    edit_zoom=1.137
    notice("Leave the dais and walk forward to enter")
    sync(0.)

func screenshot():
    if snap_pending:return
    snap_pending=true
    hud.hide()
    await get_tree().process_frame
    await RenderingServer.frame_post_draw
    var picture=get_viewport().get_texture().get_image()
    var dir=profile.directory+"/Photos"
    DirAccess.make_dir_recursive_absolute(dir)
    var key=Time.get_datetime_string_from_system().replace(":","-")
    var filename=dir+"/"+bank.worlds.key(j.world)+"_"+key+"_"+str(Time.get_ticks_msec()%1000)+".png"
    var ok=picture and picture.save_png(filename)==OK
    hud.show()
    snap_pending=false
    if not clean:notice("Saved in Nexus / Photos" if ok else "Could not save photo")

func action(id:String):
    if id=="" or id=="panel":return
    if sound and id not in ["gates","leave","home","quit"]:sound.play_clip("click",.213)
    if id=="leave":advance()
    elif id=="studio":toggle_studio()
    elif id=="gates":toggle_gates()
    elif id=="light":open_light()
    elif id=="clean":clean=not clean
    elif id=="save":save_profile()
    elif id=="shot":screenshot()
    elif id=="camera":reset_view()
    elif id=="pause":pause_menu(true)
    elif id=="resume":pause_menu(false)
    elif id=="home":
        pause_menu(false)
        if j.exploring():advance()
    elif id=="quit":
        closing()
        get_tree().quit()
    elif id=="photos":
        var dir=profile.directory+"/Photos"
        DirAccess.make_dir_recursive_absolute(dir)
        if not test_mode:OS.shell_open(dir)
    elif id=="dais":
        lighting.enabled[j.world]=not lighting.enabled[j.world]
        mark()
        sync(0.)
    elif id=="lock":
        lighting.lock_camera=not lighting.lock_camera
        mark()
    elif id=="link":
        lighting.apply_all()
        mark()
        notice("Light copied to all nine worlds")
    elif id=="polish":
        court.polished=not court.polished
        mark()
    elif id=="invert":
        invert_y=not invert_y
        mark()
    elif id=="fullscreen":
        fullscreen=not fullscreen
        get_window().mode=Window.MODE_FULLSCREEN if fullscreen else Window.MODE_WINDOWED
    elif id=="effects":
        effects=not effects
        sync(0.)
        mark()
    elif id.begins_with("tab"):
        page=int(id.right(1))
        if page!=2:old_page=page
        clean=false
    elif id.begins_with("preset"):
        lighting.preset(int(id.right(1)))
        mark()
    elif id.begins_with("aim"):
        select_gate(int(id.right(1)))
    else:edit_actor(id)
    if hud:hud.refresh()

func _key(e:InputEventKey):
    var k=e.keycode
    if k==KEY_NONE:k=e.physical_keycode
    if e.echo or not e.pressed:return false
    if native:
        if k==KEY_F8:
            toggle_studio()
            return true
        return false
    if k==KEY_F11 or (k==KEY_ENTER and e.alt_pressed):
        action("fullscreen")
        return true
    if k==KEY_ESCAPE:
        if clean:clean=false
        elif quick_light:open_light()
        else:pause_menu(not paused)
        return true
    if paused:return false
    if e.ctrl_pressed or e.meta_pressed:
        match k:
            KEY_S:save_profile()
            KEY_Z:edit_actor("redo" if e.shift_pressed else "undo")
            KEY_Y:edit_actor("redo")
            _:return false
        return true
    if e.alt_pressed:return false
    match k:
        KEY_Q:toggle_gates()
        KEY_TAB:advance()
        KEY_L:open_light()
        KEY_SPACE:
            if not quick_light:j.jump()
        KEY_F:
            if j.exploring() and not quick_light:j.first_person=not j.first_person
        KEY_R:
            if j.edit():reset_view()
            elif j.exploring() and not quick_light:j.recall()
        KEY_H:
            if not quick_light:clean=not clean
        KEY_P:screenshot()
        KEY_F8:toggle_studio()
        KEY_M:
            if j.edit():action("tab3")
        KEY_1,KEY_2,KEY_3,KEY_4:
            if j.edit():action("tab"+str(k-KEY_1))
        _:return false
    return true

func _button(e:InputEventMouseButton):
    if native and not hud.visible:return false
    if e.button_index==MOUSE_BUTTON_LEFT:
        if not e.pressed:
            orbiting=false
            if hud.dragging() or not hud.down.is_empty():
                hud.release(e.position)
                return true
        elif not captured and hud.press(e.position):return true
    if native or paused:return false
    if e.button_index==MOUSE_BUTTON_RIGHT and not e.pressed:panning=false
    if not captured and hud.contains(e.position):return true
    if not quick_light and e.pressed:
        if e.button_index in [MOUSE_BUTTON_WHEEL_UP,MOUSE_BUTTON_WHEEL_DOWN]:
            var amt=-1. if e.button_index==MOUSE_BUTTON_WHEEL_UP else 1.
            if j.edit():
                edit_zoom=clampf(edit_zoom*exp(.095*amt),.248,3.45)
                edit_pan=clampf(edit_pan,-.75,.92)
            elif j.exploring() and not j.first_person:
                j.distance=clampf(j.distance+.315*amt,1.66,10.6)
                mark()
            return true
        if j.edit():
            if e.button_index==MOUSE_BUTTON_LEFT:orbiting=true
            if e.button_index==MOUSE_BUTTON_RIGHT:panning=true
            if e.double_click:reset_view()
        elif j.exploring():mouse(true)
    return true

func _motion(e:InputEventMouseMotion):
    if not captured and hud.visible:
        var handled=hud.motion(e.position)
        if handled:return true
    if native or paused or quick_light:return false
    var d=e.screen_relative if not e.screen_relative.is_zero_approx() else e.relative
    d*=sensitivity*.01
    if invert_y:d.y=-d.y
    if orbiting and j.edit():
        j.editor_yaw+=aim_from*smoothstep(0.,.84,aim_left)
        aim_left=0.
        j.editor_yaw=wrapf(j.editor_yaw-d.x*.005,-PI,PI)
        edit_tilt=clampf(edit_tilt+d.y*.004,-.72,1.16)
        follow_target=-1
    if panning and j.edit():edit_pan=clampf(edit_pan+d.y*.002*edit_zoom,-.75,.92)
    if captured and j.exploring():j.look(d)
    return true

func _input(event:InputEvent):
    if not hud or not j or stopped:return
    var caught=false
    if event is InputEventKey:caught=_key(event)
    elif event is InputEventMouseButton:caught=_button(event)
    elif event is InputEventMouseMotion:caught=_motion(event)
    if caught:get_viewport().set_input_as_handled()
