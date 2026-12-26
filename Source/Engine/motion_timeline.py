"""Build a self-contained, script-free Blender playback scene with one NLA track."""
import bpy
from mathutils import Vector
import json, sys, csv, math
from pathlib import Path

files=[Path(p).resolve(strict=False) for p in sys.argv[sys.argv.index('--')+1:]]
src,dst=files[:2]
if dst.suffix.lower()!='.blend' or dst.exists() or src.parent!=dst.parent:
    raise ValueError('Choose a new playback destination next to the GLB.')
if bpy.context.preferences.filepaths.use_scripts_auto_execute:
    raise RuntimeError('Launch in an isolated Blender worker with automatic scripts disabled.')
meta=json.loads(src.with_name('Motions.json').read_text(encoding='utf-8'))
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
scene.render.fps=meta['fps']
scene.render.fps_base=1.
scene.sync_mode='FRAME_DROP'
scene.name='Mortal Works  /  Motion review'
result=bpy.ops.import_scene.gltf(filepath=str(src),bone_heuristic='TEMPERANCE',
    disable_bone_shape=True,import_pack_images=True,merge_vertices=False,import_shading='NORMALS')
if 'FINISHED' not in result:raise ValueError('Could not read playback GLB.')
rig,=[o for o in scene.objects if o.type=='ARMATURE']
meshes=[o for o in scene.objects if o.type=='MESH']
if not meshes:raise ValueError('No animated mesh.')
rig.name='Mortal Works  /  Playback'
ad=rig.animation_data
actions={}
for track in list(ad.nla_tracks):
    if len(track.strips)!=1:raise ValueError('Expected one action in each imported track.')
    strip=track.strips[0]
    strip.action.use_fake_user=True
    actions[track.name]=(strip.action,getattr(strip,'action_slot',None))
    ad.nla_tracks.remove(track)
ad.action=None
ad.use_nla=True
for bone in rig.pose.bones:bone.matrix_basis.identity()
track=ad.nla_tracks.new()
track.name='Body and clothing  /  30 fps'
relief={}
if meta.get('pose_adjustment'):
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import raised_skin
    relief=raised_skin.attach(rig,meshes)
items=meta['actions']
if set(actions)!={v['action_name'] for v in items.values()}:raise ValueError('Unexpected action names.')
# Start with a short set covering shoulders, upper back, stepping and hip flexion.
favorites=['Patrol_Walk_InPlace','Wave_Hello','Shrug_Dryly','Victory_Cheer',
           'Jog_Forward_InPlace','Lift_Heavy_Crate','Stand_To_Kneel','Kneel_To_Stand']
order=[k for k in favorites if k in items]+[k for k in items if k not in favorites]
rows=[]
cursor=1
preview=0
for i,key in enumerate(order,1):
    entry=items[key]
    count=entry['samples']
    name=entry['action_name']
    clip,slot=actions[name]
    start,end=clip.frame_range
    if abs(end-start+1-count)>.01:raise ValueError('Frame range changed at import for '+name)
    clip.name=name
    clip['motion_id']=key
    strip=track.strips.new(name,cursor,clip)
    if slot is not None:strip.action_slot=slot
    strip.action_frame_end=start+count-1
    strip.extrapolation='NOTHING'
    strip.blend_type='REPLACE'
    strip.name=name
    if abs(strip.frame_start-cursor)>.01 or abs(strip.frame_end-(cursor+count-1))>.01:
        raise ValueError('Blender retimed '+name)
    label=f"{i:03d}  {entry['title']}"
    scene.timeline_markers.new(label,frame=cursor)
    rows.append((cursor,cursor+count-1,key,name))
    cursor+=count
    if key in favorites:preview=cursor-1
if cursor-1!=meta['samples']:raise ValueError('Timeline frame count mismatch.')
def add_drape(rig,meshes,file,count):
    """Absolute keys follow the original timeline even without autoexec."""
    import numpy as np
    with np.load(file,allow_pickle=False) as f:
        ref=f['rest']
        poses=f['poses']
        index=f['index']
    matches=[]
    for obj in meshes:
        if len(obj.data.vertices)!=len(index) or obj.data.shape_keys:continue
        co=np.empty((len(index),3),'f4')
        obj.data.vertices.foreach_get('co',co.ravel())
        if np.max(abs(co-ref[index]))<.000002:matches.append(obj)
    if len(matches)!=1 or len(poses) not in (count,2*count-1):return False
    obj=matches[0]
    obj.shape_key_add(name='Basis',from_mix=False)
    keys=obj.data.shape_keys
    keys.use_relative=False
    for i,position in enumerate(poses,1):
        key=obj.shape_key_add(name=f'Drape {i:03d}',from_mix=False)
        key.interpolation='KEY_LINEAR'
        if abs(key.frame-10*i)>.01:
            obj.shape_key_clear()
            return False
        key.data.foreach_set('co',position[index].ravel())
    rig['Walking skirt']=True
    rig.id_properties_ui('Walking skirt').update(description='Playback-only skirt positions. Disable after retiming, editing the action or changing the body.')
    driver=keys.driver_add('eval_time').driver
    driver.type='SCRIPTED'
    switch=driver.variables.new()
    switch.name='enabled'
    switch.type='SINGLE_PROP'
    switch.targets[0].id=rig
    switch.targets[0].data_path='["Walking skirt"]'
    step=2 if len(poses)>count else 1
    driver.expression=f'10*enabled*max(0,min(1+{step}*(frame-1),{len(poses)}))'
    obj.data.update()
    rig.update_tag()
    return True

cloth=False
if len(files)>2 and cursor-1==meta['samples'] and len(rows)==1:
    cloth=add_drape(rig,meshes,files[2],cursor-1)
    print('Baked walking skirt',cloth,flush=True)
scene.frame_start=1
scene.frame_end=cursor-1
scene.use_preview_range=0<preview<scene.frame_end
if scene.use_preview_range:
    scene.frame_preview_start=1
    scene.frame_preview_end=preview
scene.frame_set(1)
bpy.context.view_layer.update()
points=[o.matrix_world@Vector(p) for o in meshes for p in o.bound_box]
lo=Vector([min(v[i] for v in points) for i in range(3)])
hi=Vector([max(v[i] for v in points) for i in range(3)])
span=max(max(hi-lo),.001)
if not math.isfinite(span):raise ValueError('Invalid animation bounds.')
for o in scene.objects:o.select_set(False)
bpy.context.view_layer.objects.active=rig
rig.select_set(True)
rig.show_in_front=False
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type!='VIEW_3D':continue
        view=area.spaces.active
        view.overlay.show_bones=False
        view.overlay.show_relationship_lines=False
        view.overlay.show_outline_selected=False
        view.shading.type='SOLID'
        view.shading.light='STUDIO'
        view.shading.color_type='TEXTURE'
        view.shading.show_cavity=True
        view.shading.cavity_type='WORLD'
        view.shading.curvature_ridge_factor=.75
        view.shading.curvature_valley_factor=.8
        view.clip_start=max(.0001,.001*span)
        rv=view.region_3d
        rv.view_perspective='ORTHO'
        rv.view_location=(lo+hi)*.5
        rv.view_distance=span*1.04
        rv.view_rotation=Vector((-.31,1.,-.115)).to_track_quat('-Z','Y')
guide=bpy.data.texts.new('Motion index.txt')
guide.write('MORTAL WORKS    /    BODY AND CLOTHES\n\n')
guide.write('Press Space to play. Each marker begins a separate take. Cuts between takes are intentional.\n')
if scene.use_preview_range:
    guide.write(f'The opening review covers frames 1 to {preview}. Alt P over the Timeline reveals the full library.\n')
guide.write('Use the current frame field to jump to a take. Use the NLA Editor to inspect strips.\n')
guide.write('Enable Bones under Viewport Overlays to see the skeleton. For live joint controls use the editable body file.\n\n')
if relief:
    guide.write('High reaches soften small shoulder folds. Set Shoulder crease relief to 0 on the armature to see the original GLB surface.\n\n')
if cloth:
    guide.write('Walking skirt uses baked poses for this take only. Disable Walking skirt on the armature before editing or retiming the motion.\n\n')
guide.write(meta['credit']+'\n\n')
guide.write('\n'.join(f'{a:5d} - {b:5d}    {n}' for a,b,k,n in rows))
with dst.with_name('Motion index.csv').open('w',encoding='utf-8-sig',newline='') as stream:
    writer=csv.writer(stream)
    writer.writerow(['First frame','Last frame','Motion ID','Action'])
    writer.writerows(rows)
scene['Playback']='Press Space to play. Alt P over Timeline reveals all takes. See Motion index.txt.'
scene['Actions']=len(rows)
scene['Opening preview']=preview
scene['Samples']=cursor-1
bpy.context.preferences.filepaths.save_version=0
if 'FINISHED' not in bpy.ops.wm.save_as_mainfile(filepath=str(dst),compress=True):
    raise RuntimeError('Could not save the Blender playback scene.')
if cloth:files[2].with_suffix('.ok').touch()
print('Saved',len(rows),'actions,',cursor-1,'frames. Preview',preview)
