extends "../Code/session.gd"
## Keep Studio, scene simulation, settings and travel in the original controller.
## Mouse movement supplies an ordinary steering vector to the same integrator.
const NONE=0
const MENU=1
const STEER=2
var drawer:=0
var free_pointer:=false
var drag_view:=false
var floor_hold:=false
var steer_pad:=Vector2.ZERO
var look_pad:=Vector2.ZERO
var cruise:=false
var sprinting:=false
var going:=false
var waypoint:=Vector3.ZERO
var target_gate:=-1
var request_page:=-1
var want_native:=false
var view_pos:=Vector2.ZERO
var show_mouse_hint:=0.
var studio_theme
func script(name_text):
    if name_text=="hud":
        var custom=load(home+"/Interface/hud.gd")
        if not custom or not custom.can_instantiate():return null
        return custom.new()
    return super.script(name_text)

func setup(studio_scene,stock):
    if not super.setup(studio_scene,stock):return false
    studio_theme=load(home+"/Interface/studio_theme.gd").new()
    if not hud.image_ok or not studio_theme.attach(self):
        push_error("Could not bind the Blacksite interface to this Studio pack")
        return false
    sync(0.)
    return true

func start_studio():
    if not native:toggle_studio()
    if not native:return false
    main.atelier.desk.set_mode(4)
    main.atelier.queue_redraw()
    get_window().title="Mortal Works   /   Blacksite Studio"
    return main.atelier.desk.mode==4
func can_return():
    return super.can_return() and main.atelier.desk.panel==""

func _camera():
    super._camera()
    if not native and j.camera_mix>.001 and composition>.001:
        camera.global_rotate(camera.global_basis.y,atan(-.006*composition*j.camera_mix))

func halt():
    cruise=false
    going=false
    target_gate=-1
    floor_hold=false
    steer_pad=Vector2.ZERO
    look_pad=Vector2.ZERO
    drag_view=false
    if is_instance_valid(hud):hud.cancel_drag()

func mouse(enable:bool):
    super.mouse(enable and not free_pointer and drawer==NONE)

func focus_lost():
    halt()
    if not test_mode and not native and j and j.exploring() and not paused and not quick_light:
        pause_menu(true)
    super.focus_lost()

func pause_menu(enable:bool):
    if enable:
        halt()
        drawer=NONE
    super.pause_menu(enable)

func advance():
    halt()
    drawer=NONE
    super.advance()

func mode_changed():
    if j.mode in [j.CROSSING,j.ASCENT,j.CREATION,j.DESCENT]:
        halt()
        drawer=NONE
    super.mode_changed()
    if j.edit():
        free_pointer=false
        sprinting=false
        if request_page>=0:
            page=request_page
            request_page=-1
        if want_native:
            want_native=false
            toggle_studio.call_deferred()
    elif j.exploring() and free_pointer:
        show_mouse_hint=3.2

func menu(which:int):
    if native or paused or not(j.edit() or j.exploring()):return
    halt()
    if which!=NONE:
        clean=false
        quick_light=false
        life=0.
        if which==STEER and j.exploring():free_pointer=true
    drawer=which
    orbiting=false
    panning=false
    mouse(which==NONE and j.exploring() and not quick_light)
    if hud:hud.refresh()

func open_light():
    halt()
    drawer=NONE
    super.open_light()

func go_tab(n:int):
    menu(NONE)
    if j.edit():
        action("tab"+str(n))
        clean=false
    elif n==2:open_light()
    else:
        request_page=n
        advance()

func _process(dt:float):
    if stopped or not j or not camera or not court:return
    if native or paused or manual:
        super._process(dt)
        return
    user_motion(dt)
    super._process(dt)

func user_motion(dt:float):
    show_mouse_hint=maxf(0.,show_mouse_hint-dt)
    if drawer==STEER:
        if look_pad.length()>.025:
            if j.edit():
                aim_left=0.
                follow_target=-1
                j.editor_yaw=wrapf(j.editor_yaw-look_pad.x*dt*2.2,-PI,PI)
                edit_tilt=clampf(edit_tilt+look_pad.y*dt*1.32,-.72,1.16)
            else:
                var motion=look_pad*dt*744.*sensitivity*.01
                if invert_y:motion.y=-motion.y
                j.look(motion)
        if j.edit():
            if absf(steer_pad.x)>.03:edit_zoom=clampf(edit_zoom*exp(steer_pad.x*dt*1.25),.248,3.45)
            if absf(steer_pad.y)>.03:edit_pan=clampf(edit_pan-steer_pad.y*dt*.65,-.75,.92)
    elif floor_hold and free_pointer and j.exploring() and not quick_light and not drag_view:
        walk_to(view_pos)

func input_direction()->Vector2:
    if drawer==MENU:return Vector2.ZERO
    var keys=super.input_direction()
    if keys.length_squared()>0.:
        cruise=false
        going=false
        return keys
    if steer_pad.length()>.02:return steer_pad.limit_length(1.)
    if cruise:return Vector2.UP
    if going:
        var delta=waypoint-j.flat()
        if delta.length()<.105:
            going=false
            j.velocity=Vector3.ZERO
            return Vector2.ZERO
        var local=Basis(Vector3.UP,-j.yaw)*delta.normalized()
        var brake=clampf(sqrt(34.*delta.length())/(j.RUN if sprinting else j.WALK),.154,1.)
        return Vector2(local.x,local.z)*brake
    return Vector2.ZERO

func simulate(dt:float,stick:=Vector2.ZERO,fast:=false):
    if drawer==MENU and j.exploring():
        stick=Vector2.ZERO
        j.velocity=Vector3.ZERO
    super.simulate(dt,stick,fast or (sprinting and free_pointer))

# Raycast the raised, stepped dais before testing the outer floor. At low
# viewing angles a click at the centre projects metres beyond it on a flat plane.
func deck_hit(start:Vector3,ray:Vector3,ground:float)->float:
    var o=Vector2(start.x,start.z)
    var dir=Vector2(ray.x,ray.z)
    var a=dir.length_squared()
    if a<.000001:return maxf(0.,(j.deck(o.length())-start.y)/ray.y)
    var b=o.dot(dir)
    var d=b*b-a*(o.length_squared()-3.18*3.18)
    if d<0.:return ground
    var root=sqrt(d)
    var near_d=maxf(0.,maxf((-b-root)/a,(j.TOP-start.y)/ray.y))
    var far_d=minf(ground,(-b+root)/a)
    if far_d<near_d:return ground
    var count=maxi(1,ceili((far_d-near_d)*sqrt(a)/.056))
    var left=near_d
    for i in range(count+1):
        var right=lerpf(near_d,far_d,float(i)/count)
        if start.y+ray.y*right<=j.deck((o+dir*right).length())+.00001:
            for k in 11:
                var mid=(left+right)*.5
                if start.y+ray.y*mid<=j.deck((o+dir*mid).length()):right=mid
                else:left=mid
            return right
        left=right
    return ground

func walk_to(pos:Vector2):
    if not free_pointer or not j.exploring() or quick_light:return false
    var start=camera.project_ray_origin(pos)
    var ray=camera.project_ray_normal(pos)
    var best=INF
    var found=false
    var site=Vector3.ZERO
    var slot=-1
    if ray.y<-.0001:
        var d=-start.y/ray.y
        if d>0:
            d=deck_hit(start,ray,d)
            var ground=start+ray*d
            ground.y=0.
            best=d
            site=ground.limit_length(j.EDGE)
            found=true
    if j.requested_gates and j.shown>.84:
        for i in j.PORTALS:
            # The entry door fades between the camera and the character. A
            # click through that invisible surface belongs to the new world.
            var arch_view=court.arches[i]
            if arch_view.intersects or not arch_view.piece.visible or arch_view.alpha<.45:continue
            var norm=j.radial(i)
            var cos_t:float=ray.dot(norm)
            if absf(cos_t)<.001:continue
            var arch=j.anchor(i)
            var t:float=(arch-start).dot(norm)/cos_t
            if t<=.02 or t>best+.03:continue
            var hit=start+ray*t-arch
            if hit.y<-.026 or hit.y>4.85 or absf(hit.dot(j.right_of(norm)))>1.86:continue
            var side:float=(j.flat()-arch).dot(norm)
            if j.route_lock==i and (j.flat()-arch).length()<2.24:
                site=arch-norm*2.65
                notice("Move clear, then click the arch again")
            else:
                var direction=arch-j.flat()
                if direction.length()<.02:direction=norm if side<=0 else -norm
                site=arch+direction.normalized()*1.15
            best=t
            found=true
            slot=i
    if not found:return false
    waypoint=site
    target_gate=slot
    cruise=false
    going=(j.flat()-site).length()>.108
    show_mouse_hint=0.
    return true

func control(id:String):
    if id=="controls":
        menu(NONE if drawer!=NONE else MENU)
    elif id=="cmd_back":menu(MENU)
    elif id=="cmd_exit":menu(NONE)
    elif id=="cmd_drive":menu(STEER)
    elif id.begins_with("cmd_tab"):
        go_tab(int(id.right(1)))
    elif id=="cmd_play":
        free_pointer=true
        advance()
    elif id=="cmd_native":
        menu(NONE)
        if j.edit():toggle_studio()
        else:
            want_native=true
            advance()
    elif id=="cmd_mouse":
        free_pointer=true
        menu(NONE)
        show_mouse_hint=3.5
    elif id=="cmd_capture":
        free_pointer=false
        menu(NONE)
    elif id=="cmd_jump":
        if drawer==MENU:menu(NONE)
        j.jump()
    elif id=="cmd_walk":
        cruise=not cruise
        going=false
        steer_pad=Vector2.ZERO
    elif id=="cmd_stop":
        halt()
        j.velocity=Vector3.ZERO
    elif id=="cmd_run":
        sprinting=not sprinting
        free_pointer=true
        mouse(false)
    elif id=="cmd_view":
        if j.exploring():j.first_person=not j.first_person
        else:reset_view()
    elif id in ["cmd_near","cmd_far"]:
        var delta=-1. if id=="cmd_near" else 1.
        if j.edit():edit_zoom=clampf(edit_zoom*exp(.161*delta),.248,3.45)
        elif not j.first_person:
            j.distance=clampf(j.distance+delta*.56,1.66,10.6)
            mark()
    elif id=="cmd_look":
        if j.edit():reset_view()
        else:
            j.yaw=wrapf(j.facing-PI,-PI,PI)
            j.pitch=.093
            j.distance=4.37
    elif id=="cmd_photo":
        menu(NONE)
        screenshot()
    elif id=="cmd_detail":
        menu(NONE)
        clean=true
        if j.exploring():
            free_pointer=true
            mouse(false)
    elif id=="cmd_pause":
        menu(NONE)
        pause_menu(true)
    elif id=="cmd_gate":
        if target_gate>=0:halt()
        toggle_gates()
    elif id=="cmd_copy":
        menu(NONE)
        save_profile()
    elif id=="cmd_light":
        menu(NONE)
        open_light()
    elif id.begins_with("cmd_"):
        var task=id.trim_prefix("cmd_")
        if task in ["undo","redo","save","photos","fullscreen","camera","volume","invert","polish","effects","resetbody"]:
            if task in ["undo","redo","save","photos","resetbody"]:menu(NONE)
            super.action(task)
    if hud:hud.refresh()

func action(id:String):
    if id=="resume_x":id="resume"
    if id=="controls" or id.begins_with("cmd_") or id.begins_with("theme"):
        if sound:sound.play_clip("click",.172)
        control(id)
        return
    if id=="leave" and j.edit():free_pointer=true
    if id=="home":halt()
    if id=="gates" and target_gate!=-1:halt()
    super.action(id)

func _key(e:InputEventKey):
    if native or paused:return super._key(e)
    if e.pressed and not e.echo:
        var k=e.keycode if e.keycode!=KEY_NONE else e.physical_keycode
        if k==KEY_F1 and (j.edit() or j.exploring()):
            menu(NONE if drawer!=NONE else MENU)
            return true
        if drawer!=NONE:
            if k==KEY_ESCAPE:
                menu(NONE)
                return true
            menu(NONE)
        if k==KEY_TAB and j.edit():free_pointer=false
        if k==KEY_Q and target_gate>=0:halt()
        if k==KEY_H and clean:show_mouse_hint=0.
    return super._key(e)

func _button(e:InputEventMouseButton):
    if not hud or native or paused:return super._button(e)
    var left=e.button_index==MOUSE_BUTTON_LEFT
    var right=e.button_index==MOUSE_BUTTON_RIGHT
    if (j.edit() or j.exploring()) and e.pressed and left:
        if clean:
            clean=false
            menu(NONE)
            return true
        if captured:
            menu(MENU)
            return true
    if right and e.pressed and drawer!=NONE:
        menu(NONE)
        return true
    if right and not e.pressed:drag_view=false
    if left and not e.pressed:floor_hold=false
    if drawer!=NONE:
        if left and e.pressed and not hud.contains(e.position):
            menu(NONE)
            return true
        if left:return super._button(e)
        return true
    if j.exploring() and free_pointer and not quick_light and not captured:
        if e.pressed and not hud.contains(e.position):
            if right:
                drag_view=true
                floor_hold=false
                return true
            if left:
                if drag_view:return true
                view_pos=e.position
                floor_hold=walk_to(e.position)
                return true
    return super._button(e)

func _motion(e:InputEventMouseMotion):
    if not native and not paused and j.exploring() and free_pointer and not quick_light:
        view_pos=e.position
        if drag_view and drawer==NONE:
            var d=e.screen_relative if e.screen_relative!=Vector2.ZERO else e.relative
            d*=sensitivity*.01
            if invert_y:d.y=-d.y
            j.look(d)
            return true
        if floor_hold and hud.contains(e.position):floor_hold=false
    return super._motion(e)
