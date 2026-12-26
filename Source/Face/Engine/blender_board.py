"""Build a script-free, editable Blender animation scene in an isolated process.

One scene, explicit master controls, and additive shape blocks for the board.
Original glTF channels and actions remain available to the animator.
"""
import bpy,json,math,sys
import numpy as np
from pathlib import Path
from mathutils import Matrix,Vector

if bpy.context.preferences.filepaths.use_scripts_auto_execute:
    raise RuntimeError('This tool needs Blender with automatic script execution disabled.')
job_path=Path(sys.argv[sys.argv.index('--')+1]).resolve()
job=json.loads(job_path.read_text('utf8'))
out=job_path.with_name('Character.blend')
if out.exists():raise RuntimeError('A character scene already exists.')
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
scene.render.fps=30
scene.render.fps_base=1.
scene.frame_start=0
scene.frame_end=160
bpy.ops.import_scene.gltf(filepath=job['rig'],merge_vertices=False,import_pack_images=True)
actor=list(scene.objects)
selected=job.get('selected','')
shapes={}
binding=job.get('bindings',{})
stats={'version':bpy.app.version_string,'selected':selected,'controls':{},'actions':[a.name for a in bpy.data.actions],
       'mesh_channels':{},'dialogue_tracks':0,'retained_bones':{}}
# Keep imported action slots available, including body motion. Do not mix a
# source idle pose with dialogue or a pose chosen in the facial editor.
for a in bpy.data.actions:a.use_fake_user=True
for obj in actor:
    if obj.type=='ARMATURE':
        stats['retained_bones'][obj.name]=len(obj.data.bones)
        obj.hide_set(True)
    k=obj.data.shape_keys if obj.type=='MESH' else None
    for block in (obj,k):
        if not block or not block.animation_data:continue
        anim=block.animation_data
        anim.action=None
        for track in anim.nla_tracks:
            active=bool(selected and block==k and track.name==selected)
            track.mute=not active
            if active:
                stats['dialogue_tracks']+=1
                for strip in track.strips:
                    strip.extrapolation='NOTHING'
                    scene.frame_end=max(2,math.ceil(strip.frame_end))
    if not k:continue
    if k.as_pointer() in shapes:continue
    present={n for n in job['controls'] if binding.get(n,n) in k.key_blocks}
    if not present:continue
    for name in present:k.key_blocks[binding.get(name,name)].value=0. if selected else job['values'].get(name,0.)
    shapes[k.as_pointer()]=(obj,k,present)
    stats['mesh_channels'][obj.name]=len(present)
if not shapes:raise ValueError('The imported character has no supported facial channels.')
if selected and not stats['dialogue_tracks']:raise ValueError('The active dialogue action was not imported.')
frame=job['frame']
conv=Matrix(((1,0,0),(0,0,-1),(0,1,0)))
rotation=conv@Matrix(frame['axes'])
origin=conv@Vector(frame['origin'])
unit=frame['scale']
def local(point):
    return origin+rotation@Vector(point)*unit

def section(name):
    collection=bpy.data.collections.new(name)
    scene.collection.children.link(collection)
    return collection
board=section('MW   •   Face board')
studio=section('MW   •   Camera and studio')
widgets=section('MW   •   Widget sources')
widgets.hide_render=True
arm=bpy.data.armatures.new('MW   •   Face controls')
rig=bpy.data.objects.new('MW Face',arm)
board.objects.link(rig)
rig.matrix_world=Matrix.LocRotScale(local((131.,-8.,5.)),rotation.to_quaternion(),Vector((unit,unit,unit)))
rig.show_in_front=True
rig.hide_render=True
arm.display_type='WIRE'
arm.show_names=False
arm.show_axes=False
rig['Instructions']='Pose Mode   •   Select a handle, press G then Y. Use Alt+G to reset. Key Location with I.'
rig['File']=Path(job['rig']).name
rig['Motion']=selected or 'Additive controls on the current pose'
scene.transform_orientation_slots[0].type='LOCAL'
bpy.ops.object.select_all(action='DESELECT')
rig.select_set(True)
bpy.context.view_layer.objects.active=rig
bpy.ops.object.mode_set(mode='EDIT')
control_data=[]
def add_handle(name,label,x,y,pose,kind='speech',axis=1,travel=6.):
    if not any(any(key in names and amount for key,amount in pose.items()) for obj,k,names in shapes.values()):return
    bone=arm.edit_bones.new(name)
    bone.head=(x,y,.0)
    bone.tail=(x,y+1.,.0)
    bone.roll=0.
    bone.use_deform=False
    control_data.append(dict(name=name,label=label,x=x,y=y,pose=pose,kind=kind,axis=axis,travel=travel))

# Labels and movement bounds are in the same relative unit as the facial fit.
for i,pose in enumerate(['eyeBlinkRight','eyeBlinkLeft','Left','Right','Up','Down']):
    x=(i-2.5)*18.5
    value={pose:1.} if i<2 else job['library'].get(pose,{})
    add_handle('Eyes.'+pose,['Blink.R','Blink.L','Look L','Look R','Look up','Down'][i],x,46.,value,'eyes')
for i,pose in enumerate(['Open','Smile','Concern','Anger','Surprise','Puff']):
    add_handle('Act.'+pose,'Jaw' if pose=='Open' else pose,(i-2.5)*18.5,24.,job['library'].get(pose,{}),'face')
for i,pose in enumerate(job['sounds']):
    add_handle('Say.'+pose,pose,((i%6)-2.5)*18.5,-1.-16.8*(i//6),job['library'].get(pose,{}))
for i,pose in enumerate(['mouthPucker','mouthFunnel','mouthClose','tongueOut','tongueTipUp','lipBite']):
    add_handle('Mouth.'+pose,['Pucker','Funnel','Seal','Tongue','Tip up','Bite'][i],(i-2.5)*18.5,-59.,{pose:1.},'mouth')
bpy.ops.object.mode_set(mode='OBJECT')
tints={'speech':(.18,.88,.69),'eyes':(.34,.72,1.),'face':(1.,.601,.243),'mouth':(.93,.5,.67)}
def line(name,lines,col,width=.077):
    curve=bpy.data.curves.new(name,'CURVE')
    curve.dimensions='3D'
    curve.bevel_depth=width
    curve.bevel_resolution=0
    for points in lines:
        poly=curve.splines.new('POLY')
        poly.points.add(len(points)-1)
        poly.points.foreach_set('co',np.array([(x,y,-.11,1) for x,y in points],'f4').ravel())
    obj=bpy.data.objects.new(name,curve)
    board.objects.link(obj)
    obj.parent=rig
    obj.hide_render=True
    obj.hide_select=True
    obj.show_in_front=True
    obj.color=(*col,1.)
    return obj

materials={}
def color(obj,key):
    tint=tints.get(key,(.73,.81,.88))
    if key not in materials:
        mat=bpy.data.materials.new('MW board '+key)
        mat.diffuse_color=(*tint,1.)
        materials[key]=mat
    obj.data.materials.append(materials[key])
    obj.color=(*tint,1.)

def text(label,x,y,size=4.25,kind='note'):
    font=bpy.data.curves.new(label,'FONT')
    font.body=label
    font.size=size
    font.offset=.035
    font.align_x='CENTER'
    font.align_y='CENTER'
    obj=bpy.data.objects.new('Label   '+label,font)
    board.objects.link(obj)
    obj.parent=rig
    obj.location=(x,y,-.22)
    obj.hide_render=True
    obj.hide_select=True
    obj.show_in_front=True
    color(obj,kind)

def widget(name,radius):
    mesh=bpy.data.meshes.new(name)
    n=20
    p=[(math.cos(i*math.tau/n)*radius,math.sin(i*math.tau/n)*radius,0) for i in range(n)]
    p+=[(-1.93,0.,0.),(1.93,0.,0.),(0.,-.41,0.),(0.,.41,0.)]
    mesh.from_pydata(p,[(i,(i+1)%n) for i in range(n)]+[(n,n+1),(n+2,n+3)],[])
    obj=bpy.data.objects.new(name,mesh)
    widgets.objects.link(obj);obj.hide_set(True)
    return obj
knob=widget('MW Handle',1.45)
text('MORTAL WORKS    /    FACE',0,66,5.05)
for title,y,key in [('E Y E S',58.,'eyes'),('E X P R E S S I O N',36.,'face'),('S P E E C H',11.,'speech'),('A R T I C U L A T I O N',-47.,'mouth')]:
    if not any(c['kind']==key for c in control_data):continue
    text(title.replace(' ',''),0,y,3.95,key)
    stroke=line('Division   '+title,[[(-54,y),(-22,y)],[(22,y),(54,y)]],tints[key],.067)
    color(stroke,key)
text('G Y    Move       /       Alt G    Reset       /       I    Key',0,-69.,3.69)
collections={name:arm.collections.new(name.title()) for name in tints}
for row in control_data:
    name,label,x,y,kind=(row[k] for k in ['name','label','x','y','kind'])
    pb=rig.pose.bones[name]
    pb.custom_shape=knob
    if hasattr(pb,'custom_shape_wire_width'):pb.custom_shape_wire_width=2.1
    pb.use_custom_shape_bone_size=False
    pb.lock_rotation=(True,True,True)
    pb.lock_rotation_w=True
    pb.lock_scale=(True,True,True)
    pb.lock_location=(True,False,True)
    pb.color.palette='CUSTOM'
    pb.color.custom.normal=tints[kind]
    pb.color.custom.select=(1.,.93,.57)
    pb.color.custom.active=(1.,1.,1.)
    collections[kind].assign(pb.bone)
    stop=pb.constraints.new('LIMIT_LOCATION')
    stop.owner_space='LOCAL'
    stop.use_transform_limit=True
    for axis in 'xyz':
        setattr(stop,'use_min_'+axis,True);setattr(stop,'use_max_'+axis,True)
    stop.max_y=row['travel']
    text(label,x,y-4.36,4.16)
    rail=line('Range   '+name,[[(x,y),(x,y+row['travel'])],[(x-1.2,y+row['travel']),(x+1.2,y+row['travel'])]],(.6,.73,.75))
    color(rail,'range')
    stats['controls'][name]=dict(range=row['travel'],pose=row['pose'],driven=[])


def positions(block):
    xyz=np.empty(3*len(block.data),'f4')
    block.data.foreach_get('co',xyz)
    return xyz
# Shape offsets are computed once per surface and stay additive to the original
# clips. Drivers are elementary numeric expressions accepted without autoexec.
for obj,keys,present in shapes.values():
    basis=positions(keys.reference_key)
    sources={}
    for row in control_data:
        name=row['name']
        affected=present & set(row['pose'])
        if not affected:continue
        offset=np.zeros_like(basis)
        for key in sorted(affected):
            w=row['pose'][key]
            if not w:continue
            if key not in sources:sources[key]=positions(keys.key_blocks[binding.get(key,key)])-basis
            offset+=sources[key]*np.float32(w)
        if not np.any(offset):continue
        label=('viseme.'+name[4:]) if name.startswith('Say.') else 'MW.'+name
        extra=obj.shape_key_add(name=label,from_mix=False)
        extra.data.foreach_set('co',basis+offset)
        extra.relative_key=keys.reference_key
        extra.slider_min=0.
        extra.slider_max=1.
        fc=extra.driver_add('value')
        d=fc.driver
        d.type='SCRIPTED'
        var=d.variables.new()
        var.name='v'
        var.type='SINGLE_PROP'
        source=var.targets[0]
        source.id=rig
        source.data_path=rig.pose.bones[name].path_from_id('location')+'[1]'
        d.expression='min(1.0,max(0.0,v/%.6f))'%row['travel']
        stats['controls'][name]['driven'].append([obj.name,extra.name])
    obj.data.update()
    del sources
# Unavailable channels are not silently counted as usable handles.
missing=[name for name,record in stats['controls'].items() if not record['driven']]
if missing:
    bpy.context.view_layer.objects.active=rig
    bpy.ops.object.mode_set(mode='EDIT')
    for name in missing:arm.edit_bones.remove(arm.edit_bones[name])
    bpy.ops.object.mode_set(mode='OBJECT')
    for name in missing:del stats['controls'][name]
    stats['omissions']=missing
# Camera and lights are hidden in the viewport and excluded from the board.
def place(obj,center):
    obj.location=local(center)
    studio.objects.link(obj)
    obj.hide_set(True)
cam=bpy.data.cameras.new('MW Portrait')
camera=bpy.data.objects.new('MW Portrait',cam)
place(camera,(0.,-9.,420.))
camera.rotation_mode='QUATERNION'
camera.rotation_quaternion=rotation.to_quaternion()
cam.type='ORTHO'
cam.ortho_scale=unit*158.
cam.clip_start=unit*.25
cam.clip_end=unit*1490.
scene.camera=camera
scene.render.resolution_x=1080
scene.render.resolution_y=1080
scene.render.resolution_percentage=100
for name,center,power,kelvin in [
    ('Key',(-103.,142.,180.),54000.,(1.,.84,.71)),('Fill',(158.,9.,166.),31000.,(.74,.86,1.)),
    ('Edge',(113.,135.,-144.),76000.,(.7,.94,1.))]:
    data=bpy.data.lights.new('MW '+name,'AREA')
    data.energy=power*unit*unit
    data.color=kelvin
    data.shape='DISK'
    data.size=148.*unit
    obj=bpy.data.objects.new(data.name,data)
    place(obj,center)
    obj.rotation_euler=(local((0.,-11.,0.))-obj.location).to_track_quat('-Z','Y').to_euler()
if scene.world is None:scene.world=bpy.data.worlds.new('MW Studio')
scene.world.color=(.054,.064,.079)
# Dialogue metadata is local. WAV stays separate from the GLB file.
for record in job.get('cues',[]):
    if record['viseme']=='Neutral':continue
    frame_no=round(30.*record['contact'])
    scene.timeline_markers.new(record['viseme'],frame=frame_no)
if job.get('voice'):
    editor=scene.sequence_editor_create()
    strip=editor.strips.new_sound('MW Dialogue',job['voice'],channel=1,frame_start=0)
    if strip.sound and strip.sound.packed_file is None:
        try:strip.sound.pack()
        except Exception:pass
    scene.sync_mode='AUDIO_SYNC'
    scene.use_audio_scrub=True
    stats['audio']=strip.sound.name
scene.frame_set(0)
bpy.context.view_layer.update()
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type!='VIEW_3D':continue
        space=area.spaces.active
        space.shading.type='SOLID'
        space.shading.light='STUDIO'
        if any(l.name=='paint.sl' for l in bpy.context.preferences.studio_lights):
            space.shading.studio_light='paint.sl'
        space.shading.color_type='TEXTURE'
        space.shading.show_specular_highlight=False
        space.show_gizmo_navigate=False
        space.show_region_toolbar=False
        space.overlay.show_text=False
        space.overlay.show_object_origins=False
        space.shading.background_type='VIEWPORT'
        space.shading.background_color=(.009,.015,.021)
        space.overlay.show_floor=False
        space.overlay.show_axis_x=False
        space.overlay.show_axis_y=False
        space.overlay.show_cursor=False
        space.overlay.show_relationship_lines=False
        if hasattr(space.overlay,'show_extras'):space.overlay.show_extras=False
        space.clip_start=unit*.1
        space.clip_end=unit*5000.
        region=space.region_3d
        region.view_rotation=rotation.to_quaternion()
        region.view_location=local((60.,-2.,0.))
        region.view_distance=unit*207.
        region.view_perspective='ORTHO'
        space.show_region_ui=False
notes=bpy.data.texts.new('Start here')
notes.write("Mortal Works Face\n\nThe selected armature controls the face. In Pose Mode, drag a circle with G then Y. Use I to key Location and Alt+G to return selected sliders to zero. Each row spans six local units. Curves, lettering and custom shapes are hidden from renders.\n\nSpeech controls drive additional viseme shape keys across all relevant meshes. Each is a complete mouth pose. Blend through adjacent sounds at a combined weight of one or less. Use small expressive offsets on top of dialogue. Avoid adding a second full jaw opening to a vowel.\n\nThe source shape keys and action slots remain on the character. Trials are retained on muted NLA tracks. The active dialogue take, when present, plays on the original shape keys. Other board controls are additive. Hide the board collection to see the model alone.\n")
bpy.ops.object.select_all(action='DESELECT')
bpy.context.view_layer.objects.active=rig
rig.select_set(True)
bpy.ops.object.mode_set(mode='POSE')
bpy.ops.pose.select_all(action='DESELECT')
if arm.bones.get('Act.Open'):arm.bones.active=arm.bones['Act.Open']
scene['Mortal Works Face']=str(len(stats['controls']))+' editable handles. See the Start here text block.'
stats['frame_end']=int(scene.frame_end)
stats['handles']=len(arm.bones)
stats['aliases']=sum(len(info['driven']) for info in stats['controls'].values())
stats['speech']=sum(k.startswith('Say.') for k in stats['controls'])
if stats['speech']<1:raise ValueError('No usable speech controls were found.')
bpy.context.preferences.filepaths.save_version=0
result=bpy.ops.wm.save_as_mainfile(filepath=str(out),compress=True,relative_remap=True)
if 'FINISHED' not in result:raise RuntimeError('Failed to save the character scene.')
job_path.with_name('Board.json').write_text(json.dumps(stats,indent=2),encoding='utf-8')
print('MW_BOARD',stats['handles'],stats['aliases'],stats['speech'],flush=True)
