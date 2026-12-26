"""Offline Blender worker. Open the original with auto-run disabled, export the visible geometry only."""
import bpy,sys,json,os,hashlib
from pathlib import Path
source,dest=map(lambda x:Path(x).resolve(),sys.argv[sys.argv.index('--')+1:][:2])
if source==dest or source.suffix.lower() not in ('.blend','.fbx') or dest.exists():
 raise ValueError('Choose a static FBX or Blender file and a fresh output')
if source.suffix.lower()=='.fbx':
 bpy.ops.wm.read_factory_settings(use_empty=True)
 result=bpy.ops.import_scene.fbx(filepath=str(source),use_anim=False,use_image_search=False)
 if 'FINISHED' not in result:raise ValueError('FBX import failed')
else:
 bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False,use_scripts=False)
if bpy.context.preferences.filepaths.use_scripts_auto_execute:raise RuntimeError('Use --disable-autoexec')
rest=None
if source.suffix.lower()=='.fbx' and len(bpy.data.armatures):
 # The import is disposable. Never apply a pose or write back to an authored FBX.
 rigs=[o for o in bpy.context.scene.objects if o.type=='ARMATURE']
 if len(rigs)!=1:raise RuntimeError('Multiple FBX skeletons. Export one character at a time.')
 rig=rigs[0]
 rig.data.pose_position='REST'
 bpy.context.view_layer.update()
 meshes=[o for o in bpy.context.scene.objects if o.type=='MESH']
 if not any(m.type=='ARMATURE' and m.object==rig for o in meshes for m in o.modifiers):
  raise RuntimeError('No skinned FBX mesh for this armature.')
 rest=dict(armature=rig.name,bones=len(rig.data.bones),method='FBX rest geometry, original animation and skin excluded')
 transforms=[o.matrix_world.copy() for o in meshes]
 for obj,world in zip(meshes,transforms):
  if obj.constraints or any(m.type!='ARMATURE' or m.object!=rig for m in obj.modifiers):
   raise RuntimeError('Export the neutral FBX without constraints or additional modifiers.')
  obj.parent=None
  obj.matrix_world=world
  obj.modifiers.clear()
  obj.vertex_groups.clear()
  obj.animation_data_clear()
 bpy.context.view_layer.update()
 print('Building a new rig from FBX rest geometry',rest,flush=True)
elif len(bpy.data.armatures) or any(o.type=='ARMATURE' or any(m.type=='ARMATURE' for m in o.modifiers) for o in bpy.data.objects):
 raise RuntimeError('An armature exists. Start from an unrigged character.')
for obj in bpy.data.objects:
 if obj.type=='MESH' and obj.vertex_groups and any(g.weight>1e-8 for v in obj.data.vertices for g in v.groups):
  raise RuntimeError('Weighted mesh in source: '+obj.name)
items=[];shapes={}
bpy.ops.object.select_all(action='DESELECT')
for obj in list(bpy.context.scene.objects):
 if obj.type not in ('CURVE','MESH','FONT','SURFACE') or not obj.visible_get():continue
 if obj.type=='MESH' and obj.vertex_groups and any(g.weight>1e-8 for v in obj.data.vertices for g in v.groups):
  raise RuntimeError('Weighted mesh in source: '+obj.name)
 if obj.data.users>1:obj.data=obj.data.copy()
 if obj.type!='MESH' or obj.modifiers:
  if obj.data.shape_keys: raise RuntimeError('Review modifiers on shape-keyed geometry first.')
  mesh=bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
  new=bpy.data.objects.new(obj.name+' fitted',mesh)
  bpy.context.collection.objects.link(new)
  new.matrix_world=obj.matrix_world
  obj=new
 if not len(obj.data.polygons):continue
 if obj.data.shape_keys:
  shapes[obj.name]=[(s.name,s.value) for s in obj.data.shape_keys.key_blocks]
  print('Original keys',obj.name,shapes[obj.name],flush=True)
  # Preserve authored neutral values. The basis alone need not be the approved appearance.
 obj.hide_select=False
 obj.select_set(True)
 items.append(obj.name)
if not items:raise RuntimeError('No visible character meshes')
print('Visible surfaces',len(items),flush=True)
settings=dict(filepath=str(dest),export_format='GLB',use_selection=True,export_animations=False,export_cameras=False,export_lights=False,export_morph=True,export_morph_normal=False,export_yup=True,export_apply=False,export_materials='EXPORT')
if rest:settings['export_skins']=False
result=bpy.ops.export_scene.gltf(**settings)
if 'FINISHED' not in result:raise RuntimeError('Export failed')
dest.with_suffix('.intake.json').write_text(json.dumps(dict(source=str(source),selected=items,shape_keys=shapes,rebuilt_from=rest),indent=2),encoding='utf-8')
print('PASS static blend input',dest,flush=True)
