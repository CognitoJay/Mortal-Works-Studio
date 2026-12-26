extends RefCounted
## R12 shares the same painting service across the desk, illustration,
## performance timeline and picture/video tools. Their handlers stay intact.
var ink
var hooked:=0
func attach(s):
    var h=s.main.atelier
    var d=h.desk
    var old=d.ink
    var src=load(s.home+"/Interface/studio_ink.gd")
    if not src or not src.can_instantiate():return false
    ink=src.new()
    ink.apply(h,s.home,s.hud.kit.face,s.hud.iron,s.hud.logo,s.hud.kit.weight)
    var views=[[d,"ink"],[d.maker,"ink"],[d.maker.ui,"ink"],[d.pictures,"ink"],
        [d.pictures.pair,"ink"],[d.pictures.pair.b,"ink"],[d.pictures.movie,"ink"],
        [d.director.ui,"k"],[d.director.ui.dialogs,"k"]]
    for pair in views:
        if not pair[0] or pair[0].get(pair[1])!=old:return false
    for pair in views:
        pair[0].set(pair[1],ink)
        hooked+=1
    var director=d.director
    var workstation=load(s.home+"/Interface/console.gd")
    if not workstation or not workstation.can_instantiate():return false
    director.ui.detach()
    director.ui=workstation.new()
    director.ui.setup(director)
    var mat=ShaderMaterial.new()
    mat.shader=Shader.new()
    mat.shader.code=FileAccess.get_file_as_string(s.home+"/Interface/studio_tints.gdshader")
    h.material=mat
    # Install the four workspace views on the same desk object. Its references
    # to native projects, rigging sessions, actors and every editor stay live.
    var extension=load(s.home+"/Interface/workbench.gd")
    if not extension or not extension.can_instantiate():return false
    var all_vars={}
    for f in d.get_property_list():
        if f.usage&PROPERTY_USAGE_SCRIPT_VARIABLE:all_vars[f.name]=d.get(f.name)
    d.set_script(extension)
    for name1 in all_vars:d.set(name1,all_vars[name1])
    if not d.install(s):return false
    h.queue_redraw()
    return true
