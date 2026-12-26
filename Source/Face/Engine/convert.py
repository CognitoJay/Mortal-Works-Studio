"""Only for Blender in a disposable process. Preserve visible rest meshes and armatures."""
import json, os, sys, bpy
from pathlib import Path
args=sys.argv[sys.argv.index("--")+1:]
only_bound = args[-1:]==["--bound-only"]
if only_bound:args=args[:-1]
source, dest = (Path(i).resolve() for i in args[:2])
if source==dest or dest.exists() or dest.suffix.lower()!='.glb':
    raise ValueError("The conversion requires a new GLB in the job folder.")
if bpy.context.preferences.filepaths.use_scripts_auto_execute:
    raise RuntimeError("Run Blender with --disable-autoexec.")
kind=source.suffix.lower()
bpy.ops.wm.read_factory_settings(use_empty=True)
if kind=='.blend':
    bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False,use_scripts=False)
    if len(args)>2:
        selector=args[2]
        scene=bpy.data.scenes.get(selector)
        if not scene and selector.isdigit() and 0<int(selector)<=len(bpy.data.scenes):scene=list(bpy.data.scenes)[int(selector)-1]
        if not scene:raise ValueError("Unknown Blender scene. Use a scene name or the 1-based scene index.")
        bpy.context.window.scene=scene
elif kind=='.fbx':
    bpy.ops.import_scene.fbx(filepath=str(source),use_image_search=False,use_anim=True)
elif kind=='.obj':
    bpy.ops.wm.obj_import(filepath=str(source),forward_axis='NEGATIVE_Z',up_axis='Y')
elif kind=='.ply':
    bpy.ops.wm.ply_import(filepath=str(source))
elif kind=='.stl':
    bpy.ops.wm.stl_import(filepath=str(source))
elif kind in ('.gltf','.glb'):
    bpy.ops.import_scene.gltf(filepath=str(source))
else:
    raise ValueError("Unsupported Blender input type.")
scene=bpy.context.scene
if bpy.context.object and bpy.context.object.mode!='OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.object.select_all(action='DESELECT')
meshes=[]
rigs=set()
adapted=[]
def portable_paint(obj):
    # The exporter cannot represent an arbitrary Blender colour-node graph.
    # If one painted colour layer is the only source of pigment in a mixed
    # material, make that layer the visible glTF input in this temporary scene.
    layers=obj.data.color_attributes
    if len(layers)!=1:return
    layer=layers[0]
    for material in obj.data.materials:
        if material is None or not material.node_tree:continue
        nodes=material.node_tree.nodes
        for shader in nodes:
            if shader.type!='BSDF_PRINCIPLED':continue
            socket=shader.inputs.get('Base Color')
            if socket is None or not socket.is_linked:continue
            primary=socket.links[0].from_node
            if primary.type not in ('MIX','MIX_RGB'):continue
            origins=[primary];seen=set();paint=None;images=False
            while origins:
                cur=origins.pop()
                if cur in seen:continue
                seen.add(cur)
                if cur.type in ('TEX_IMAGE','TEX_ENVIRONMENT'):images=True
                if cur.type=='VERTEX_COLOR' and cur.layer_name in ('',layer.name):paint=cur
                for inp in cur.inputs:
                    origins.extend(link.from_node for link in inp.links)
            if paint is not None and not images:
                material.node_tree.links.new(paint.outputs['Color'],socket)
                adapted.append(dict(material=material.name,layer=layer.name))
for obj in scene.objects:
    if obj.type!='MESH' or not obj.visible_get() or not obj.data.polygons: continue
    obj.hide_select=False
    obj.select_set(True)
    if kind=='.blend':portable_paint(obj)
    meshes.append(dict(name=obj.name,vertices=len(obj.data.vertices),faces=len(obj.data.polygons),
                       keys=len(obj.data.shape_keys.key_blocks) if obj.data.shape_keys else 0,
                       modifiers=[m.type for m in obj.modifiers if m.type!='ARMATURE']))
    for mod in obj.modifiers:
        if mod.type=='ARMATURE' and mod.object:
            rigs.add(mod.object)
    if obj.parent and obj.parent.type=='ARMATURE':rigs.add(obj.parent)
if not meshes: raise RuntimeError("No visible polygon meshes. Make the face visible in the active scene.")
for arm in rigs:
    arm.data.pose_position='POSE'
    arm.hide_set(False)
    arm.hide_viewport=False
    arm.hide_select=False
    arm.select_set(True)
bpy.context.view_layer.update()
details=dict(surfaces=meshes,armatures={o.name:len(o.data.bones) for o in rigs},portable_paint=adapted,
             scene=scene.name,scene_count=len(bpy.data.scenes),
             mode='Retain bound meshes, morph targets and supported actions. Procedural modifiers excluded.')
print('MW_INTAKE',json.dumps(details),flush=True)
if only_bound and not rigs:
    if any(obj.type=='ARMATURE' for obj in scene.objects):
        raise ValueError('Ambiguous armature. Export the bound character as a GLB to preserve the original skin.')
    dest.with_suffix('.intake.json').write_text(json.dumps(details,indent=2),encoding='utf8')
else:
    result=bpy.ops.export_scene.gltf(filepath=str(dest),export_format='GLB',use_selection=True,use_active_scene=True,
          export_animations=bool(rigs),export_rest_position_armature=True,export_cameras=False,export_lights=False,export_yup=True,
          export_morph=True,export_morph_normal=False,export_apply=False,export_materials='EXPORT',
          export_skins=True,export_all_influences=True)
    if 'FINISHED' not in result or not dest.is_file():raise RuntimeError("GLB conversion failed")
    dest.with_suffix('.intake.json').write_text(json.dumps(details,indent=2),encoding='utf8')
