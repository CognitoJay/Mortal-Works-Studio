extends Node
## The editor, character creator and Studio viewport share one Window.
## Mount the original, verified Studio pack before loading its workspace classes.
const BASE_SHA="29f04dda0c3238c8a61000126c4e0d15803c329637beb66571a067d36741b61e"
const Editor=preload("res://desk.tscn")
var home=""
var base=""
var shell
var sheet:CanvasLayer
var face
var caller
var previous_title=""
var previous_minimum:Vector2i
var prior_paused=false
var requested_tab=""
var preview=false

func _ready():
    home=OS.get_executable_path().get_base_dir() if OS.has_feature("template") else ProjectSettings.globalize_path("res://").trim_suffix("/").get_base_dir().get_base_dir()
    home=home.replace("\\","/").simplify_path()
    base=home+"/Blacksite"
    OS.set_environment("MW_STUDIO_ROOT",home+"/")
    OS.set_environment("MW_NEXUS",base)
    OS.set_environment("MW_PY",home+"/Runtime/pythonw.exe")
    OS.set_environment("PYTHONDONTWRITEBYTECODE","1")
    OS.set_environment("PYTHONNOUSERSITE","1")
    if "--nexus" in OS.get_cmdline_user_args():OS.set_environment("NX_ENTRY","")
    elif OS.get_environment("NX_TEST")!="yes":OS.set_environment("NX_ENTRY","director")
    get_tree().root.set_meta("mw_app",self)
    boot.call_deferred()

func fail(reason:String):
    push_error(reason)
    if OS.get_environment("NX_TEST")!="yes" and DisplayServer.get_name()!="headless":
        OS.alert(reason,"Mortal Works Studio")
    get_tree().quit(2)

func boot():
    var pack=home+"/Build/Mortal-Works.exe"
    if FileAccess.get_sha256(pack)!=BASE_SHA:
        fail("The Studio pack is missing or damaged. Run Verify Studio.ps1 in the application folder.")
        return
    if not ProjectSettings.load_resource_pack(pack,true):
        fail("Studio could not open its base pack.")
        return
    var win=get_tree().root
    win.content_scale_size=Vector2i(1600,900)
    win.content_scale_aspect=Window.CONTENT_SCALE_ASPECT_KEEP
    win.content_scale_mode=Window.CONTENT_SCALE_MODE_VIEWPORT
    var main=load(base+"/application.gd")
    if not main or not main.can_instantiate():
        fail("The Blacksite workspace is incomplete. Verify the application files.")
        return
    shell=main.new()
    shell.name="Studio"
    add_child(shell)

func present(d,source:String,tab:String,play_example:=false):
    if is_instance_valid(sheet) or d.session.busy:return
    caller=d
    caller.panel=""
    prior_paused=get_tree().paused
    previous_title=get_window().title
    previous_minimum=get_window().min_size
    requested_tab=tab
    preview=play_example
    sheet=CanvasLayer.new()
    sheet.layer=111
    sheet.process_mode=Node.PROCESS_MODE_ALWAYS
    add_child(sheet)
    get_tree().paused=true
    face=Editor.instantiate()
    face.set_meta("embedded",true)
    if OS.get_environment("NX_TEST")=="yes":face.set_meta("testing",true)
    face.project_ready.connect(loaded_face)
    face.leave_workspace.connect(return_to_studio)
    sheet.add_child(face)
    if source:
        if source.get_extension().to_lower()=="mwface":face.open_project(source)
        else:face.accept_paths(PackedStringArray([source]))

func loaded_face():
    if not face or not face.loaded:return
    if requested_tab:
        face.inspector.show_tab(requested_tab)
        requested_tab=""
    if preview:
        preview=false
        if face.timing.get("clip","") and face.take==face.timing.clip:
            if not face.playing:face.toggle_play()
        else:
            face.begin([{"mode":"speech","test_line":true,"project":face.project_path,"motion":"@speech" if face.project.get("gesture") else ""}])

func return_to_studio(file:String,project:String):
    if not is_instance_valid(sheet):return
    face.narrator.stop()
    get_window().title=previous_title
    get_window().min_size=previous_minimum
    var d=caller
    caller=null
    face=null
    var old_sheet=sheet
    sheet=null
    old_sheet.queue_free()
    get_tree().paused=prior_paused
    d.h.queue_redraw()
    if file:
        d.session.inspect(file)
        d.session.return_project=project
    else:
        d.tell("Back in Studio")
