extends "workspace.gd"
const TABS=["SCULPT","EYES","STYLE","FORM","MOTION","LIGHT"]
const ANCESTRY=["HUMAN","ELF","DWARF","ORC"]
const FRAMES=["FACE","EYES","BODY","BUST","HANDS","ROOTS"]
const TYPE=["Human","Elf","Dwarf","Orc"]
func paint():
    # This viewport stays transparent to the 3D character pass.
    if h.tape.on:h.tape.draw(h)
    frame()
    left()
    form()
    bottom()
func frame():
    v.dark(237,61,958,18)
    v.dark(237,78,19,762)
    v.dark(1175,78,20,762)
    v.edge(238,69,953,771,20,19,18,18)
    v.bevel([[712,86],[1176,86],[1176,124],[749,124]])
    if hero()=="CAEL" and g.state.race==0:
        v.bevel([[256,85],[646,85],[606,125],[256,125]])
    else:
        v.well(257,88,357,34)
        v.part(550,91,62,27)
        v.text(hero(),286,115,25,115,0,v.RED,true)
        v.text(TYPE[clampi(g.state.race,0,3)]+("  /  Feminine" if g.actor.rig.female else "  /  Masculine"),405,111,18,138)
    if t.framing==2 and not h.tape.on:
        ruler()
func ruler():
    var px=291
    v.line(px,168,px,753,Color("8b7774"),1.3)
    for i in 21:
        var y=753.-i*29.25
        v.line(px,y,px+16,y,v.SILVER,1.2)
        if i<20:v.line(px,y-14.,px+7,y-14.,v.RED)
        v.text(i*10,px+19,y+5,15,27,2,v.SILVER)
    v.text("CM",px+12,777,14,29,1,v.SILVER)
    var r=v.touch("mw/calibrate",278,147,69,646,false)
    if v.hot(r):
        var current=h.tape.height(g)
        v.label("%.1f cm" % (current*100.),351,151,95,28,18,v.SILVER)
func left():
    v.dark(0,61,242,782)
    v.well(19,85,202,735)
    v.edge(0,61,242,782,25,33,23,56)
    v.fixed("mw/anime",24,94,195,48)
    v.part(22,145,196,51)
    var woman=g.actor.rig.female
    for i in 2:
        var y=[198,315][i]
        var height=[110,120][i]
        var id=["mw/elara_create","mw/cael_create"][i]
        if not woman:v.fixed(id,26,y,193,height)
        else:
            var r=v.touch(id,26,y,193,height,false)
            if i==0:steel.live_face(r,v.hot(r))
            else:steel.tray(r,v.hot(r))
            var area=Rect2(35,209 if i==0 else 328,71 if i==0 else 77,89 if i==0 else 95)
            v.blit(v.rect(36,y+11,72,height-21),area)
            v.label("ELARA" if i==0 else "CAEL",111,y+3,99,height-6,24,Color.BLACK if i==0 else v.RED,i==0)
    v.part(28,436,190,21)
    for item in [["undo",460],["redo",512],["hide",563],["mw/wardrobe",614],["mw/portraits",665],["mw/build",729]]:
        v.fixed(item[0],26,item[1],191,46 if item[1]<729 else 54)
func nav():
    if h.page==3:v.part(1191,61,479,74)
    else:
        v.part(1191,61,479,25)
        v.well(1205,86,448,44)
        v.text(TABS[h.page],1236,116,28,237,0,v.RED,true)
        v.part(1347,94,66,25)
    for i in 6:
        var x=[1211,1360,1506][i%3]
        var w=[142,142,146][i%3]
        var y=135 if i<3 else 183
        v.key("page"+str(i),TABS[i],x,y,w,45,h.page==i,i==3,18,48)
func form():
    v.dark(1190,61,480,880)
    v.well(1208,86,439,765)
    v.edge(1191,61,479,880,20,28,18,104)
    nav()
    v.part(1210,228,442,59)
    for i in 4:
        var x=[1210,1322,1434,1545][i]
        v.key("race"+str(i),ANCESTRY[i],x,288,[110,105,107,106][i],49,g.state.race==i,i==0,17,39)
    v.part(1210,339,442,52)
    for i in 6:
        var y=[410,451,493,533,573,613][i]
        v.part(1212,y-19,145,38)
        var r=v.rect(1373,y-19,225,38)
        var x=[1375,1375,1381,1377,1378,1377][i]
        var rail=v.rect(x,y,211,1)
        h.targets.append([r,"body"+str(i),rail.position.x,rail.size.x,1,100])
        var fraction=(g.state.body[i]-1.)/99.
        v.slide_skin([1360,1609,y-13,27,[1506,1509,1494,1482,1497,1479][i],16],x,211,fraction,v.hot(r))
        v.text(str(g.state.body[i]),1603,y+7,20,41,2)
    if g.actor.rig.female:
        var area=v.rect(1367,650,225,34)
        v.text("BUST",1252,675,18,100)
        var position=v.point(1378,668)
        h.targets.append([area,"body_bust",position.x,204,0,100])
        steel.rail(position.x,position.y,204,g.state.bust*.01,v.hot(area))
        v.text(str(g.state.bust),1603,675,20,41,2)
        v.blit(v.rect(1216,651,28,32),Rect2(341,865,28,32))
    else:v.part(1210,638,440,50)
    v.key("plain","BASE LAYER",1210,688,218,49,g.state.outfit==5,false,18,56)
    v.key("regalia","HOUSE ROBES",1431,688,220,49,g.state.outfit==6,true,18,56)
    v.fixed("mw/dressing",1210,741,218,45)
    v.fixed("frame4",1431,741,220,45)
    v.key("ruler","MEASURE",1210,789,218,45,h.tape.on,false,18,72)
    v.key("anchor","PIN HEIGHT",1431,789,220,45,h.tape.pinned>0.,false,18,56)
func bottom():
    v.dark(0,840,1191,101)
    v.edge(0,840,1191,101,34,18,13,30)
    v.well(32,857,1145,54)
    v.part(27,857,12,55)
    for i in 6:
        v.key("frame"+str(i),FRAMES[i],[37,137,236,333,430,530][i],858,95,49,t.framing==i,i==2,16,34)
    v.part(627,854,36,58)
    var view=axis_view()
    for i in 4:
        var x=[661,768,866,966][i]
        var w=[104,93,97,94][i]
        if i==1:
            v.fixed("angle1",x,856,w,55)
            if view==1:steel.wire(steel.edge(v.rect(x+3,859,w-6,48),7.),v.RED,2.,true)
        else:v.key("angle"+str(i),["FRONT","3/4","PROFILE","BACK"][i],x,858,w,49,view==i and view!=0,false,16,34)
    v.fixed("reset_cam",1061,857,118,52)
func secondary():
    # Native Sculpt, Eyes, Style, Motion and Light content stays available,
    # including palette, face targets, overlays and specialist tools.
    var keep=[]
    for hit in h.targets:
        var id=hit[1]
        if hit[0].position.y>=222. and hit[0].position.x>=1120.:keep.append(hit)
    h.targets.assign(keep)
    left()
    bottom()
    nav()
