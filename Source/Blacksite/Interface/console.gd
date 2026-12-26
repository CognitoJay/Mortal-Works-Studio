extends "res://director/console.gd"
## Skin for the installed Director. Seq, controls, dialogs, imported assets,
## performance tracks and the stage viewport all remain owned by R12.
var editing_panel:=false
var parts
var red=Color("ff2528")
var silver=Color("d4d0cf")
func setup(owner):
    super.setup(owner)
    parts=k.forge
func rect(x,y,w,height):
    return parts.box(x,y,w,height)
func pos(x,y):
    return (Vector2(x,y)*parts.FRAME).round()
func type_at(txt,x,y,pt,w=0,align=0,colour=null,heavy=false):
    var p=pos(x,y)
    k.studio_text(txt,p.x,p.y,roundi(pt*parts.FRAME.y),colour if colour!=null else red,w*parts.FRAME.x,align,true,heavy)
func triangle(p:Vector2,size1:float,c:Color,down:=false):
    var stem=Vector2.DOWN if down else Vector2.RIGHT
    var n=stem.orthogonal()
    h.draw_colored_polygon(PackedVector2Array([p+stem*size1,p-stem*size1-n*size1,p-stem*size1+n*size1]),c)
func switch(id,txt,r,on=false,pt=18,kind="key",ink=null):
    hit(id,r)
    var over=k.hot(r)
    var note_color=ink if ink!=null else red
    if on or kind!="bare" or over:
        parts.button(r,on,over,kind)
    if str(txt).length():
        k.center(txt,r,pt,Color.BLACK if on else parts.HOT if over else note_color,on,6.)
func edit_line(id,txt,r,pt,upper=false):
    hit(id,r)
    var editing=s.field==id
    var shown=str(txt).to_upper() if upper else str(txt)
    if editing:
        shown=s.text+"|"
        parts.button(r,s.select_all,true)
    elif k.hot(r):h.draw_line(r.position+Vector2(0,r.size.y-1),r.end,red,1.)
    k.studio_text(shown,r.position.x+3,r.get_center().y+pt*.35,pt,Color.BLACK if editing and s.select_all else red,r.size.x-7,0,true,id=="name")
func tint(i):
    return Color(["d98431","f49d56","ff6858","cac5ba"][posmod(i,4)])
func top():
    # The native, undistorted 16:9 render remains visible behind the bezels.
    parts.texture(rect(232,60,1073,44))
    parts.art(248,61,1011,10)
    parts.art(480,72,89,21)
    parts.art(568,70,56,26)
    parts.art(255,96,1028,7)
    var title=str(s.take.title)
    if title.begins_with("The "):title="The "+title.substr(4).to_upper()
    edit_line("title",title,rect(258,67,216,31),21)
    for v in [["undo","Undo",617,68,false],["redo","Redo",686,66,false],["new","+ New",752,67,false],["grid","Grid",820,60,s.grid],["guides","Thirds",881,82,s.guides]]:
        switch(v[0],v[1],rect(v[2],69,v[3],29),v[4],16,"bare")
    switch("clean","Full view    H",rect(971,67,148,32),false,16)
    switch("help","Controls    ?",rect(1133,67,144,32),false,16)
    var shot_tag=rect(263,115,133,35)
    parts.button(shot_tag,false,false,"key")
    triangle(pos(281,132),5.,red,true)
    k.center("SHOT   %02d"%(s.shot_id()+1),rect(289,115,93,34),16,red)
    parts.texture(rect(236,670,1060,34))
    parts.art(852,674,76,21)
    parts.art(251,694,1034,7)
    type_at("Drag actor       /       Right drag to orbit       /       Middle drag to pan       /       Wheel to zoom",260,686,17,585)
    type_at(str(s.take.place_name).to_upper(),934,687,17,330,2)
func cast_shell():
    parts.texture(rect(0,61,252,640))
    parts.art(0,61,248,28)
    parts.art(0,89,20,572)
    parts.art(235,89,16,572)
    parts.art(0,661,251,40)
    parts.art(22,294,211,17)
    parts.art(175,274,56,15)
    parts.art(21,130,211,1)
    parts.art(22,333,205,5)
func cast_panel():
    cast_shell()
    var take=s.take
    var count=take.cast.size()
    switch("sets","SET",rect(21,87,96,40),true,18,"tab")
    switch("sets","Change",rect(139,86,97,40),false,16,"tab")
    var preview=rect(27,132,198,107)
    var place=str(take.place)
    var catalog=Places.all_places()
    var region=""
    if catalog.has(place):region=str(catalog[place][1])
    var pic=texture("Locations/Art/"+place) if catalog.has(place) or s.w.locations.has(place) else null
    if pic:image(pic,preview,true)
    else:
        var live_image=s.w.view.get_texture()
        if live_image:image(live_image,preview,true)
    h.draw_rect(preview,Color("7b706d"),false,1.)
    hit("sets",preview)
    type_at(str(take.place_name).to_upper(),30,266,22,199,0,red,true)
    type_at(region.to_upper(),31,289,17,139)
    type_at("CAST",29,328,19,110)
    type_at("%d / %d"%[count,Seq.MAX_CAST],149,328,19,75,2)
    var step=68 if count<3 else 59 if count==3 else 55
    for i in count:
        var role=take.cast[i]
        var on=i==s.actor
        var colour=Color.BLACK if on else red
        var y=340+i*step
        var row=rect(20,y,216,step-1)
        parts.button(row,on,k.hot(row),"tab")
        var image_bounds=rect(31,y+7,44,step-15)
        if s.w.library.has(role.id):
            var card=texture("Cards/"+role.id)
            if card:image(card,image_bounds,true)
        else:parts.badge(image_bounds)
        var cue_id=Seq.index_at(role.cues,s.frame)
        var motion=Seq.describe(role.cues[cue_id].clip) if cue_id>=0 else ""
        type_at(role.name,86,y+roundi(step*.4),21,132,0,colour,true)
        type_at(motion,86,y+roundi(step*.72),18,106,0,colour,on)
        var button=rect(193,y+step-38,34,31)
        var eye_centre=button.get_center()
        var points=PackedVector2Array()
        for n in 25:
            var t=TAU*float(n)/24.
            points.append(eye_centre+Vector2(cos(t)*10.2,sin(t)*6.2*(1.-.21*absf(cos(t)))))
        parts.wire(points,colour,2.2,true)
        if role.hidden:
            h.draw_line(eye_centre-Vector2(10,9),eye_centre+Vector2(10,9),colour,2.2,true)
        else:h.draw_circle(eye_centre,3.,colour)
        hit("hide/"+str(i),button)
        hit("select/"+str(i),row)
    if count<3:
        switch("add","+   Add actor",rect(26,480,204,45),false,20,"bolt")
        switch("capture","Pictures or video",rect(26,530,204,41),false,18)
        switch("linked","Move together",rect(26,575,204,42),false,18,"bolt")
    elif count==3:
        switch("add","+   Add actor",rect(26,518,204,37),false,17,"bolt")
        switch("capture","Import motion",rect(26,554,204,33),false,16)
        switch("linked","Move together",rect(26,587,204,33),false,16)
    else:
        switch("capture","Import motion",rect(26,560,204,30),false,15)
        switch("linked","Move together",rect(26,590,204,30),false,15)
    if count:
        switch("replace","Replace",rect(26,621,103,41),false,17)
        switch("remove","Remove",rect(134,621,96,41),false,17)
func inspector():
    editing_panel=true
    super.inspector()
    editing_panel=false
func box(x,y,width,height,reverse=false):
    if not editing_panel:
        super.box(x,y,width,height,reverse)
        return
    parts.texture(rect(1285,60,387,642))
    parts.art(1290,60,382,29)
    parts.art(1289,88,24,536)
    parts.art(1658,88,14,536)
    parts.art(1288,624,25,51)
    parts.art(1657,624,15,51)
    parts.art(1289,675,383,26)
    if s.tab!=2:
        parts.art(1309,138,349,17)
        parts.art(1309,154,25,38)
        parts.art(1458,155,201,37)
        parts.art(1309,190,350,10)
func key(id,txt,x,y,width,height=34,on=false,kind=0,pt=16):
    if not editing_panel:
        super.key(id,txt,x,y,width,height,on,kind,pt)
        return
    if id.begins_with("tab/"):
        var i=int(id.right(1))
        switch(id,txt,rect([1318,1436,1547][i],87,[115,106,110][i],44),on,18,"tab",silver)
        return
    if id=="clips":
        switch(id,txt,rect(1317,223,330,43),false,21,"clip")
        return
    if id in ["mark/0","mark/1"] and s.tab==0:
        var mark_r=rect(1398 if id=="mark/0" else 1528,271,122,40)
        switch(id,txt,mark_r,false,17)
        if on:triangle(mark_r.position+Vector2(15,mark_r.size.y*.5),4.4,red)
        return
    if id in ["floor_lock","aim","direct"]:
        var index=["floor_lock","aim","direct"].find(id)
        switch(id,txt,rect([1316,1435,1561][index],619,[113,120,96][index],42),on,17)
        return
    var lift=22. if s.tab==2 and y>=490 else 4.
    var r=Rect2(1264.+1.093*(x-1272),y-lift,width*1.093,height+1)
    switch(id,txt,r,on or kind==1,pt+1)
func text_field(id,value,x,y,w,pt,face=1):
    if editing_panel and id=="name":
        edit_line(id,value,rect(1378,153,129,33),21,true)
        return
    super.text_field(id,value,x,y,w,pt,face)
func font(txt,x,y,pt=16,c=null,width=0,face=0,align=0):
    if editing_panel:
        if y==172 and x<1310:
            type_at(txt,1337,177,25,41,0,red,true)
            return
        if y in [205,206]:
            type_at(txt,1329,214,18,310)
            return
        if y==288:
            type_at(txt,1326,296,18,70)
            return
        if y==649:
            type_at(txt,1329,666,16,306)
            return
    super.font(txt,x,y,pt,c,width,face,align)
func field(id,label,y,val,low,high,display,accent=false):
    if not editing_panel:
        super.field(id,label,y,val,low,high,display,accent)
        return
    var yy=roundi((y-334.)/57.*57.55+341.) if s.tab!=2 else roundi(y/parts.FRAME.y)-6
    var f=0. if high==low else inverse_lerp(low,high,val)
    type_at(label,1328,yy,19,175)
    type_at(display,1505,yy,19,135,2)
    var track=rect(1345,yy+7,278,25)
    parts.rail(track.position.x,track.get_center().y,track.size.x,f,k.hot(track) or s.drag=="field/"+id)
    hit("drag/field/"+id+"/"+str(low)+"/"+str(high),track)
# Timeline positions come from the same mapping used by the native drag and
# zoom handlers. New cues, camera shots and changes in frame rate update live.
func transport():
    parts.texture(rect(0,701,1672,240))
    parts.art(0,702,1672,9)
    parts.art(0,710,85,48)
    parts.art(218,711,14,43)
    parts.art(947,710,26,44)
    parts.art(1208,708,90,46)
    parts.art(1618,709,54,49)
    parts.art(0,751,1672,9)
    parts.art(0,759,23,143)
    parts.art(1647,759,25,143)
    parts.art(0,902,1672,39)
    # The vent to the left of Play is also the original return-to-start control.
    var home=rect(22,711,58,39)
    hit("home",home)
    if k.hot(home):
        parts.button(home,false,true)
        k.center("|<",home,16,red)
    var play=rect(87,710,134,42)
    switch("play","",play,true)
    k.center("Pause" if s.playing else "Play",rect(135,710,62,40),19,Color.BLACK,true,1.)
    var play_at=pos(125,730)
    if s.playing:
        for n in [-1,1]:h.draw_rect(Rect2(play_at+Vector2(n*4.-2.,-6.),Vector2(4.,12.)),Color.BLACK)
    else:triangle(play_at,5.8,Color.BLACK)
    switch("prev","<",rect(232,713,43,34),false,19,"tab")
    switch("next",">",rect(279,713,43,34),false,19,"tab")
    var timecode=rect(332,708,147,42)
    parts.button(timecode,true)
    k.center(Seq.clock(s.frame),timecode,22,Color.BLACK,true,9.)
    parts.button(rect(484,712,96,35),false,false,"tab")
    k.center("%d FPS"%Seq.FPS,rect(484,712,96,35),16,red)
    var looping=rect(588,712,96,38)
    var tint1=Color.BLACK if s.repeat else red
    switch("loop","",looping,s.repeat)
    k.center("Loop",rect(620,712,51,37),17,tint1,s.repeat,1.)
    var loc=pos(611,730)
    for sign1 in [1.,-1.]:
        var run=Vector2.RIGHT*sign1
        var end=loc+run*5.-Vector2.DOWN*4.*sign1
        h.draw_line(end,end-run*11.,tint1,1.6,true)
        h.draw_line(end-run*11.,end-run*11.+Vector2.DOWN*4.*sign1,tint1,1.7,true)
        parts.wire([end+Vector2(-3.,-3.)*sign1,end,end+Vector2(-3.,3.)*sign1],tint1,1.5)
    switch("rate",String.num(s.rate,2).trim_suffix("0").trim_suffix("0").trim_suffix(".")+"x",rect(691,712,68,37),false,17)
    parts.button(rect(765,710,182,42),false,false,"nav")
    type_at("Length",790,735,18,68)
    edit_line("length","%.2f s"%(float(s.take.length)/Seq.FPS),rect(859,714,78,32),17)
    switch("addshot","+  Shot",rect(973,713,114,34),false,17)
    switch("split","+  Clip",rect(1094,713,113,34),false,17)
    type_at("Timeline",1300,736,20,135,1)
    switch("zoomout","–",rect(1440,713,53,35),false,18)
    switch("all","Fit",rect(1494,713,68,35),false,18,"bare")
    switch("zoomin","+",rect(1563,713,53,35),false,20)
func lanes():
    var left=at(s.window_start)
    var right=at(s.window_start+s.span())
    var width=right-left
    var end=862.
    h.draw_rect(Rect2(22,727,1555,end-727),Color("09090b92"))
    for line_y in [750.,774.,800.,825.,850.]:
        h.draw_line(Vector2(23.,line_y),Vector2(1575.,line_y),Color("393336"),1.)
    type_at("MIN : SEC : FR",48,778,16,153)
    hit("drag/seek",Rect2(left,725,width,25.))
    var interval=1.
    var desired=121.*s.span()/width
    for unit in [1.,2.,3.,5.,10.,15.,30.,60.,90.,150.,300.,450.,600.,900.,1800.,2700.,3600.]:
        interval=unit
        if interval>=desired:break
    var start=floorf(s.window_start/interval)*interval
    for i in 14:
        var frame=start+i*interval
        var x=roundf(at(frame))
        if x>=left-.5 and x<right-8.:
            var stamp=Seq.clock(roundi(frame))
            if interval>=Seq.FPS:stamp=stamp.left(5).trim_prefix("0")
            else:stamp=stamp.right(5)
            h.draw_line(Vector2(x,737),Vector2(x,end),Color("be242466"),1.)
            if x<right-35.:k.studio_text(stamp,x+5,742,15,red,55,0,true)
        for m in range(1,5):
            var mx=roundf(at(frame+interval*m*.2))
            if mx>left and mx<right:h.draw_line(Vector2(mx,740),Vector2(mx,745),red,1.)
    switch("tab/2","Camera",Rect2(29,751,179,23),false,17,"bare")
    var shots=s.take.shots
    for i in shots.size():
        var finish=shots[i+1].at if i+1<shots.size() else s.take.length
        var r=clip_rect(shots[i].at,finish,751.)
        if r.size.x<.5:continue
        var x=roundf(r.position.x)
        var w=r.size.x
        h.draw_line(Vector2(x,751),Vector2(x,772),red,1.1)
        var over=k.hot(r)
        if over:h.draw_rect(r,Color("44393480"))
        if w>14.:triangle(Vector2(x+8,761),5.,red)
        if w>51.:
            k.studio_text("Shot  %02d"%(i+1)+("   /   Glide" if shots[i].get("ease",false) else ""),x+17,767,17,red,w-20,0,true)
        hit("drag/shot/"+str(i),r)
    var cast=s.take.cast
    var pitch=24.8 if cast.size()<4 else 21.5
    for i in cast.size():
        var role=cast[i]
        var y=roundf(776.+i*pitch)
        var tag=Rect2(29.,y,180.,pitch-3.)
        var selected=i==s.actor
        h.draw_rect(tag,Color("2b2827") if selected else Color("1c1c1e"))
        h.draw_rect(tag,Color("383535"),false,1.)
        var tint2=Color("d6958f") if role.hidden else red
        k.studio_text("%02d"%(i+1),44,y+16,16,tint2,26,0,true)
        k.studio_text(role.name,79,y+16,17,tint2,123,0,true)
        hit("select/"+str(i),tag)
        for j in role.cues.size():
            var cue=role.cues[j]
            var r=clip_rect(cue.at,cue.end,y)
            r.size.y=pitch-3.
            if r.size.x<.25:continue
            var current=selected and j==s.clip
            h.draw_rect(r,Color("4c3523") if current or k.hot(r) else Color("382a1e"))
            h.draw_rect(r,Color("f6bd75") if current else Color("bb8953"),false,1.)
            if r.size.x>12.:
                for grip in [r.position.x+5,r.end.x-5]:
                    h.draw_rect(Rect2(grip,y+4,2,r.size.y-8),Color("f3c081"))
            if r.size.x>41.:
                var title=Seq.describe(cue.clip)
                if not is_equal_approx(cue.speed,1.) and r.size.x>150.:
                    title+="   /   %.2fx"%cue.speed
                k.studio_text(title,r.position.x+13,y+16,17,Color("ff3831"),r.size.x-24,0,true)
            hit("drag/cue/"+str(i)+"/"+str(j),r)
    if cast.size()<Seq.MAX_CAST:
        var y=roundf(776.+cast.size()*pitch)
        var r=Rect2(31,y,172,22)
        hit("add",r)
        k.studio_text("+    Add actor",47,y+16,17,parts.HOT if k.hot(r) else red,149,0,true)
    hit("drag/seek",Rect2(left,750,width,end-750))
    var current=roundf(at(s.frame))
    if current>=left-.5 and current<=right+.5:
        for w in [10,6,3,1]:
            h.draw_line(Vector2(current,733),Vector2(current,end+2),Color("f5211955") if w>3 else Color("fc3024") if w==3 else Color("ff8052"),w,true)
        k.diamond(Vector2(current,733),5.7,red)
func timeline():
    transport()
    lanes()
