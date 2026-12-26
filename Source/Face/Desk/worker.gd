extends Node
# Jobs run in the same isolated interpreter as Auto Face.cmd. The tools never
# overwrite source models and the editor only opens a GLB after readback.
signal progress(percent:float,message:String)
signal complete(mode:String,result:Dictionary)
signal problem(mode:String,message:String)
var base:String
var pid:int=-1
var mode:String=""
var request=""
var response=""
var elapsed=0.
var delay=0.
var finished=0.
var last=-1.
var serial=0

func _ready():
	base=OS.get_environment("MW_STUDIO_ROOT").path_join("Face")
	base=base.replace("\\","/")
	DirAccess.make_dir_recursive_absolute(base.path_join("Cache/Temp"))
	DirAccess.make_dir_recursive_absolute(base.path_join("Runs"))
	set_process(false)

func busy():return not mode.is_empty()

func start(data:Dictionary):
	if busy():return
	var py=base.path_join("Runtime/pythonw.exe")
	if not FileAccess.file_exists(py):py=base.path_join("Runtime/python.exe")
	var script=base.path_join("Engine/jobs.py")
	if not (FileAccess.file_exists(py) and FileAccess.file_exists(script)):
		problem.emit(data.mode,"The local engine is incomplete. Keep the app beside Engine and Runtime.")
		return
	serial+=1
	var ticket="editor-%d-%d-%d"%[OS.get_process_id(),Time.get_ticks_usec(),serial]
	request=base.path_join("Cache/"+ticket+".json")
	response=base.path_join("Cache/"+ticket+".result.json")
	var file=FileAccess.open(request,FileAccess.WRITE)
	if not file:
		problem.emit(data.mode,"Cannot create a job in the local Cache folder. Check write access.")
		return
	file.store_string(JSON.stringify(data,"",false,true))
	file.close()
	mode=data.mode
	pid=OS.create_process(py,["-B","-X","utf8",script,request],false)
	if pid<0:
		fail("Could not start the local facial engine.")
		return
	last=-1.
	elapsed=0.
	delay=0.
	finished=0.
	set_process(true)
	progress.emit(0,"Preparing the character" if mode=="fit" else "Starting the local job")

func clean():
	set_process(false)
	mode=""
	pid=-1
	if FileAccess.file_exists(request):DirAccess.remove_absolute(request)
	if FileAccess.file_exists(response):DirAccess.remove_absolute(response)

func fail(message:String):
	var label=mode
	clean()
	problem.emit(label,message)

func _process(dt):
	elapsed+=dt
	delay-=dt
	if delay>0.:return
	delay=.12
	var live=OS.is_process_running(pid)
	var status={}
	if FileAccess.file_exists(response):
		var contents=FileAccess.get_file_as_string(response)
		if contents:
			var packet=JSON.new()
			if packet.parse(contents)==OK and packet.data is Dictionary:status=packet.data
	match status.get("state",""):
		"running":
			if last!=status.percent:
				last=status.percent
				progress.emit(last,status.message)
		"done":
			var ended=mode
			clean()
			complete.emit(ended,status)
			return
		"failed":
			fail(status.message)
			return
	if not live:
		finished+=.12
		if finished>1.4:fail("The worker exited early. Check the local job log in Cache.")
