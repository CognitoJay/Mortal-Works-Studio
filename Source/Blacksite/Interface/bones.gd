extends "workspace.gd"
const POSES=["Rest","Greeting","Idle_loop","LookAround"]
const TOOLS=["PAN","ORBIT","ROTATE JOINT","ZOOM","FIT VIEW"]
const NAMES=["Root","Pelvis","Spine","Chest","Neck","Head","Waist","Hips","L Clavicle","L Shoulder","L Elbow","L Wrist","L Hip","L Knee","L Ankle","L Toe","R Clavicle","R Shoulder","R Elbow","R Wrist","R Hip","R Knee","R Ankle","R Toe"]
const MAP=[[129,744],[128,662],[128,645],[128,624],[128,614],[128,602],[128,635],[128,656],[138,620],[148,623],[154,642],[165,660],[138,663],[140,702],[142,735],[147,746],[115,620],[106,623],[100,642],[89,660],[116,663],[113,702],[111,735],[106,746]]
var map_points=[]
var tool=1
var pivot=Vector2.ZERO
var gizmo=[]
var axis=0
var basis=Vector3.ZERO
var tip=""
var skeleton
var inspected=0
var dial_axis=-1
func entered():
    tool=1
    d.show_joints=true
    var rig=d.now_rig()
    if rig and d.selected_joint<0:
        d.selected_joint=9 if not d.live.has_data and rig.get_bone_count()>9 else maxi(0,rig.find_bone("UpperArm.L"))
        if not d.live.has_data:d.symmetric=false
func joint_name(index):
    if not skeleton or index<0 or index>=skeleton.get_bone_count():return "SELECT A JOINT"
    if not d.live.has_data and index<NAMES.size():return NAMES[index].to_upper()
    return str(d.pretty(skeleton.get_bone_name(index))).to_upper()
func paint():
    skeleton=d.now_rig()
    if skeleton and d.selected_joint>=skeleton.get_bone_count():d.selected_joint=-1
    if skeleton and d.live.has_data and inspected!=skeleton.get_instance_id():
        inspected=skeleton.get_instance_id()
        if d.selected_joint<0:
            for name1 in ["UpperArm.L","Head","Pelvis"]:
                var index=d.live.find_bone(name1)
                if index!=null and index>=0 and index<skeleton.get_bone_count():
                    d.selected_joint=index
                    break
            if d.selected_joint<0 and skeleton.get_bone_count()>0:d.selected_joint=0
    camera()
    anatomy()
    center_frame()
    if d.show_joints and skeleton:draw_skeleton()
    else:gizmo.clear()
    controls()
    if tip!="":
        v.label(tip,284,130,295,31,17,v.SILVER)
        tip=""
func center_frame():
    v.dark(248,61,1003,55)
    v.dark(248,116,13,630)
    v.dark(1236,116,18,630)
    v.dark(246,745,1007,53)
    v.edge(245,61,1011,732,17,56,21,50)
    v.part(266,74,350,42)
    if actor_name()!="CAEL":
        v.well(277,80,226,32)
        v.text(actor_name()+"  /  BODY RIG",282,105,23,213)
    if not skeleton or skeleton.get_bone_count()!=24:
        v.well(1107,85,123,27)
        v.text(str(skeleton.get_bone_count() if skeleton else 0)+" JOINTS",1111,104,20,117,2)
    for i in 5:
        var x=[666,732,799,862,923][i]
        var bounds=v.touch("mw/tool"+str(i),x,66,57,40,false)
        if tool==i and i!=1:steel.wire(steel.edge(bounds.grow(-2),6),v.RED,2.,true)
        if tool!=1 and i==1:
            steel.button(bounds,false,v.hot(bounds))
            ring(bounds.get_center(),12.,v.SILVER)
        if v.hot(bounds):
            tip=TOOLS[i]
            v.focus(bounds)
    v.touch("mw/body_fit",1119,81,107,31)
func ring(p,r,col):
    h.draw_arc(p,r,-.6,4.58,28,col,2.,true)
    var end=p+Vector2(0,-r)
    h.draw_colored_polygon(PackedVector2Array([end+Vector2(3.,-3.),end+Vector2(3.,4.),end-Vector2(4.,0.)]),col)
func anatomy():
    if d.live.has_data:v.touch("mw/map",29,578,194,188)
    else:v.fixed("mw/map",29,578,194,188)
    map_points.clear()
    if not d.live.has_data:
        for i in MAP.size():
            var p=v.point(MAP[i][0],MAP[i][1])
            map_points.append(p)
            if d.selected_joint==i:
                h.draw_circle(p,6.,Color("fd511575"))
                h.draw_circle(p,3.,Color("ffcc86"))
    elif skeleton:
        v.well(36,584,180,176)
        for i in skeleton.get_bone_count():
            var off=d.rig_pos(i)-d.live.center
            var size=d.lens.bounds.size
            var span=maxf(size.y,maxf(size.z if d.lens.oblong else 0.,size.x))
            var p=v.point(126,669)+Vector2(-off.z if d.lens.oblong else off.x,-off.y)*(140./maxf(.01,span))
            map_points.append(p)
            var parent=skeleton.get_bone_parent(i)
            if parent>=0 and parent<i:h.draw_line(p,map_points[parent],v.RED,1.,true)
            h.draw_circle(p,3. if i==d.selected_joint else 1.5,Color.WHITE)
func draw_skeleton():
    var region=v.rect(267,114,933,528) if d.mode==3 else v.rect(262,118,971,625)
    var cam=g.cam
    var screen={}
    var rig=skeleton
    var creator=not d.live.has_data
    gizmo.clear()
    for i in rig.get_bone_count():
        if creator and i in [0,6,7]:continue
        var world=d.rig_pos(i)
        if cam.is_position_behind(world):continue
        var p=cam.unproject_position(world)
        if region.has_point(p):
            screen[i]=p
            d.reads.append([p,i])
    for j in screen:
        var parent=rig.get_bone_parent(j)
        if not screen.has(parent):continue
        var a=screen[parent]
        var b=screen[j]
        h.draw_line(a,b,Color("fe100932"),5.,true)
        h.draw_line(a,b,Color("fb302e"),1.55,true)
    if creator and screen.has(12) and screen.has(20):h.draw_line(screen[12],screen[20],v.RED,1.35,true)
    for i in screen:
        var p=screen[i]
        var hot=p.distance_to(h.pos)<11.
        h.draw_circle(p,9.,Color("ff3b151d"))
        h.draw_circle(p,5.,Color("ff342f90"))
        h.draw_circle(p,3.7 if hot else 2.55,Color("fff4f3"),true,-1.,true)
    var j=d.selected_joint
    if screen.has(j):
        pivot=screen[j]
        if d.mode==1 and region.grow(-46).has_point(pivot):draw_axes(pivot,region)
func draw_axes(p,region):
    var r=39.
    for step in [29.,21.,14.,11.,8.,6.]:h.draw_circle(p,step,Color("ff9c192e"))
    h.draw_circle(p,7.,Color("ffbe5780"))
    h.draw_circle(p,4.7,Color.WHITE,true,-1.,true)
    h.draw_arc(p,r,0.,TAU,70,Color("ff963c"),1.45,true)
    for i in 3:
        var q=[Vector2(55,0),Vector2(0,-53),Vector2(-34,33)][i]
        var col=[Color("ff3333"),Color("a2f11f"),Color("5dcdff")][i]
        if not region.has_point(q+p):q*=.75
        var dir=q.normalized()
        var side=dir.orthogonal()*5.1
        var end=p+q
        h.draw_line(p,end,col,2.1,true)
        h.draw_colored_polygon(PackedVector2Array([end+dir*5.,end-dir*4.+side,end-dir*4.-side]),col)
        gizmo.append([p+q*.36,end+dir*3.])
    var right=p.x<region.end.x-205.
    var top=p.y>region.position.y+102.
    var corner=p+Vector2(74.*(1. if right else -1.),68.*(-1. if top else 1.))
    var w=clampf(11.*joint_name(d.selected_joint).length(),113.,193.)
    var tag=Rect2(corner+Vector2(27. if right else -27.-w,-15.),Vector2(w,30.))
    if not region.encloses(tag):return
    var label_point=Vector2(tag.position.x if right else tag.end.x,corner.y)
    steel.wire([p+(corner-p).normalized()*29.,corner,label_point],v.RED,1.3)
    h.draw_rect(tag,Color("080809ee"))
    h.draw_rect(tag,v.RED,false,1.1)
    k.center(joint_name(d.selected_joint),tag,17,v.RED,true)
func controls():
    v.dark(1253,61,419,737)
    v.well(1271,78,384,692)
    v.edge(1252,61,420,737,26,66,23,47)
    var j=d.selected_joint
    if j!=9 or d.live.has_data:
        v.well(1280,83,279,35)
        v.text(joint_name(j).replace("L ","LEFT ") if j==9 and not d.live.has_data else joint_name(j),1290,112,25,261,0,v.RED,true)
    v.key("mw/joints","JOINTS",1287,129,171,41,d.show_joints,true,19)
    v.fixed("mw/rest",1471,129,172,41)
    if j==9 and not d.live.has_data:v.fixed("mw/reset_joint",1286,181,142,126)
    else:
        var box=v.touch("mw/reset_joint",1286,181,142,126)
        steel.tray(box,v.hot(box))
        if skeleton:
            var origin=d.live.center if d.live.has_data else d.rig_pos(1 if skeleton.get_bone_count()>1 else 0)
            var vector=[]
            var zoom=52./maxf(.01,d.live.height*.53) if d.live.has_data else 52.
            for i in skeleton.get_bone_count():
                var p=d.rig_pos(i)-origin
                var q=box.get_center()+Vector2(p.x,-p.y)*zoom
                vector.append(q)
                var parent=skeleton.get_bone_parent(i)
                if parent>=0 and parent<i and box.has_point(q) and box.has_point(vector[parent]):
                    h.draw_line(q,vector[parent],v.SILVER,1.5,true)
                if i==j and box.has_point(q):h.draw_circle(q,5.,v.RED,true,-1.,true)
    if v.hot(v.rect(1286,181,142,126)):tip="RESET SELECTED JOINT"
    v.fixed("mw/mirror",1444,179,196,135)
    if d.symmetric:
        v.label("MIRROR",1450,181,82,21,15,v.SILVER)
    if v.hot(v.rect(1444,179,196,135)):
        var aim=axis_at(h.pos)
        tip="MIRROR LEFT AND RIGHT" if aim<0 else "DRAG TO TURN "+["X","Y","Z"][aim]
    if dial_axis>=0:
        var ring_at=[v.point(1595,254),v.point(1529,196),v.point(1474,288)][dial_axis]
        h.draw_arc(ring_at,12.,0.,TAU,30,Color("fff0cb"),1.5,true)
    var angles=d.rotations.get(j,Vector3.ZERO)
    for i in 3:
        var y=[332,365,397][i]
        var a=rad_to_deg(angles[i])
        v.text(["X","Y","Z"][i],1289,y+7,20,22)
        if j>=0:v.pin("mw/axis"+str(i),1336,y,216,30,inverse_lerp(-135.,135.,a),false,[1314,1575,y-11,23,[1471,1432,1452][i],18])
        else:steel.rail(v.point(1328,y).x,v.point(1328,y).y,219.,.5,false)
        v.text(("%+.1f" % a)+"°",1575,y+7,20,67,2)
    v.part(1278,415,367,42)
    var name1=d.clip_name()
    for i in 4:
        var id=POSES[i]
        var x=1288+185*(i%2)
        var y=458+91*floori(i/2.)
        var r=v.rect(x,y,172,83)
        if not d.live.has_data or id=="Rest" or id in d.clip_list():
            v.fixed("mw/test/"+id,x,y,172,83)
        else:
            var list=d.clip_list()
            if i>list.size():continue
            id=list[i-1]
            v.fresh("mw/test/"+id,d.pretty(id),x,y,172,83,name1==id,16)
        if i==0 and name1!="Rest":steel.wire(steel.edge(r.grow(-3.4),9),Color("474748"),3.,true)
        if i!=0 and name1==id:steel.wire(steel.edge(r.grow(-3.),8.),Color("ff4c40"),1.7,true)
    v.part(1285,636,356,10)
    v.fixed("mw/mode3",1286,648,172,37)
    v.fixed("mw/info",1466,648,172,37)
    v.fixed("mw/build",1286,700,353,54)
func action(id):
    if id.begins_with("tool"):
        var pick=int(id.right(1))
        if pick==4:
            d.frame(2)
            t.scale_factor=1.
            t.pan=Vector2.ZERO
            t.spin(0.)
            tool=1
        else:tool=pick
        return true
    if id=="body_fit":
        d.show_joints=not d.show_joints
        return true
    if id.begins_with("test/") and id!="test/Rest":
        d.animate(id.trim_prefix("test/"))
        return true
    return false
func select(index):
    if not skeleton or index<0 or index>=skeleton.get_bone_count():return
    if d.running():d.play_toggle()
    d.selected_joint=index
    d.show_joints=true
    h.queue_redraw()
func axis_at(p):
    if d.selected_joint<0:return -1
    var tips=[v.point(1595,254),v.point(1529,196),v.point(1474,288)]
    for i in 3:
        if p.distance_to(tips[i])<=23.:return i
    return -1
func begin_axis(i,from_dial=false):
    if d.running():d.play_toggle()
    axis=i
    dial_axis=i if from_dial else -1
    d.work_drag="bone/axis"
    basis=d.rotations.get(d.selected_joint,Vector3.ZERO)
func pointer(e):
    if e is InputEventMouseButton:
        if e.button_index!=1:return false
        if not e.pressed:
            if d.work_drag.begins_with("bone/"):
                dial_axis=-1
                d.end_custom()
                return true
            return false
        var p=e.position
        if v.rect(29,578,194,188).has_point(p):
            var closest=INF
            var j=-1
            for i in map_points.size():
                var dist=p.distance_squared_to(map_points[i])
                if dist<closest:
                    closest=dist
                    j=i
            select(j)
            return true
        d.click_origin=p
        if v.rect(1444,179,196,135).has_point(p) and axis_at(p)>=0:
            begin_axis(axis_at(p),true)
            return true
        if not v.rect(262,118,971,625).has_point(p):return false
        for k1 in 3:
            if k1<gizmo.size() and Geometry2D.get_closest_point_to_segment(p,gizmo[k1][0],gizmo[k1][1]).distance_to(p)<10.:
                begin_axis(k1)
                return true
        for item in d.reads:
            if item[0].distance_to(p)<13.:
                select(item[1])
                return true
        if tool==2 or e.alt_pressed or (gizmo and absf(p.distance_to(pivot)-39.)<6.):
            if d.selected_joint<0:
                d.tell("Select a joint to turn it.")
                return true
            begin_axis(2)
            return true
        if tool==0 or tool==3:
            d.work_drag="bone/pan" if tool==0 else "bone/zoom"
            d.last_camera=t.pan
            d.drag_from=t.scale_factor
            return true
    elif e is InputEventMouseMotion and d.work_drag.begins_with("bone/"):
        var delta=e.position-d.click_origin
        if d.work_drag=="bone/pan":
            t.pan=d.last_camera+Vector2(-delta.x,delta.y)*t.current_height/900.
        elif d.work_drag=="bone/zoom":t.scale_factor=clampf(d.drag_from*exp(delta.y*.005),.38,2.8)
        elif d.selected_joint>=0:
            var j=d.selected_joint
            var angles=basis
            var travel=[delta.x,-delta.y,delta.x-delta.y][axis]
            angles[axis]=clampf(basis[axis]+deg_to_rad(travel*.55),-PI*.75,PI*.75)
            d.rotations[j]=angles
            var other=d.mate(j) if d.symmetric else -1
            if other!=null and other>=0 and other!=j:
                d.rotations[other]=angles*Vector3(1.,-1.,-1.)
            d.sample_pose()
        h.queue_redraw()
        return true
    return false
