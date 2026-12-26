extends RefCounted
## The modal keeps the original picker, project and export options on the
## existing session. Each action is dispatched to exactly one fitting route.
var desk
var v
var sess
var app
var choice="both"
var next_tab=""
var preview=false
var failure=""
var warning=""
var retry_file=""
var audio
var track_owner
var voice_clip=""
var voice_graph=PackedByteArray()
var muted=false
var last_time=-1.
var last_rate=1.
var lag=0.
var starts=0
var drift=0.
var latency=0.
var busy_open=false
var clothing_path=""
const TITLES={"both":"RIG ENTIRE CHARACTER","body":"RIG BODY","cloth":"RIG CLOTHING","face":"RIG FACE","preview":"RIG FACE AND PREVIEW SPEECH"}

func setup(parent,graphics):
    desk=parent
    v=graphics
    sess=desk.session
    app=desk.g.get_tree().root.get_meta("mw_app",null)
    audio=AudioStreamPlayer.new()
    audio.name="Dialogue"
    desk.g.add_child(audio)
    latency=clampf(AudioServer.get_output_latency(),0.,.18)

func data():
    if desk.live.has_data and desk.live.report.get("result","")!="":return desk.live.report
    return sess.completed

func loaded():
    return desk.live.has_data and not data().get("result","").is_empty()

func path_of_face():
    var record=data()
    var project=str(record.get("face_project",""))
    return project if project and FileAccess.file_exists(project) else str(record.get("result",""))

func show_editor(path,tab="Controls",test=false):
    if not app:
        desk.tell("Use Start Mortal Works to open the performance editor.")
        return
    desk.panel=""
    if desk.live.has_data and desk.live.playing:desk.play_toggle()
    app.present(desk,path,tab,test)

func build():
    choice=sess.mode if sess.mode in ["face","both","body"] else "both"
    preview=false
    next_tab=""
    sess.clothing=""
    sess.clothes_only=false
    clothing_path=""
    if loaded() and desk.showing:
        sess.source_type=1
        sess.source=data().result
        choice="face" if desk.mode==2 and desk.live.controls.is_empty() else "both"
        sess.mode=choice
    elif sess.source_type==0:
        choice="both"
        sess.mode=choice

func panel():
    var w=desk.h
    w.draw_rect(Rect2(0,0,1600,900),Color("030304c4"))
    v.iron.panel(v.rect(392,76,888,796),12.,1.)
    v.text("BUILD RIG",444,142,33,455,0,v.RED,true)
    v.fresh("mw/dismiss","CLOSE",1110,103,122,46,false,17)
    v.line(435,168,1230,168,Color("594e4e"))
    v.text("SOURCE",446,207,19,200,0,v.SILVER,true)
    var current=loaded() and sess.source_type!=0 and str(sess.source)==str(data().get("result",""))
    v.fresh("mw/native","CURRENT CREATOR",442,224,247,50,sess.source_type==0)
    v.fresh("mw/choose","CHOOSE GLB / FBX / BLEND",698,224,278,50,sess.source_type!=0 and not current,17)
    if loaded():
        v.fresh("mw/active_rig","LOADED CHARACTER",985,224,244,50,current,17)
    else:
        v.fresh("mw/face_project","OPEN FACE PROJECT",985,224,244,50,false,17)
    var source_label="Create    /    "+str(desk.actor_name()) if sess.source_type==0 else str(sess.source).replace("\\","/").get_file()
    v.text(source_label,446,305,19,774,0,v.SILVER)
    v.line(435,328,1230,328,Color("524846"))
    v.text("FITTING",446,363,19,300,0,v.SILVER,true)
    for i in 4:
        var action=["both","body","cloth","face"][i]
        var id=["fit0","fit1","clothes","fit2"][i]
        v.fresh("mw/"+id,["ENTIRE CHARACTER","BODY","CLOTHING","FACE"][i],[442,691,843,1053][i],380,[240,143,201,176][i],53,choice==action,18)
    if choice=="cloth":
        v.fresh("mw/choose_garment","ADD GARMENT GLB",442,448,313,46,clothing_path!="",17)
        v.text(clothing_path.get_file() if clothing_path else "Use the outfit already on the character",774,480,17,448,0,v.SILVER)
    else:
        v.fresh("mw/preview_face","RIG FACE AND PREVIEW SPEECH",442,448,317,46,choice=="preview",16)
        v.fresh("mw/edit_channels","EDIT EXPRESSIONS",768,448,223,46,false,17)
        v.fresh("mw/dialogue","CREATE / EDIT DIALOGUE",1000,448,229,46,false,16)
    var expl="Fit the body and clothes first. Keep existing skin weights on imported rigs."
    if choice=="body":expl="Fit the body and outfit with the current body tools. Existing skin stays intact."
    if choice=="cloth":expl="Fit the attached outfit or transfer weights to a separate, aligned garment."
    if choice=="face":expl="Add facial controls and speech shapes. Keep the existing body and outfit."
    if choice=="preview":expl="Fit the face, then play a test line in the performance editor."
    if choice=="both" and clothing_path:expl="Extra layer   /   "+clothing_path.get_file()+"   /   Body, clothing, then face"
    v.text(expl,446,532,18,780,0,v.SILVER)
    v.line(435,554,1230,554,Color("524846"))
    if sess.source_type==0:
        if choice=="both":
            v.fresh("mw/clear_garment" if clothing_path else "mw/choose_garment","REMOVE LAYER" if clothing_path else "+ GARMENT GLB",442,582,217,44,not clothing_path.is_empty(),16)
        else:v.text("CREATOR DETAIL",446,611,18,218,0,v.SILVER,true)
        for i in 3:v.fresh("mw/quality"+str(i),["PORTRAIT","GAME","DISTANCE"][i],669+188*i,582,181,44,sess.quality==i,17)
    else:
        if choice=="both":
            v.fresh("mw/clear_garment" if clothing_path else "mw/choose_garment","REMOVE LAYER" if clothing_path else "+ GARMENT GLB",442,582,249,44,not clothing_path.is_empty(),17)
            v.text("Orientation and anatomy     /     Automatic",719,611,19,504,0,v.SILVER)
        elif choice=="cloth" and clothing_path:
            v.fresh("mw/clear_garment","REMOVE LAYER",442,582,249,44,false,17)
        else:v.text("Orientation and anatomy     /     Automatic",446,611,19,770,0,v.SILVER)
    v.fresh("mw/topology","KEEP TOPOLOGY",442,647,254,45,sess.keep,17)
    v.fresh("mw/blend","EDITABLE BLENDER COPY",706,647,286,45,sess.blend,17)
    v.fresh("mw/face_files","FACE OPTIONS",1002,647,227,45,false,17)
    var detail="New results go to a separate project. Your source file stays unchanged."
    if sess.keep:detail="Original topology can limit lip opening and the creation of missing features."
    v.text(detail,446,729,17,775,0,v.SILVER)
    v.fresh("mw/run",TITLES[choice],442,762,787,68,true,24)

func use_file():
    if not loaded():return
    sess.source=data().result
    sess.source_type=1
    desk.h.queue_redraw()

func choose_garment():
    var picker=FileDialog.new()
    picker.use_native_dialog=false
    picker.name="StudioGarment"
    picker.access=FileDialog.ACCESS_FILESYSTEM
    picker.file_mode=FileDialog.FILE_MODE_OPEN_FILE
    picker.filters=PackedStringArray(["*.glb ; Garment GLB"])
    picker.title="Choose an aligned garment"
    if app:
        picker.theme=load("res://paint.gd").style()
        picker.add_theme_stylebox_override("panel",load("res://paint.gd").box(Color("1b1a1c"),2,16,14,Color("777276")))
    if sess.source and FileAccess.file_exists(sess.source):picker.current_dir=sess.source.get_base_dir()
    picker.exclusive=true
    desk.g.add_child(picker)
    picker.file_selected.connect(func(file):
        clothing_path=file
        desk.h.queue_redraw()
        picker.queue_free())
    picker.canceled.connect(picker.queue_free)
    picker.popup_centered_ratio(.62)

func choose(id):
    if id=="clear_garment":
        clothing_path=""
        desk.h.queue_redraw()
        return true
    if id=="active_rig":
        use_file()
        return true
    if id=="choose_garment":
        choose_garment()
        return true
    if id in ["face_files","face_project"]:
        show_editor("","Fit")
        return true
    if id in ["edit_channels","dialogue"]:
        var tab="Speech" if id=="dialogue" else "Controls"
        if loaded() and sess.source_type==1 and sess.source==data().result and not desk.live.controls.is_empty():
            show_editor(path_of_face(),tab)
        else:
            next_tab=tab
            sess.mode="face" if loaded() and sess.source_type==1 and sess.source==data().result else "both"
            sess.clothing=clothing_path if sess.mode=="both" else ""
            desk.panel=""
            sess.build()
        return true
    if id=="preview_face":
        choice="preview"
        sess.mode="face"
        desk.h.queue_redraw()
        return true
    if id=="clothes":
        choice="cloth"
        sess.mode="body"
        desk.h.queue_redraw()
        return true
    if id in ["fit0","fit1","fit2"]:
        choice=["both","body","face"][int(id.right(1))]
        sess.mode=choice
        desk.h.queue_redraw()
        return true
    if id=="run":
        preview=choice=="preview"
        next_tab="Speech" if preview else ""
        sess.clothes_only=choice=="cloth"
        sess.clothing=clothing_path if choice in ["cloth","both"] else ""
        sess.mode="body" if sess.clothes_only else ("face" if preview else choice)
    return false

func applied(report):
    var link=sess.return_project
    sess.return_project=""
    if link and FileAccess.file_exists(link):
        report["face_project"]=link
        sess.completed["face_project"]=link
        if desk.live.has_data:desk.live.report["face_project"]=link
    var tab=next_tab
    var play_now=preview
    next_tab=""
    preview=false
    sess.clothes_only=false
    sess.clothing=""
    if report.get("face_error",""):
        desk.tell("Body saved. Face needs review. Choose Face Rig to retry.",8.)
        return
    if not report.get("result",""):return
    voice_clip=""
    voice_graph.clear()
    last_time=-1.
    track_owner=null
    audio.stop()
    audio.stream=null
    if report.get("voice_clip","") and report.voice_clip in desk.live.clips:
        voice_clip=report.voice_clip
        track_owner=desk.live.model
        var wave=str(report.get("voice_wav","")).replace("\\","/")
        if wave and FileAccess.get_sha256(wave)==report.get("voice_sha256",""):
            audio.stream=AudioStreamWAV.load_from_file(wave)
            build_graph()
        if link:
            desk.panel=""
            desk.set_mode(3)
            desk.live.begin(voice_clip,true)
            desk.clip_offset=maxi(0,desk.clip_list().find(voice_clip))
            if report.get("voice_warning",""):desk.tell(report.voice_warning,6.)
    if report.get("face_channels",[]).size()>0:
        desk.tell("%s joints   /   %s facial controls"%[report.get("joints",0),report.face_channels.size()],3.)
    if tab and report.get("face_project",""):
        show_editor(report.face_project,tab,play_now)

func has_voice():
    return audio.stream!=null and desk.live.has_data and is_instance_valid(track_owner) and desk.live.model==track_owner and desk.live.selected==voice_clip

func build_graph():
    var sound=audio.stream
    if not sound or sound.format!=AudioStreamWAV.FORMAT_16_BITS:return
    var bytes=sound.data
    var channels=2 if sound.stereo else 1
    var block=maxi(1,roundi(sound.mix_rate/240.))*channels*2
    var end=bytes.size()-1
    var stride=maxi(1,int(block/(160*channels)))*channels*2
    for i in range(0,end,block):
        var high=0
        for j in range(i,mini(i+block,end),stride):
            high=maxi(high,absi(bytes.decode_s16(j)))
            if channels==2 and j+2<end:high=maxi(high,absi(bytes.decode_s16(j+2)))
        voice_graph.append(roundi(sqrt(high/32768.)*255.))

func toggle_mute():
    muted=not muted
    desk.tell("Dialogue muted" if muted else "Dialogue on",1.6)
    if muted:audio.stop()
    last_time=-1.

func tick(seconds):
    if not audio.stream:return
    var live=desk.live
    var valid=not muted and has_voice() and live.playing and desk.mode in [1,2,3] and desk.showing and live.duration>0.
    var length=audio.stream.get_length()
    if not valid or live.elapsed>=length-.002:
        if audio.playing:audio.stop()
        last_time=-1.
        return
    var t=clampf(live.elapsed,0.,length)
    var speed=clampf(live.rate,.1,4.)
    var jump=t<last_time-.006 or absf(t-last_time-seconds*speed)>.065 or absf(speed-last_rate)>.001
    lag=maxf(0.,lag-seconds)
    var start=last_time<0. or jump or not audio.playing and t<length-.15*speed
    if start:
        audio.pitch_scale=speed
        audio.play(minf(t+latency*speed,length-.002))
        starts+=1
        lag=.1+latency
    elif lag<=0. and audio.playing:
        var clock=audio.get_playback_position()+(AudioServer.get_time_since_last_mix()-latency)*speed
        drift=clock-t
        if absf(drift)>.010*speed:
            var synced=clampf(maxf(last_time,t+drift*(.6 if absf(drift)<.04*speed else 1.)),0.,live.duration-.001)
            if absf(t-synced)>.0001:live.seek(synced/live.duration)
    last_time=live.elapsed
    last_rate=speed
