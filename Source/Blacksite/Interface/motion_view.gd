extends "workspace.gd"
const ITEMS=["Idle_loop","Greeting","LookAround"]
const LABELS=["BREATHE","GREETING","LOOK AROUND"]
var key_id=""
var sheet
var samples={}
var art_match=false
var card_cache={}
var costume_key=""
func close_strip():
    if sheet:sheet.dispose()
    key_id=""
    samples={}
var gesture
var start_video=true
var old_time=-1.
var tracker=[]
var old_clip=""
func entered():
    if not is_instance_valid(gesture):
        gesture=load(d.path+"/greeting.gd").new()
        gesture.desk_ref=weakref(d)
        g.actor.rig.add_child(gesture)
    d.clip_offset=0
    old_clip=""
    tracker.clear()
    if not d.live.has_data and d.clip_name()=="Rest":
        d.animate("Greeting")
        d.timebar.seek_to(d.duration()*.5)
    if d.live.has_data:d.clip_offset=maxi(0,d.clip_list().find(d.clip_name())-2)
func title(id):
    var index=ITEMS.find(id)
    return LABELS[index] if index>=0 else str(d.pretty(id)).trim_prefix("•").strip_edges().to_upper()
func ready_card():
    if not sheet:sheet=load(d.path+"/contact.gd").new()
    var state=g.state
    var current=str(d.live.model.get_instance_id() if d.live.has_data else hash([state.id,state.race,state.body,state.face,state.beard,state.hair,state.hair_hsv,state.tone,state.outfit,state.complexion,state.show_cape,state.hands]))
    if current!=costume_key:
        costume_key=current
        card_cache={}
    var id=current+"|"+d.clip_name()
    if id==key_id:return
    key_id=id
    samples={}
    art_match=not d.live.has_data and hero()=="CAEL" and state.outfit==6 and state.race==0 and state.beard==1 and state.hair==0 and state.hair_hsv==[7,37,29] and state.body==[63,64,54,50,57,49] and state.complexion==[12,42,58,0]
    sheet.dispose()
func advance(_delta):
    if not sheet or d.panel!="" or key_id.is_empty() or key_id.get_slice("|",1)!=d.clip_name():return
    if sheet.key!=key_id:
        sheet.init(d,key_id)
        samples=sheet.frames
    sheet.render_one(d)
    if samples.has(4):card_cache[d.clip_name()]=samples[4]
func paint():
    var clip=d.clip_name()
    if old_clip!=clip:
        old_clip=clip
        samples={}
        tracker.clear()
        old_time=-1.
    ready_card()
    camera()
    compass()
    center_frame(clip)
    if d.show_joints:
        d.work[1].skeleton=d.now_rig()
        if d.work[1].skeleton:d.work[1].draw_skeleton()
    trace(clip)
    controls(clip)
func compass():
    v.fixed("mw/compass",36,562,180,79)
    var c=v.point(123,604)
    var r=27.
    var p=c+Vector2(sin(t.yaw)*r*1.47,cos(t.yaw)*r*.47)
    h.draw_circle(p,3.2,Color("fff1cb"))
func center_frame(clip):
    v.dark(239,61,994,18)
    v.dark(239,77,21,575)
    v.dark(1209,77,26,575)
    v.dark(238,647,997,22)
    v.edge(238,61,998,606,22,20,26,23)
    if clip=="Greeting" and actor_name()=="CAEL":v.bevel([[256,79],[584,79],[551,112],[256,112]])
    else:
        v.well(261,80,270,32)
        v.text(actor_name()+"   /   "+title(clip),278,102,22,241,0,v.RED,true)
    if is_equal_approx(float(d.timebar.actual_rate()),1.):v.bevel([[1018,79],[1209,79],[1209,112],[1052,112]])
    else:
        v.well(1056,80,152,31)
        v.text("SPEED   %.2fx" % d.timebar.actual_rate(),1068,102,19,129,2)
    v.touch("mw/rate",1057,80,148,32)
func trace(clip):
    if clip=="Rest" or d.focus!=2:return
    var rig=d.now_rig()
    if not rig:return
    var id=19 if not d.live.has_data else d.live.find_bone("Hand.R")
    if id==null or id<0 or id>=rig.get_bone_count():return
    var wrist=d.rig_pos(id)
    var now=d.time_now()
    if old_time>now or absf(now-old_time)>.16:tracker.clear()
    if absf(now-old_time)>.012:
        tracker.append(wrist)
        while tracker.size()>21:tracker.pop_front()
        old_time=now
    elif not tracker.is_empty():tracker[-1]=wrist
    var screen=v.rect(273,91,920,537)
    var trail=[]
    for world in tracker:
        var point=g.cam.unproject_position(world)
        if screen.has_point(point):trail.append(point)
    if trail.is_empty():return
    var end=trail.back()
    # A paused greeting has a short dashed arc to indicate the wrist's travel.
    if clip=="Greeting" and not d.live.has_data and (trail.size()<3 or end.distance_to(trail[0])<19.):
        var p=end+Vector2(-32,-19)
        var q=p+Vector2(-63,56)
        if not screen.encloses(Rect2(p,q-p).abs()):return
        trail.clear()
        for i in 23:
            var f=i/22.
            trail.append(Vector2(lerpf(q.x,p.x,f),lerpf(p.y,q.y,(1.-f)*(1.-f))))
    if trail.size()<3:return
    for i in range(0,trail.size()-1,2):
        h.draw_line(trail[i],trail[i+1],v.RED,1.58,true)
    for x in [trail.front(),trail.back()]:
        h.draw_circle(x,6.,Color("ff292955"))
        h.draw_circle(x,4.,v.RED)
        h.draw_circle(x,2.,Color.WHITE)
func controls(clip):
    v.dark(1232,61,440,607)
    v.well(1253,79,399,562)
    v.edge(1233,61,439,604,25,24,22,27)
    v.key("mw/pics/open","FROM PICTURES",1260,84,205,52,not start_video,false,18,51)
    v.key("mw/pics/video/open","FROM VIDEO",1467,84,177,52,start_video,true,19,52)
    var list=d.clip_list()
    if list.size()==3:v.part(1257,140,384,43)
    else:
        v.text("CLIPS   /   "+str(list.size()),1274,170,23,171)
        if list.size()>3:
            v.fresh("mw/prev_clips","<",1510,144,55,33,false)
            v.fresh("mw/next_clips",">",1574,144,55,33,false)
    d.clip_offset=clampi(d.clip_offset,0,maxi(0,list.size()-3))
    for i in mini(3,list.size()-d.clip_offset):
        var id=list[d.clip_offset+i]
        var playing=clip==id
        var y=182+i*88
        var r=v.rect(1260,y,382,83)
        v.hit("mw/clip/"+id,r)
        if art_match and id==ITEMS[i] and playing==(i==1):
            v.part(1260,y,382,83)
        else:
            if playing:steel.live_face(r,v.hot(r))
            else:steel.tray(r,v.hot(r))
            var peek=v.rect(1269,y+6,139,70)
            if card_cache.has(id):h.draw_texture_rect(card_cache[id],peek,false)
            elif art_match and id in ITEMS:v.part(1269,y+6,139,70)
            elif samples.has(4):h.draw_texture_rect(samples[4],peek,false)
            elif not d.live.has_data:
                var tex=load("res://studio/previews/"+hero().capitalize()+str([0,1,3][i])+".png")
                if tex:h.draw_texture_rect(tex,v.rect(1306,y+6,69,70),false)
            else:v.label(str(d.clip_offset+i+1),1270,y,123,83,26,Color.BLACK if playing else v.SILVER)
            var center=v.point(1450,y+42)
            h.draw_colored_polygon(PackedVector2Array([center+Vector2(-7,-11),center+Vector2(10,0),center+Vector2(-7,11)]),Color.BLACK if playing else v.RED)
            v.label(title(id),1479,y+2,152,80,21,Color.BLACK if playing else v.RED,playing)
        v.focus(r)
    v.part(1258,440,386,16)
    v.part(1258,456,206,30)
    var pace=d.timebar.actual_rate()
    v.text("%.2fx" % pace,1550,476,24,86,2)
    var amt=inverse_lerp(.1,1.,pace)*.5 if pace<1. else .5+(pace-1.)/6.
    v.pin("mw/speed",1280,504,338,36,amt,false,[1256,1646,490,28,1449,22])
    for i in 5:
        var x=[1263,1341,1418,1495,1573][i]
        v.key("mw/pace"+str(i),["0.1x","0.5x","1x","2x","4x"][i],x,525,68,42,absf(pace-[.1,.5,1.,2.,4.][i])<.001,i==2,19)
    v.part(1260,569,381,15)
    v.key("mw/joints","JOINTS",1260,586,99,45,d.show_joints,false)
    v.fixed("mw/rest",1365,586,90,45)
    v.fixed("mw/to_stage",1462,586,181,45)
func action(id):
    if id.begins_with("still/"):
        d.timebar.pct_seek(int(id.substr(6))/8.)
        return true
    if id=="compass":
        d.command("angle"+str((axis_view()+1)%4))
        return true
    if id in ["prev_clips","next_clips"]:
        d.clip_offset=clampi(d.clip_offset+(3 if id=="next_clips" else -3),0,maxi(0,d.clip_list().size()-3))
        return true
    if id in ["pics/open","pics/video/open"]:start_video=id.contains("video")
    return false
func pointer(e):
    if e is InputEventMouseButton and e.pressed and e.button_index in [4,5] and v.rect(1259,147,385,286).has_point(e.position):
        d.clip_offset=clampi(d.clip_offset+(-1 if e.button_index==4 else 1),0,maxi(0,d.clip_list().size()-3))
        return true
    return false
func draw_strip():
    var fraction=d.timebar.position()
    var cell=roundi(fraction*8.)
    var plate=art_match and d.clip_name()=="Greeting"
    for i in 9:
        var xx=202+i*158
        var r=v.rect(xx,834,157,64)
        v.hit("mw/still/"+str(i),r)
        steel.tray(r,v.hot(r))
        if plate:
            v.part(xx+5,838,149,55)
        elif samples.has(i):
            h.draw_texture_rect(samples[i],r.grow(-3.),false)
        else:
            if samples.has(4):h.draw_texture_rect(samples[4],r.grow(-3.),false,Color(.52,.52,.52,.7))
            k.center("%.2f s" % (i*d.duration()/8.),r,17,v.SILVER)
        if cell==i or v.hot(r):steel.wire(steel.edge(r.grow(-2.),7.),v.FIRE if v.hot(r) else v.RED,1.4,true)
