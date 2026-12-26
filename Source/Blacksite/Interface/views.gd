extends "fields.gd"
## Each treatment calls the same editor and travel actions. All dimensions below
## are in a 1600 × 900 minimum design area. Extra space stays in the viewport.
func paint_layout(tab:int,only:bool):
    blacksite(tab,only)
    hover_label()

func world_name()->String:return art.title(j.world)
func race_name()->String:return RACE[s.main.state.race]
func page_heading(tab:int)->String:return ["Body","Wardrobe","Dais lights","Gateways"][tab]
func dash_line(x:float,y:float,w:float,col:Color):
    var c=Vector2(x+w*.5,y)
    rule(x,y,c.x-13.,y,col)
    rule(c.x+13.,y,x+w,y,col)
    diamond(c,5.6,accent,true)
    diamond(c,2.8,accent)

func blacksite(tab:int,only:bool):
    var y=roundf((size.y-812.)*.5)+28.
    var x=size.x-463.
    area=Rect2(x,y,430,812)
    panels.append(area)
    gradient(Rect2(x-115,0.,580.,size.y),Color("04070b00"),Color("0a090a85"))
    ironwork.panel(area,15.,1.,true)
    ironwork.piece(Rect2(x+4.,y+3.,422.,34.),Rect2(1290,60,382,27))
    ironwork.piece(Rect2(x+4.,area.end.y-28.,422.,26.),Rect2(1290,675,382,25))
    ironwork.piece(Rect2(x+3.,y+36.,14.,751.),Rect2(1292,97,15,561))
    ironwork.piece(Rect2(area.end.x-17.,y+36.,14.,751.),Rect2(1658,97,14,561))
    for n in 2:
        ironwork.piece(Rect2(x+45+n*265.,y+85.,75.,16.),Rect2(477,73,91,19))
    ironwork.setting(Rect2(x+155.,y+12.88,120.,144.),true)
    var a=x+38.
    var w=354.
    label(page_heading(tab),a,y+179,31,BONE,2,221)
    strip(a+w-122.,y+159.,dim)
    dash_line(a,y+206.,w,divider)
    build_fields(tab,a,y+230.,w,481.)
    rule(a,y+729.,a+w,y+729.,divider)
    command_ends(a,y+745.,w,44.,only)
    if only:return
    gradient(Rect2(0,0,482,size.y),Color("06070bea"),Color("04070b00"))
    var top=roundf(size.y*.5)-227.
    super.emblem(Vector2(66,57),21.,ironwork.TOP,j.world)
    label(world_name(),104,56.,24,main_ink,2,339.,0,true)
    rule(46.,93.,324.,93.,Color(accent,.45))
    diamond(Vector2(46,93),3.25,accent)
    gate_control(43.,114.,206.,42.)
    label(chosen_title.to_upper(),48,top+24.,68,main_ink,7,301.,0,true)
    label(race_name().to_upper(),51.,top+80.,17,accent,6,260.,0,true)
    var first=top+155.
    rule(63.,first,63.,first+225.,Color(ironwork.TOP,.54),1.)
    for i in 4:
        var key="tab"+str(i)
        var yy=first+i*75.
        var on=i==tab
        var fg=Color.BLACK if on else main_ink
        var r=Rect2(31.,yy-30.,288.,60.)
        ironwork.button(r,on,hot(key),"nav")
        var cc=Vector2(68.,yy)
        symbol(PAGES[i],cc,Color.BLACK if on else ironwork.TOP,.9)
        label(PAGES[i],105.,yy,29 if on else 26,fg,2,165.,0,true)
        if on:symbol("next",Vector2(267,yy),Color.BLACK,1.25)
        hit(key,r)
    tools(43.,size.y-75.)
