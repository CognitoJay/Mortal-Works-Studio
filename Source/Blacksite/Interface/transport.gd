extends "workspace.gd"
## Time stays in seconds in the engine. The frame readout, step size,
## markers, drag surface and thumbnails all share the current clip span.
var hold=""
var fps=30
var loop=true
var last_time=-1.
var prior_clip=""
var entry=""
var editing=false
var display_strip=true
var bookmark=-1.
var region=Rect2()
var resume=false
var seek_box=Rect2()
func on_mode(_n):
    editing=false
    entry=""
    last_time=-1.
    prior_clip=""
    hold=""
    loop=true
    if d.live.has_data:loop=d.live.play_loop
func length_s():return maxf(1./fps,float(d.duration()))
func clock_s():return clampf(float(d.time_now()),0.,length_s())
func position():return clock_s()/length_s()
func actual_rate():return d.live.rate if d.live.has_data else t.pace
func status():
    var frames=roundi(clock_s()*fps)
    var secs=floori(float(frames)/fps)
    if editing:return entry+"|"
    return "%02d:%02d:%02d" % [floori(secs/60.),secs%60,frames%fps]
func advance(_dt):
    var now=clock_s()
    var clip=d.clip_name()
    if clip!=prior_clip:
        last_time=-1.
        prior_clip=clip
        bookmark=-1.
    if not loop and d.running() and last_time>=0. and (now+.0002<last_time or now>=length_s()-.0002):
        seek_to(length_s()-.0001)
        return
    last_time=now
func ensure_pose():
    if not d.running() and d.clip_name()=="Rest":d.play_toggle()
    if d.running():d.play_toggle()
func seek_to(seconds):
    ensure_pose()
    var target=clampf(seconds,0.,length_s()-.0001)
    if d.live.has_data:
        d.live.seek(target/length_s())
        d.live.playing=false
    else:
        t.clip_time=target
        t.running=false
        t.motion(0.)
    last_time=target
    h.queue_redraw()
func pct_seek(amount):
    ensure_pose()
    seek_to(roundf(clampf(amount,0.,1.)*length_s()*fps)/fps)
func paint():
    var now=position()
    var motion=d.mode==3
    var body=d.mode==1
    var top=667 if motion else 798
    v.dark(0,top,1672,941-top)
    v.well(17,top+16,1636,941-top-40)
    v.edge(0,top,1672,941-top,25,14,26,34 if motion else 26)
    if motion:v.part(25,top+14,1621,3)
    else:v.well(28,top+12,1615,9)
    if motion:motion_controls()
    else:compact_controls(body)
    var x=211 if motion else 504 if body else 540
    var y=765 if motion else 845 if body else 851
    var w=1409 if motion else 971 if body else 944
    var hh=68 if motion else 90
    var span=10 if motion else 8
    var p=v.point(x,y)
    var end=v.point(x+w,y)
    region=v.rect(x,y-28,w,hh+12)
    v.hit("mw/seek",region,"sliding")
    waveform(p.x,p.y,end.x-p.x,21. if motion else 22.)
    var by=y+31 if not motion else y+51
    v.line(x,by,x+w,by,Color("442122") if motion else Color("777474"))
    for i in span+1:
        var xx=x+float(w)*i/span
        var sec=length_s()*i/span
        if motion:
            v.text("%.2f" % sec,xx-24,y+30,16,48,1,Color("ff312f"))
        elif body:
            v.text("%d:%02d" % [floori(sec/60.),floori(sec)%60] if length_s()>=span else "%.2f" % sec,xx-25,by+23,17,50,1)
        if (i>0 or motion) and i<span:
            var q=v.point(xx+(w*.05 if motion else 0.),by)
            var height=6. if motion else 5.7
            var pts=PackedVector2Array([q+Vector2.UP*height,q+Vector2.RIGHT*height,q+Vector2.DOWN*height,q+Vector2.LEFT*height])
            if body:h.draw_colored_polygon(pts,Color("af110e"))
            steel.wire(pts,Color("ffba59") if motion else v.RED,2. if not body else 1.4,true)
    if not body and not motion and region.has_point(h.pos):
        var where1=clampf((h.pos.x-region.position.x)/region.size.x,0.,1.)
        var tip=Rect2(clampf(h.pos.x-40.,p.x,end.x-80.),p.y-19.,80.,30.)
        h.draw_rect(tip,Color("0b090af0"))
        k.center("%.2f s"%(where1*length_s()),tip,17,v.SILVER)
    if motion:filmstrip()
    var playhead=roundf(p.x+now*(end.x-p.x))
    var high=v.point(0,y-(14 if motion else 28)).y
    var low=v.point(0,901 if motion else by+7).y
    for width in [9.,5.,2.]:
        h.draw_line(Vector2(playhead,high),Vector2(playhead,low),v.RED if width==2. else Color("f7282129"),width)
    var cap=Vector2(playhead,high)
    for radius in [15.,11.,7.]:h.draw_circle(cap,radius,Color("ff171752"))
    h.draw_circle(cap,5.,v.RED)
    h.draw_circle(cap,3.,Color.WHITE)
    if bookmark>=0. and bookmark<length_s():
        var x0=roundf(p.x+bookmark/length_s()*(end.x-p.x))
        h.draw_line(Vector2(x0,high),Vector2(x0,low),Color("ffd19a"),2.,true)
func waveform(left,y,w,a):
    var peak=d.rig_menu.voice_graph if d.rig_menu.has_voice() else d.audio.graph
    var count=maxi(1,roundi(w/(4.6 if d.mode==3 else 4.12)))
    var lines=PackedVector2Array()
    lines.resize(2*count)
    for i in count:
        var u=i/float(count)
        var at=mini(peak.size()-1,floori(u*peak.size()))
        var amp=0.
        if at>=0:
            var stride=maxi(1,floori(peak.size()/float(count)))
            for j in stride:
                var pos=mini(peak.size()-1,at+j)
                amp+=absf(peak[pos])/(255.*stride)
            amp=amp*.56+absf(peak[at])*(.44/255.)
        var dx=left+w*u
        var hh=clampf((.02+pow(amp,1.32)*.96)*a,1.,a)
        lines[2*i]=Vector2(dx,y-hh)
        lines[2*i+1]=Vector2(dx,y+hh)
    h.draw_multiline(lines,Color("ef211e"),1.65,true)
func clock_box(x,y,w,ht):
    seek_box=v.rect(x,y,w,ht)
    v.hit("mw/timecode",seek_box)
    if not editing:
        # Blank the sample digits with the same red enamel as the cap.
        var band=15 if w>=140 else 11
        v.part(x,y,w,ht)
        v.blit(v.rect(x+band,y+9,w-band*2,ht-18),Rect2(x+band,y+9,4,ht-18))
        k.center(status(),seek_box,22 if w<141 else 25,Color.BLACK,true)
        v.focus(seek_box)
    else:
        steel.button(seek_box,true,v.hot(seek_box),"nav",true)
        k.center(status(),seek_box,23 if w<141 else 26,Color.BLACK,true)
func compact_controls(body):
    var x=30 if body else 35
    var play=v.rect(x,822,90 if body else 91,67)
    if not d.running():v.fixed("mw/play",x,822,90 if body else 91,67)
    else:
        v.hit("mw/play",play)
        steel.button(play,true,v.hot(play))
        steel.icon_play(play,true)
    if body:
        v.fixed("mw/mode3",124,818,120,80)
        clock_box(245,831,130,50)
        v.fixed("mw/back_frame",386,835,44,39)
        v.fixed("mw/next_frame",434,835,44,39)
        v.fixed("mw/stop",1518,832,126,48)
    else:
        v.fixed("mw/back_frame",131,836,44,49)
        v.fixed("mw/next_frame",177,836,45,49)
        clock_box(227,831,143,56)
        v.fixed("mw/mode3",396,829,122,65)
        v.fixed("mw/stop",1526,831,113,58)
func motion_controls():
    v.part(24,683,1630,57)
    v.well(198,742,1427,4)
    if d.running():v.fresh("mw/play","II    PAUSE",58,686,167,48,true,21)
    else:v.fixed("mw/play",58,686,167,48)
    v.fixed("mw/back_frame",243,687,53,46)
    v.fixed("mw/next_frame",308,687,55,46)
    clock_box(423,683,185,51)
    if fps==30:v.fixed("mw/fps",665,686,137,47)
    else:v.fresh("mw/fps",str(fps)+" FPS",665,686,137,47,false,20)
    v.key("mw/loop","LOOP",878,686,159,46,loop,true,19)
    var speed=v.rect(1086,686,224,45)
    v.hit("mw/rate",speed)
    if is_equal_approx(float(actual_rate()),1.):
        v.part(1086,686,224,45)
        v.focus(speed)
    else:
        steel.button(speed,false,v.hot(speed))
        k.center("SPEED   %.2fx"%actual_rate(),speed,20,v.RED)
    v.fixed("mw/stop",1489,687,143,46)
    if d.rig_menu.has_voice():
        v.well(26,741,171,87)
        v.fresh("mw/voice_sound","UNMUTE" if d.rig_menu.muted else "MUTE",35,748,151,42,d.rig_menu.muted,18)
        v.text("VOICE    F9",37,818,17,147,1,v.SILVER)
    else:v.fixed("mw/mute",40,748,156,79)
func filmstrip():
    v.fixed("mw/film",102,832,100,68)
    if display_strip:d.work[3].draw_strip()
    else:
        v.label("SHOW POSE STRIP",211,841,1409,45,20,v.SILVER)
        v.touch("mw/film",211,841,1409,45)
func pointer(e):
    if d.mode==0:return false
    if e is InputEventMouseButton:
        if e.pressed and editing and not seek_box.has_point(e.position):editing=false
        if e.pressed and e.button_index==2 and region.has_point(e.position):
            bookmark=length_s()*clampf((e.position.x-region.position.x)/region.size.x,0.,1.)
            return true
        if e.button_index!=1:return false
        if not e.pressed and hold=="timeline":
            hold=""
            if resume and not d.running():d.play_toggle()
            return true
        if e.pressed and region.has_point(e.position):
            hold="timeline"
            resume=d.running()
            pct_seek((e.position.x-region.position.x)/region.size.x)
            return true
    if e is InputEventMouseMotion and hold=="timeline":
        pct_seek((e.position.x-region.position.x)/region.size.x)
        return true
    return false
func action(id):
    match id:
        "play":
            if clock_s()+.0003>=length_s() and not d.running():seek_to(0.)
            d.play_toggle()
        "back_frame","next_frame":
            ensure_pose()
            var next=clock_s()+(1. if id=="next_frame" else -1.)/fps
            if next<0. and loop:next=length_s()-1./fps
            elif next>=length_s() and loop:next=0.
            seek_to(next)
        "fps":fps={24:30,30:60,60:24}[fps]
        "rate":
            var presets=[.1,.5,1.,2.,4.]
            var index=presets.find(actual_rate())
            if index<0:index=1
            d.command("pace"+str((index+1)%5))
        "loop":
            loop=not loop
            if d.live.has_data:d.live.play_loop=loop
        "stop":
            editing=false
            last_time=-1.
            bookmark=-1.
            return false
        "timecode":
            editing=not editing
            entry=""
        "film":display_strip=not display_strip
        _:return false
    h.queue_redraw()
    return true
func keypress(e):
    if not editing:return false
    if not e.pressed:return true
    if e.keycode==KEY_ESCAPE:editing=false
    elif e.keycode==KEY_BACKSPACE:entry=entry.left(maxi(0,entry.length()-1))
    elif e.keycode in [KEY_ENTER,KEY_KP_ENTER]:
        var raw=entry.replace(":","")
        var n=int(raw)
        var sec=floori(n/10000.)*60.+floori(n/100.)%100+(n%100)/float(fps)
        if not raw.is_empty():seek_to(sec)
        editing=false
    elif e.keycode>=KEY_0 and e.keycode<=KEY_9 and entry.length()<8:
        if entry.length() in [2,5]:entry+=":"
        entry+=str(e.keycode-KEY_0)
    h.queue_redraw()
    return true
