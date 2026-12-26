extends RefCounted
## A separate local capsule. Does not call Studio's save or auto-export.
const FORMAT="mw-nexus-1"
const LIMIT=8388608
var path:=""
var directory:=""
var writable:=true

func setup():
    directory=OS.get_user_data_dir()+"/Nexus"
    if DirAccess.make_dir_recursive_absolute(directory)!=OK:writable=false
    path=directory+"/settings.nx"

func read():
    if not FileAccess.file_exists(path):return {}
    var f=FileAccess.open(path,FileAccess.READ)
    if not f or f.get_length()<12 or f.get_length()>LIMIT:
        writable=false
        return {}
    var data=f.get_var(false)
    f.close()
    if not data is Dictionary or data.get("format","")!=FORMAT:
        writable=false
        return {}
    return data

func write(session):
    if not writable:return false
    var data={
        "format":FORMAT,"world":session.j.world,"gates":session.j.requested_gates,
        "lights":session.lighting.settings,"active_lights":session.lighting.enabled,"follow":session.lighting.lock_camera,
        "reflections":session.court.polished,"actor":session.main.state.duplicate(true),
        "effects":session.effects,"volume":session.volume,"mouse":session.sensitivity,
        "distance":session.j.distance,"inverted":session.invert_y
    }
    if var_to_bytes(data).size()>LIMIT-4:return false
    var tmp=path+".part"
    var f=FileAccess.open(tmp,FileAccess.WRITE)
    if not f:return false
    f.store_var(data,false)
    f.flush()
    var ok=f.get_error()==OK
    f.close()
    if not ok:return false
    return DirAccess.rename_absolute(tmp,path)==OK

func valid_actor(state,reference):
    if not state is Dictionary or state.size()>96:return false
    for name in reference:
        if not state.has(name):return false
        if typeof(reference[name])==TYPE_ARRAY:
            if not state[name] is Array or state[name].size()!=reference[name].size():return false
        if typeof(reference[name])==TYPE_DICTIONARY and not state[name] is Dictionary:return false
        if typeof(reference[name]) in [TYPE_FLOAT,TYPE_INT] and not typeof(state[name]) in [TYPE_FLOAT,TYPE_INT]:return false
    if int(state.race)<0 or int(state.race)>3 or int(state.id)<0 or int(state.id)>11:return false
    for n in state.body:
        if not (n is float or n is int) or not is_finite(n) or n<0 or n>100:return false
    return true
