extends RefCounted
var ref
var d:
    get:return ref.get_ref()
var h
var g
var t
var v
var k
var steel
func setup(desk,view):
    ref=weakref(desk)
    v=view
    h=desk.h
    g=desk.g
    t=desk.stage
    k=desk.ink
    steel=k.forge
func entered():pass
func paint():pass
func advance(_dt):pass
func action(_id):return false
func pointer(_event):return false
func key(_event):return false
func secondary():pass
func top_layer():pass
func actor_name():
    var title=str(d.actor_name()).to_upper()
    if d.live.has_data and title.length()>18:
        var parts=title.split("-",false)
        if parts.size()>3 and parts[0].begins_with("GW"):
            title=" ".join(parts.slice(2,4))
        elif title.length()>21:title=title.left(18)+"..."
    return title
func hero():
    return "ELARA" if g.actor.rig.female else "CAEL"
func middle(which):
    return {0:"FRONT",1:"3/4",2:"SIDE",3:"BACK"}[which]
func axis_view():
    var yaw=wrapf(t.yaw,-PI,PI)
    if absf(yaw)<.23:return 0
    if absf(yaw)>2.72:return 3
    return 1 if absf(yaw)<1.2 else 2
func camera():
    var motion=d.mode==3
    var rows=["BODY","FACE","L HAND","R HAND"]
    var x=36 if motion else 35
    var w=180 if motion else 185
    var ys=[123,175,223,273,322] if motion else [133,189,240,291,344]
    var angles=[343,386,424,463,508] if motion else [365,411,449,488,529]
    v.dark(0,61,249,599 if motion else 737)
    if motion:
        v.edge(0,61,240,604,36,62,24,14)
        v.part(36,322,180,21)
        v.part(36,508,180,5)
        v.part(36,558,180,4)
        v.part(36,641,180,10)
    else:
        v.edge(0,61,246,737,35,72,26,30)
        v.part(35,344,185,21)
        v.part(35,529,185,2)
        v.part(35,573,185,5)
    for i in 4:
        var index=[2,0,4,5][i]
        v.key("mw/frame"+str(index),rows[i],x,ys[i],w,ys[i+1]-ys[i],d.focus==index,i==0,20,70)
    var a=axis_view()
    for i in 4:
        v.key("mw/angle"+str(i),middle(i),x,angles[i],w,angles[i+1]-angles[i],a==i,i==0,18,69)
    if motion:v.fixed("mw/center",36,513,180,45)
    else:v.fixed("mw/center",35,531,185,42)
