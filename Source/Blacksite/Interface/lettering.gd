extends RefCounted
## MW Sector is drawn in Source/foundry.py. No OS typeface needs installing.
var loaded:bool:
    get:return face!=null and weight!=null
var face:FontFile
var weight:FontFile
func read_face(path:String):
    var f=FontFile.new()
    if f.load_dynamic_font(path)!=OK:return null
    f.hinting=TextServer.HINTING_LIGHT
    f.subpixel_positioning=TextServer.SUBPIXEL_POSITIONING_ONE_QUARTER
    f.generate_mipmaps=true
    f.allow_system_fallback=false
    return f
func open(path:String):
    if face and weight:return true
    var prefix=path+"/Interface/Type/MWSector-"
    face=read_face(prefix+"Medium.ttf")
    weight=read_face(prefix+"Bold.ttf")
    return face!=null and weight!=null
