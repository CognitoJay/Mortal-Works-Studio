extends "res://studio/ink.gd"
## The original desk, tools and event handlers still own the hit targets.
## This painting service is bound only to the in-process editor on the Nexus run.
var forge
var strong_face
var audit:=false
var unpainted:={}
var bounds:={}
func apply(host,base_path,font,metal,head,bold_face):
    setup(host)
    forge=load(base_path+"/Interface/ironwork.gd").new()
    forge.bind(host,metal,head,font)
    display=font
    strong_face=bold_face
    strong=bold_face
    italic=font
    italic_heavy=font
    condensed=font
    mono=font
    h.serif=font
    h.sans=font
    h.bold=bold_face
    palette(theme)
func palette(which):
    super.palette(which)
    cold=Color("ff3632")
    vivid=Color("801419")
    active=Color("fc2a28")
    white=Color("ff2428")
    text=Color("ff2528")
    dim=Color("e74442")
    dark=Color("242425")
    base=Color("111112")
    rim=Color("616163")
func warm(col):
    if col==null:return text
    if not col is Color:return col
    if col.b>col.r*1.11 and col.g>col.r:
        if col.v<.24:return Color(base,col.a)
        if col.v<.52:return Color(rim,col.a)
        if col.b>col.g*1.65:return Color(vivid,col.a)
        return Color(cold,col.a)
    if col.s<.12:
        if col.v>.92:return Color(white,col.a)
        if col.v>.6:return Color(dim,col.a)
    return col
func studio_text(st,x,y,pt,col,w,align,punch:=false,heavy:=false):
    var value=str(st)
    if value.is_empty():return
    var f=strong_face if heavy else display
    var missing=false
    for i in value.length():
        var code=value.unicode_at(i)
        if code<128 or f.has_char(code):continue
        missing=true
        if audit:unpainted[code]=value
        break
    if missing:f=icons
    var size=roundi(pt)
    var measured=0.
    var pos=Vector2(roundf(x),roundf(y))
    if w>0.:
        measured=f.get_string_size(value,HORIZONTAL_ALIGNMENT_LEFT,-1,size).x
        while measured>w+.5 and size>12:
            size-=1
            measured=f.get_string_size(value,HORIZONTAL_ALIGNMENT_LEFT,-1,size).x
        if measured>w+1.5 and audit:bounds[value]=[measured,w]
        if size<pt:pos.y-=roundf((pt-size)*.33)
        if align in [1,2] and measured<w:
            pos.x+=roundf((w-measured)*(.5 if align==1 else 1.))
    if punch and col!=Color.BLACK:
        h.draw_string_outline(f,pos,value,0,w if w>0 else -1,size,2,Color("050506d8"))
        h.draw_string(f,pos+Vector2.DOWN,value,0,w if w>0 else -1,size,Color("050505b8"))
    h.draw_string(f,pos,value,0,w if w>0 else -1,size,col)
func label(s,x,y,pt=18,col=null,w=0,font=0,align=0):
    if s=="INTERFACE":s="BACKDROP"
    var tint=forge.INK if pt>=24 else forge.FIRE if str(s).is_valid_float() else text
    if col is Color:
        tint.a=col.a
        if col==dim:tint=dim
        if col==white:tint=white
    studio_text(s,x,y,pt+1,tint,w,align,pt>=21,pt>=26)
func center(txt,r:Rect2,size:int,tint:Color,strong_type:=false,pad:=6.):
    studio_text(txt,r.position.x+pad,r.get_center().y+size*.342,size,tint,r.size.x-pad*2.,1,tint!=Color.BLACK,strong_type)
func key(id,s,r,on=false,kind=0,pt=17):
    action(r,id)
    if id=="mw/theme0":s="Blacksite"
    if id=="mw/pace0" and h.desk.mode==3:
        var pace=h.desk.live.rate if h.desk.live.has_data else h.stage.pace
        var t=inverse_lerp(.1,1.,pace)*.5 if pace<1. else .5+(pace-1.)/6.
        var band=Rect2(1201.,556.,356.,42.)
        forge.texture(band)
        forge.rail(1228,580.,306.,t,hot(band))
    if id=="mw/stop" and r.position.y>800.:
        var action_box=Rect2(34.,806.,91.,58.)
        var live=h.desk.live
        forge.button(action_box,true,hot(action_box),"tab")
        forge.icon_play(action_box,live.playing if live and live.has_data else h.stage.running)
    # The last header action arrives after all of the native navigation targets.
    if id=="mw/export" and r.position.y<40.:
        fascia()
        return
    var chosen=on or kind==1
    var over=hot(r)
    if kind!=2 or on or over:forge.button(r.grow(-.4),chosen,over,"key")
    var tint=Color.BLACK if chosen else forge.HOT if over else text
    center(s,r,pt+1,tint,chosen,7.)
func track(x,y,w,f,dragged=false):
    forge.rail(x,y,w,f,dragged)
func pane(r,rad=21):
    forge.panel(r,clampf(rad*.48,5.,13.),.994)
    forge.housing(r)
    if r.position.y<86. and r.size.x>360. and r.position.x>1100. and h.desk.mode in [1,2]:
        forge.vent_strip(Rect2(r.position.x+18.,r.position.y+18.,r.size.x-35.,49.))
func logo(_x,_y):
    pass # Rendered with the embossed fascia once the header actions exist.
func slat(r,fill,border,raised=false,highlight=false):
    if r.size.y>62.:
        forge.tray(r,highlight or hot(r))
    else:forge.button(r,false,highlight,"bolt" if raised else "key")
func block(r,fill,border=Color.TRANSPARENT,radius=7,stroke=1,shadow=0,shade=Color("00000075")):
    super.block(r,warm(fill),warm(border),mini(3,radius),stroke,shadow,shade)
func ribbon(r,colors,dx=0.,dy=0.):
    if r.position.y<2. and r.size.y>=52. and r.size.x>130. and r.size.x<184.:return
    var tints=PackedColorArray()
    for v in colors:tints.append(warm(v))
    super.ribbon(r,tints,dx,dy)
func glass(shape,primary=false,hover=false):
    var outline=Rect2(shape[0],Vector2.ZERO)
    for v in shape:outline=outline.expand(v)
    if primary:
        if outline.position.y<790. or outline.position.x>50.:forge.button(outline,true,hover)
    else:forge.panel(outline,7.,.99)

# Workspaces share one navigation surface. Keep native IDs for tab shortcuts,
# project dialogs, volume and export. Coordinates follow the concept artwork.
func fascia():
    var band=forge.box(0,0,1672,61)
    h.draw_rect(band,Color("0c0c0d"))
    forge.piece(forge.box(0,0,208,59),Rect2(78,0,13,59))
    forge.art(207,0,181,59)
    forge.piece(forge.box(386,0,670,58),Rect2(551,0,17,58))
    forge.piece(forge.box(1209,0,46,58),Rect2(1210,0,45,58))
    forge.piece(forge.box(1255,0,247,58),Rect2(1308,0,19,58))
    forge.art(1491,0,28,56)
    forge.piece(forge.box(1519,0,153,57),Rect2(1668,0,4,57))
    forge.art(386,52,1286,7)
    forge.badge(forge.box(21,0,61,59))
    studio_text("S",89,37,38,forge.INK,24,0,true,true)
    studio_text("TUDIO",110,37,30,forge.INK,83,0,true,true)
    var targets={"brand":forge.box(0,0,369,59)}
    for i in 5:
        var tab=forge.box([387,550,714,878,1040][i],1,[163,164,164,162,170][i],53)
        var selected=h.desk.mode==i
        forge.button(tab,selected,hot(tab),"nav")
        var fg=Color.BLACK if selected else Color("d1cecd") if not hot(tab) else Color.WHITE
        center(["CREATE","BODY RIG","FACE RIG","MOTION","STUDIO"][i],tab,21,fg,selected,9.)
        targets["mw/mode"+str(i)]=tab
        if selected:forge.piece(Rect2(tab.position.x,tab.end.y-3.,tab.size.x,7.),Rect2(1041,51,167,7))
    for entry in [["mw/library","Open",1244,72],["mw/save","Save",1317,66],["mw/mute","",1383,54],["mw/options","Tune",1437,63]]:
        var rect=forge.box(entry[2],6,entry[3],44)
        targets[entry[0]]=rect
        var tint=forge.HOT if hot(rect) else text
        if entry[0]=="mw/mute":
            var audio=h.desk.audio
            for i in 5:
                var length=4. if audio.muted else 19.+clampf(audio.peak*3.,0.,4.)+cos(3.*i)*1.1
                var at=Vector2(rect.get_center().x+(i-2)*6.7,rect.get_center().y)
                h.draw_rect(Rect2((at-Vector2(1.,length*.5)).round(),Vector2(2.45,length)),tint)
        else:center(entry[1],rect,18,tint)
    var export_button=forge.box(1519,2,149,51)
    forge.button(export_button,true,hot(export_button),"nav")
    center("EXPORT",export_button,21,Color.BLACK,true)
    targets["mw/export"]=export_button
    for it in h.targets:
        if targets.has(it[1]):
            if it[1]=="mw/library" and it[0].position.x<500.:it[0]=targets.brand
            else:it[0]=targets[it[1]]
