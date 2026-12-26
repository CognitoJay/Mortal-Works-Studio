extends "views.gd"
## One reachable, low-opacity switch opens actual controls, not a keyboard legend.
var pane_used:=Rect2()
func cancel_drag():
    if s:
        s.steer_pad=Vector2.ZERO
        s.look_pad=Vector2.ZERO
    super.cancel_drag()
func update_drag(pos:Vector2):
    if not drag.is_empty() and drag.kind in ["move","look"]:
        var v=(pos-drag.rect.get_center())/(drag.rect.size.x*.413)
        v=Vector2.ZERO if v.length()<.077 else v.limit_length(1.)
        if drag.kind=="move":
            s.cruise=false
            s.going=false
            s.steer_pad=v
        else:s.look_pad=v
    else:super.update_drag(pos)
func release(pos:Vector2):
    if not drag.is_empty() and drag.kind in ["move","look"]:
        cancel_drag()
        return
    super.release(pos)
func compass_button():
    var r=Rect2(size.x-180,17,157,46)
    var on=hot("controls") or s.drawer!=s.NONE
    var light=ironwork.TOP if not on else ironwork.HOT
    # Keep the world visible through the switch at rest.
    draw_colored_polygon(ironwork.edge(r,6),Color("0c060453") if not on else Color("160d09ec"))
    ironwork.wire(ironwork.edge(r,6),Color(ironwork.TOP,.57 if not on else .97),1.1,true)
    var c=r.position+Vector2(23,23)
    symbol("x" if s.drawer!=0 else "menu",c+Vector2.DOWN,Color.BLACK,.94)
    symbol("x" if s.drawer!=0 else "menu",c,light,.94)
    label("CONTROLS" if s.drawer==0 else "CLOSE",r.position.x+42.,r.get_center().y,15,invert,6,107,1,true)
    hit("controls",r)

func action_field(id:String,st:String,r:Rect2,hint:="",key:="",on:=false,available:=true):
    var h=hot(id) and available
    var tone=Color.BLACK if on else ironwork.TOP
    if available:ironwork.button(r,on,h,"key",down==id)
    else:draw_colored_polygon(ironwork.edge(r,5.),Color("251a1299"))
    var fg=Color.BLACK if on else main_ink if available else dim
    var left=r.position.x+17
    if not key.is_empty():
        symbol(key,Vector2(left+9,r.get_center().y),tone if available else Color("8e7761"),.89)
        left+=33.
    var spare=18.
    if not hint.is_empty():
        spare=maxf(43.,extent(hint,13,3)+24.)
        label(hint,r.end.x-spare,r.get_center().y,13,Color.BLACK if on else dim,3,spare-12,2)
    label(st,left,r.get_center().y,17,fg,1,r.end.x-spare-left)
    if available:hit(id,r)

func command_sheet():
    draw_rect(Rect2(Vector2.ZERO,size),Color("05020192"))
    var r=Rect2((size.x-888.)*.5,(size.y-657.)*.5,888.,657.)
    pane_used=r
    panels.append(r)
    var left=r.position.x+30.
    var top=r.position.y
    var active=accent
    ironwork.panel(r,14.,1.,true)
    brand_icon(Rect2(left-2,top+10,58,73))
    label("Controls",left+73,top+46,36,WHITE,4)
    label("CREATOR" if j.edit() else "EXPLORING",left+288,top+45,14,active,8)
    label(world_name(),left+416.,top+45.,21,main_ink,2,347.,2)
    var exit=Rect2(r.end.x-74,top+22,46,46)
    symbol("x",exit.get_center(),active if hot("cmd_exit") else WHITE)
    hit("cmd_exit",exit)
    dash_line(left,top+90,828.,divider)
    label("CREATE",left,top+122,14,active,6)
    for i in 4:
        action_field("cmd_tab"+str(i),PAGES[i],Rect2(left+i*210,top+145,198.,55.),str(i+1),PAGES[i],j.edit() and s.page==i)
    var n=j.edit()
    label("CURRENT WORLD",left,top+234,14,active,6)
    var primary=[
        ["cmd_play","Explore" if n else "Recall to dais","Tab","walk",true],
        ["cmd_gate","Hide arches" if j.requested_gates else "Show arches","Q","gates",false],
        ["cmd_drive","Move and look","","camera",false],
        ["cmd_native","Open Studio","F8","play",false],
        ["cmd_light","Dais lighting","L","light",false],
        ["cmd_view","Centre camera" if n else "Third person" if j.first_person else "First person","R" if n else "F","clean",false]]
    for i in primary.size():
        var it=primary[i]
        action_field(it[0],it[1],Rect2(left+280*(i%3),top+255.+floorf(i/3.)*62.,268.,52.),it[2],it[3],it[4])
    label("SESSION" if n else "TRAVEL",left,top+404,14,active,6)
    var list=[
        ["cmd_undo","Undo","Ctrl Z","undo",not s.main.past.is_empty()],
        ["cmd_redo","Redo","Ctrl Y","redo",not s.main.future.is_empty()],
        ["cmd_save","Save","Ctrl S","save",true]] if n else [
        ["cmd_mouse","Click to walk","","walk",true],
        ["cmd_capture","Mouse look","","camera",true],
        ["cmd_save","Save","Ctrl S","save",true]]
    list.append_array([["cmd_photo","Take photo","P","shot",true],["cmd_detail","Hide interface","H","clean",true],["cmd_photos","Open photos","","next",true],
        ["cmd_fullscreen","Windowed" if s.fullscreen else "Fullscreen","F11","fill",true],["cmd_pause","Options","Esc","pause",true],["cmd_exit","Done","","x",true]])
    for i in list.size():
        var it=list[i]
        action_field(it[0],it[1],Rect2(left+280*(i%3),top+426.+floorf(i/3.)*63.,268.,52.),it[2],it[3],false,it[4])

func pad(base:Vector2,k:String,value:Vector2,title:String,bright:Color):
    var ext=72.
    var r=Rect2(base-Vector2.ONE*ext,Vector2.ONE*ext*2.)
    draw_circle(base,66.,Color("0b0806"))
    ring(base,66.,Color(bright,.84),1.45)
    ring(base,41.,Color(bright,.24))
    for i in 4:
        var d=Vector2.from_angle(i*PI*.5)
        var edge=base+51*d
        draw_polyline(PackedVector2Array([edge+d.orthogonal()*6-d*3,edge+d*4,edge-d.orthogonal()*6-d*3]),bright,1.9,true)
    ironwork.rivet(base+value*49.,16.,bright)
    hit("pad_"+k,r,k)
    label(title,r.position.x-29,r.end.y+16,14,WHITE,6,r.size.x+58,1)

func controls_dock():
    var edit=j.edit()
    var r=Rect2((size.x-840.)*.5,size.y-263.,840.,244.)
    var col=ironwork.TOP
    pane_used=r
    panels.append(r)
    ironwork.panel(r,11.,.977,true)
    var x=r.position.x
    var y=r.position.y
    pad(Vector2(x+103,y+103),"move",s.steer_pad,"ZOOM / PAN" if edit else "MOVE",col)
    pad(Vector2(x+737,y+103),"look",s.look_pad,"ORBIT" if edit else "LOOK",col)
    var row1=[["cmd_near","Zoom in"],["cmd_far","Zoom out"],["cmd_look","Reset view"]] if edit else [["cmd_walk","Stop walk" if s.cruise else "Auto walk"],["cmd_run","Sprint" if s.sprinting else "Walk"],["cmd_jump","Jump"]]
    var row2=[["cmd_play","Explore"],["cmd_light","Lighting"],["cmd_gate","Hide arches" if j.requested_gates else "Arches"]] if edit else [["cmd_play","Recall"],["cmd_view","Third person" if j.first_person else "First person"],["cmd_look","Reset view"]]
    for m in 2:
        var arr=row1 if m==0 else row2
        for i in 3:
            var id=arr[i][0]
            action_field(id,arr[i][1],Rect2(x+195+i*153.,y+23.+54.*m,145.,44.),"","",id=="cmd_run" and s.sprinting or id=="cmd_walk" and s.cruise)
    action_field("cmd_back","Controls",Rect2(x+195,y+135,219,44),"","menu")
    action_field("cmd_exit","Done",Rect2(x+423,y+135,223,44),"","x",true)
    label("Drag the left pad to zoom or pan. Drag the right pad to orbit." if edit else "Drag either pad. Auto walk lets you turn and jump while moving.",x+15,y+219,15,dim,0,810,1)
func pointer_view():
    if s.going:
        var pt=s.waypoint
        pt.y=j.deck(pt.length())+.052
        if not s.camera.is_position_behind(pt):
            var q=s.camera.unproject_position(pt)
            if q.y>60. and q.y<size.y-120. and q.x>34. and q.x<size.x-34.:
                var c=ironwork.TOP
                ring(q,15.,Color("050201bb"),4.)
                ring(q,15.,c,1.6)
                diamond(q,4.5,c)
    var a=Rect2(23,24,366.,58.)
    ironwork.panel(a,6.,.94)
    brand_icon(Rect2(a.position+Vector2(9,5),Vector2(42,47)))
    label(art.title(j.world),a.position.x+61,a.get_center().y,22,WHITE,2,289)
    var slots=[["cmd_gate","Hide arches" if j.requested_gates else "Show arches"],["cmd_drive","Move & look"],["cmd_run","Sprint" if s.sprinting else "Walk"],["cmd_jump","Jump"],["cmd_view","3rd person" if j.first_person else "1st person"],["cmd_light","Light"],["cmd_play","Recall"]]
    var len_bar=slots.size()*154.
    var x=(size.x-len_bar)*.5
    for i in slots.size():
        var t=slots[i]
        var r=Rect2(x+154.*i,size.y-72.,145.,47.)
        action_field(t[0],t[1],r,"","",i==6 or (i==2 and s.sprinting))
    if s.show_mouse_hint>0. and not s.going:
        capsule("Click a floor point or arch to walk     ·     Right drag to look",size.y-116.,WHITE,16)
    elif j.armed and j.flat().length()<6.4:
        capsule("Click the dais to resume creation",size.y-116.,BONE,16)
    if j.proximity!=-1 and j.hint_world!=-1 and j.requested_gates:
        capsule(art.title(j.hint_world),87.,art.gate_light(j.hint_world),19)
    elif s.banner>0 and s.life<=0:
        capsule(s.world_name,119.,art.sigil(j.world),21)

func _draw():
    if not s or not j or not kit or not kit.loaded:return
    theme_start()
    audit_text.clear()
    audit_fit.clear()
    text_bounds.clear()
    targets.clear()
    panels.clear()
    s.hover_hint=""
    if s.native:
        if s.can_return() and s.main.atelier.stage.show_ui:
            if s.main.atelier.desk.layout_visible or (s.main.atelier.desk.mode==0 and s.main.atelier.desk.eligible()):
                var key=Rect2(211.,4.,111.,44.)
                if hot("studio"):ironwork.wire(ironwork.edge(key.grow(-2.),6.),Color("ff9881d6"),1.2,true)
                hit("studio",key)
                return
            var back=Rect2(205.,9.,150.,38.)
            ironwork.button(back,false,hot("studio"))
            label("Nexus",back.position.x+12.,28.,18,main_ink,2,77.,1)
            label("F8",back.end.x-46.,28.,15,dim,3,34.,1)
            hit("studio",back)
        return
    if s.paused:
        overlay_pause()
        if s.life>0.:capsule(s.status,52.,GOLD)
        return
    if s.drawer==s.MENU:
        command_sheet()
        compass_button()
        return
    if s.drawer==s.STEER:
        controls_dock()
        compass_button()
        return
    if s.clean:
        transition()
        return
    if j.edit() or s.quick_light:
        paint_layout(2 if s.quick_light else s.page,s.quick_light)
    elif j.exploring():
        if s.free_pointer:pointer_view()
        else:navigation()
    if j.edit() or j.exploring():
        compass_button()
    if s.life>0.:capsule(s.status,51.,GOLD)
    transition()

func capsule(title:String,y:float,_colour:Color=WHITE,pt:=17):
    var w=minf(size.x-80.,extent(title,pt+2,0)+66.)
    var r=Rect2(roundf((size.x-w)*.5),y-22.,w,44.)
    ironwork.panel(r,6.,.95)
    stamp(title,r,pt,main_ink,1,true,13.)
func overlay_pause():
    draw_rect(Rect2(Vector2.ZERO,size),Color("06020296"))
    var r=Rect2((size.x-530.)*.5,(size.y-690.)*.5,530.,690.)
    panels.append(r)
    ironwork.panel(r,14.,1.,true)
    var x=r.position.x+37.
    var y=r.position.y
    var span=r.size.x-74.
    brand_icon(Rect2(x-4.,y+14.,68.,83.))
    label("Options",x+82.,y+54.,36,main_ink,2)
    var cross=Rect2(x+span-43.,y+28.,44.,48.)
    symbol("x",cross.get_center(),ironwork.TOP if not hot("resume_x") else invert,1.1)
    hit("resume_x",cross)
    dash_line(x,y+108.,span,divider)
    chart("sense","Mouse sensitivity",s.sensitivity,25.,220.,Rect2(x,y+140.,span,50.),"%")
    chart("volume","Sound effects",s.volume,0.,100.,Rect2(x,y+211.,span,50.),"%")
    var values=[s.court.polished,s.invert_y,s.effects,s.fullscreen]
    var items=["Reflections","Invert Y","Lens effects","Fullscreen"]
    for i in 4:
        var bt=Rect2(x+i%2*233.,y+291.+floorf(i*.5)*59.,223.,48.)
        var desc=items[i]+("   On" if values[i] else "   Off")
        highlight(["polish","invert","effects","fullscreen"][i],desc,bt,values[i],false,17)
    dash_line(x,y+428.,span,divider)
    highlight("resume","Resume",Rect2(x,y+458.,span,52.),false,true,22)
    highlight("home" if j.exploring() else "save","Recall to dais" if j.exploring() else "Save session",Rect2(x,y+524.,223.,48.),false,false,17)
    highlight("photos","Open photos",Rect2(x+233.,y+524.,223.,48.),false,false,17)
    highlight("quit","Save and quit",Rect2(x,y+588.,span,49.),false,false,18)
func navigation():
    var c=Vector2(96.,size.y-103.)
    draw_circle(c,68.,Color("0a0706ee"))
    ring(c,68.,ironwork.TOP,1.3)
    ring(c,64.,ironwork.EDGE,1.)
    ring(c,32.,Color("88532887"),1.)
    for i in 8:
        var d=Vector2.from_angle(j.angle(i)+j.yaw-PI*.5)
        var a=c+d*45.
        if j.requested_gates:diamond(a,5.1,art.gate_light(j.target_world(j.world,i)))
        else:diamond(a,3.7,ironwork.STEEL,true)
        if j.proximity==i or s.follow_target==i:ring(a,8.,ironwork.TOP,1.5)
    diamond(c,5.,ironwork.TOP,true)
    var p=j.flat()
    var pos=c+Vector2(p.x,p.z).rotated(j.yaw)*4.05
    draw_colored_polygon(PackedVector2Array([pos+Vector2(0,-8),pos+Vector2(-5,5),pos+Vector2(0,3),pos+Vector2(5,5)]),Color.WHITE)
    var tag=Rect2(23,24,366.,58.)
    ironwork.panel(tag,6.,.94)
    brand_icon(Rect2(tag.position+Vector2(9,5),Vector2(42,47)))
    label(world_name(),tag.position.x+61,tag.get_center().y,22,main_ink,2,289)
    var aimed=j.proximity>=0 and j.hint_world>=0 and j.requested_gates
    if aimed:
        var to=j.anchor(j.proximity)-j.flat()
        aimed=to.normalized().dot(-s.camera.global_basis.z)>-.18
    if aimed:
        var card=Rect2((size.x-379.)*.5,76.,379.,85.)
        ironwork.panel(card,8.,.966)
        label(art.title(j.hint_world),card.position.x+10.,card.position.y+28.,25,main_ink,2,359.,1)
        label("Step away to rearm this arch" if j.route_lock==j.proximity else "Walk through to enter",card.position.x+10.,card.position.y+62.,16,dim,0,359.,1)
    elif s.banner>0. and s.life<=0.:capsule(s.world_name,116.,main_ink,23)
    if j.armed and j.flat().length()<6.3:
        capsule("Step onto the dais to resume creation",size.y-118.,main_ink)
    capsule("WASD   Move      Shift   Run      Q   Arches      F   View      L   Light      Tab   Recall      Click   Controls",size.y-52.,main_ink,16)
