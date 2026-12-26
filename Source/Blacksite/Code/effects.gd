extends Node
## Independent, synthesized environmental noise, footfalls and mechanisms.
## No score or voice. Optional event capture is used by the deterministic QA tour.
const BEDS=["hush","hush","grove","current","fire","hush","rain","hush","hush"]
const FILES=["hush","grove","current","fire","rain","step0","step1","step2","step3","lift","land","open","gate","hide","through","click","jump"]
var controller
var j
var streams:={}
var pool:=[]
var beds:=[]
var step:=-1
var last_ground:=true
var last_open:=true
var world:=-1
var disabled:=false
var cursor:=0
var elapsed:=0.
var record:=false
var events:=[]
var ready_for_audio:=false
var last_landing:=0.
func setup(s):
    controller=s
    j=s.j
    for key in FILES:
        var name_file=s.home+"/Assets/Effects/"+key+".wav"
        if not FileAccess.file_exists(name_file):continue
        var sample=AudioStreamWAV.load_from_file(name_file)
        if sample==null:continue
        if key in BEDS:
            sample.loop_mode=AudioStreamWAV.LOOP_FORWARD
            sample.loop_end=sample.data.size()/2
        streams[key]=sample
    for i in 10:
        var player=AudioStreamPlayer.new()
        add_child(player)
        pool.append(player)
    for k in ["hush","grove","current","fire","rain"]:
        if not streams.has(k):continue
        var player=AudioStreamPlayer.new()
        add_child(player)
        player.stream=streams[k]
        player.volume_db=-80.
        player.play()
        beds.append({"voice":player,"key":k,"amount":0.})
    ready_for_audio=streams.size()==FILES.size()

func mute(value:bool):
    disabled=value
    if value:
        for item in pool:item.stop()
        for bed in beds:
            bed.amount=0.
            bed.voice.volume_db=-80.

func play_clip(key:String,intensity:=.5,pitch:=1.):
    if disabled or not streams.has(key):return
    var gain:int=int(controller.volume)
    if gain<=0:return
    var amount:float=gain*.01*intensity
    if record:events.append([elapsed,key,amount,pitch])
    var voice:AudioStreamPlayer=pool[cursor]
    cursor=(cursor+1)%pool.size()
    voice.stop()
    voice.stream=streams[key]
    voice.pitch_scale=pitch
    voice.volume_db=linear_to_db(amount)
    voice.play()

func changed(kind:int):
    if kind==j.DESCENT:play_clip("land",.68)
    if kind==j.ASCENT:play_clip("lift",.72)
    if kind==j.CROSSING:play_clip("through",.817)
    if kind==j.EXPLORE:last_landing=j.now

func summon(enabled:bool):
    play_clip("gate" if enabled else "hide",.682)

func lead_world(w:int):
    if record:events.append([elapsed,"bed",BEDS[w],controller.volume*.01])
    world=w

func update(dt:float):
    if disabled:return
    if world!=j.world:lead_world(j.world)
    for bed in beds:
        var level:float=controller.volume*.00273 if bed.key==BEDS[world] else 0.
        bed.amount=move_toward(bed.amount,level,dt*.272)
        bed.voice.volume_db=linear_to_db(maxf(.00008,bed.amount))
    if last_open!=j.opening:
        last_open=j.opening
        if j.mode!=j.CROSSING:
            if last_open:play_clip("open",.66)
            else:play_clip("open",.28,.773)
    if j.exploring():
        if last_ground and not j.on_ground:play_clip("jump",.42)
        if not last_ground and j.on_ground:
            play_clip("step0",.797,.824)
            last_landing=j.now
        var beat=floori(j.step_clock*2.+.022)
        if beat!=step and j.motion>.42 and j.on_ground and j.now-last_landing>.139:
            var k=posmod(beat,4)
            var volume:float=lerpf(.421,.651,j.jog)
            play_clip("step"+str(k),volume,.978+k*.019)
        step=beat
    last_ground=j.on_ground
    elapsed+=dt
