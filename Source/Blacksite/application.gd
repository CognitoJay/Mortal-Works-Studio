extends Node
@onready var root=get_tree().root
## Local add-on entry point for the pinned Mortal Works Studio runtime.
var base=OS.get_environment("MW_NEXUS").replace("\\","/").trim_suffix("/")
var studio=OS.get_environment("MW_STUDIO_ROOT").replace("\\","/").trim_suffix("/")
var session
var studio_scene
var warmup
var task
var log_time
var headless=DisplayServer.get_name()=="headless"
func _ready():
    log_time=Time.get_ticks_msec()
    boot.call_deferred()

func stop(reason:String):
    push_error("Celestial Nexus startup stopped. "+reason)
    if warmup:warmup.message="Could not start  /  "+reason
    get_tree().quit(2)

func boot():
    if base.is_empty() or not FileAccess.file_exists(base+"/Assets/Metalwork.mwg"):
        stop("Launch with Start Celestial Nexus.cmd")
        return
    if not ResourceLoader.exists("res://main.tscn") or not FileAccess.file_exists("res://director/motions.bin"):
        stop("Missing Studio scene or motion library")
        return
    var start=load(base+"/Interface/intro.gd")
    if not start or not start.can_instantiate():
        stop("Missing loading screen")
        return
    warmup=start.new()
    root.add_child(warmup)
    var direct=OS.get_environment("NX_ENTRY")=="director"
    root.title="Mortal Works   /   Blacksite Studio" if direct else "Mortal Works   /   Celestial Nexus"
    await get_tree().process_frame
    var bank_source=load(base+"/Code/bank.gd")
    if not bank_source or not bank_source.can_instantiate():
        stop("Missing geometry reader")
        return
    var bank=bank_source.new()
    if not bank.init(base):
        stop("Invalid local mesh bank")
        return
    for i in 9:
        warmup.advance(.04+.04*i,bank.worlds.title(i))
        await get_tree().process_frame
        if not bank.load_sky(i):
            stop("Missing panorama "+bank.worlds.key(i))
            return
    warmup.advance(.47,"Mortal Works Studio")
    await get_tree().process_frame
    studio_scene=load("res://main.tscn").instantiate()
    root.add_child(studio_scene)
    get_tree().current_scene=studio_scene
    for i in 4:await get_tree().process_frame
    var desk=studio_scene.atelier.desk
    desk.session.root=studio
    var runs=OS.get_environment("MW_NEXUS_RUNS").replace("\\","/").trim_suffix("/")
    if runs.is_empty():runs=base+"/Runs"
    DirAccess.make_dir_recursive_absolute(runs)
    desk.session.work=runs
    warmup.advance(.65,"Character")
    await get_tree().process_frame
    desk.on_start=false
    desk.set_mode(0)
    studio_scene.atelier.hero(0,false)
    studio_scene.atelier.switch(3)
    for i in 3:await get_tree().process_frame
    warmup.advance(.82,"Armillary")
    await get_tree().process_frame
    var level=load(base+"/Interface/player.gd")
    if not level or not level.can_instantiate():
        stop("Missing world controller")
        return
    session=level.new()
    session.name="Nexus"
    root.add_child(session)
    if not session.setup(studio_scene,bank):
        stop("Missing scene module")
        return
    # A new Blacksite project opens on the robed Cael preset. Existing saves
    # remain authoritative, including the character returning from Nexus.
    if direct and not FileAccess.file_exists(session.profile.path):session.edit_actor("hero1")
    if direct and not session.start_studio():
        stop("Could not open Director")
        return
    warmup.advance(1.,"Blacksite Studio" if direct else "Celestial Nexus")
    for i in 5:await get_tree().process_frame
    print("NEXUS ready in ",Time.get_ticks_msec()-log_time," ms  rendering ",RenderingServer.get_current_rendering_method(),"  profile ",OS.get_user_data_dir())
    warmup.queue_free()
    warmup=null
    if OS.get_environment("NX_TEST")=="yes":
        var which=OS.get_environment("NX_CASE")
        var interface_checks=["mouse","pointer","blacksite","workspaces","create_controls","body_controls","face_controls","motion_controls","build_roundtrip","rigreview","showcase","face_install","face_cast","face_voice","face_panel","probe_native","face_focus","face_frame","face_join","face_board","face_director","face_fail","face_bust","face_movie","face_fix","face_take","face_raw"]
        if which not in interface_checks and which not in ["gallery","feature","tour","bench","journeys","animation","lighting","studio","capture","live","input","shot"]:which="scenario"
        var scenario=load(base+("/Interface/Checks/" if which in interface_checks else "/QA/")+which+".gd")
        if not scenario or not scenario.can_instantiate():
            stop("Missing QA scenario")
            return
        task=scenario.new()
        task.process_mode=Node.PROCESS_MODE_ALWAYS
        root.add_child(task)
        task.run(session)

func _process(_d):
    if not is_instance_valid(session) and Time.get_ticks_msec()-log_time>90000:
        stop("Timed out while loading Studio")
    return false
