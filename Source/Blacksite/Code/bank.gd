extends RefCounted
## The bank is generated locally with Tools/build_ornaments.py.
var home := ""
var meshes := {}
var shaders := {}
var skies := []
var worlds
var ok := false
const ACTOR = 1
const DECOR = 2
const FLOOR = 4
const DISTANCE = 8
const EFFECT = 16
const REFLECTED = ACTOR | DECOR | DISTANCE

func _packed(file:FileAccess,count:int,volume:bool):
    # Supply a fixed typed-array header. A mesh can only decode to float vectors.
    var header:=var_to_bytes(PackedVector3Array() if volume else PackedVector2Array())
    header.encode_u32(4,count)
    header.append_array(file.get_buffer(count*(12 if volume else 8)))
    return bytes_to_var(header)

func init(path:String)->bool:
    home=path
    worlds=load(home+"/Code/realms.gd")
    var file:=FileAccess.open(home+"/Assets/Metalwork.mwg",FileAccess.READ)
    if not file or file.get_buffer(4).get_string_from_ascii()!="MWG1":return false
    var count:=file.get_32()
    if count<=0 or count>96:return false
    for j in count:
        var label:=file.get_buffer(24).get_string_from_ascii()
        var nv:=file.get_32()
        var ni:=file.get_32()
        if nv<1 or nv>1100000 or ni>6600000 or ni%3!=0:return false
        if file.get_position()+nv*32+ni*4>file.get_length():return false
        var ar:=[]
        ar.resize(Mesh.ARRAY_MAX)
        ar[Mesh.ARRAY_VERTEX]=_packed(file,nv,true)
        ar[Mesh.ARRAY_NORMAL]=_packed(file,nv,true)
        ar[Mesh.ARRAY_TEX_UV]=_packed(file,nv,false)
        ar[Mesh.ARRAY_INDEX]=file.get_buffer(ni*4).to_int32_array()
        var part:=ArrayMesh.new()
        part.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,ar)
        meshes[label]=part
    file.close()
    ok=true
    return true

func load_sky(i:int)->bool:
    var im:=Image.load_from_file(home+"/Art/"+worlds.key(i)+".png")
    if im==null or im.is_empty():return false
    im.convert(Image.FORMAT_RGB8)
    im.generate_mipmaps()
    skies.append(ImageTexture.create_from_image(im))
    return true

func material(code:String,props:Dictionary={})->ShaderMaterial:
    if not shaders.has(code):
        var s:=Shader.new()
        var common=FileAccess.get_file_as_string(home+"/Shaders/common.gdshaderinc")
        s.code=FileAccess.get_file_as_string(home+"/Shaders/"+code+".gdshader").replace("//#shared",common)
        s.resource_name=code
        shaders[code]=s
    var result:=ShaderMaterial.new()
    result.shader=shaders[code]
    for key in props:result.set_shader_parameter(key,props[key])
    return result

func empty(parent:Node,title:String,at:=Vector3.ZERO)->Node3D:
    var n:=Node3D.new()
    parent.add_child(n)
    n.name=title
    n.position=at
    return n

func instance(parent:Node,source,mat:Material,at:=Vector3.ZERO,layer:=DECOR)->MeshInstance3D:
    var n:=MeshInstance3D.new()
    if source is String:
        n.mesh=meshes[source]
        n.name=source
    else:
        n.mesh=source
    n.material_override=mat
    n.layers=layer
    n.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    parent.add_child(n)
    n.position=at
    return n

func pane(parent:Node,span:Vector2,mat:Material,at:Vector3,layer:=DECOR)->MeshInstance3D:
    var q:=QuadMesh.new()
    q.size=span
    return instance(parent,q,mat,at,layer)
