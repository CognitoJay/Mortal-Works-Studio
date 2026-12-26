"""Optional Blender authoring copy. No source files, preferences or startup scenes are saved."""
import bpy,sys,json,math,time,os
from pathlib import Path
import numpy as np
from mathutils import Vector,Matrix,Quaternion,Euler
args=sys.argv[sys.argv.index('--')+1:]
src,dest=map(lambda p:Path(p).resolve(),args[:2])
if src==dest or dest.exists() or dest.suffix.lower()!='.blend':raise RuntimeError('A new Blender destination is required')
if bpy.context.preferences.filepaths.use_scripts_auto_execute:raise RuntimeError('Launch with --disable-autoexec')
start=time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
res=bpy.ops.import_scene.gltf(filepath=str(src),bone_heuristic='TEMPERANCE',disable_bone_shape=True,
                              import_pack_images=True,merge_vertices=False,import_shading='NORMALS')
if 'FINISHED' not in res:raise RuntimeError('Blender import failed')
scene=bpy.context.scene
def update():
    bpy.context.view_layer.update()
meshes=[o for o in scene.objects if o.type=='MESH']
rigs=[o for o in scene.objects if o.type=='ARMATURE']
rig=rigs[0] if rigs else None
face_objects=[o for o in meshes if o.data.shape_keys]
primary=max(face_objects,key=lambda o:len(o.data.shape_keys.key_blocks)*len(o.data.vertices)) if face_objects else None
notes=json.loads(src.with_name('fit.json').read_text(encoding='utf-8')) if src.with_name('fit.json').is_file() else {}
guides=json.loads(src.with_name('landmarks.json').read_text(encoding='utf-8')) if src.with_name('landmarks.json').is_file() else {}
bodyrig=rig and 'upperarm.L' in rig.data.bones and 'thigh.R' in rig.data.bones and 'pelvis' in rig.data.bones
controls=notes.get('controls',[]) if src.name!='Body.glb' else []
creature=notes.get('profile') in ('animal','monster','robot')
result=dict(file=str(src),meshes=len(meshes),vertices=sum(len(o.data.vertices) for o in meshes),
            actions_imported=len(bpy.data.actions),input_bones=len(rig.data.bones) if rig else 0,
            faces=[o.name for o in face_objects],controls=controls)
if primary:
    result['primary']=primary.name
    result['original_keys']=[k.name for k in primary.data.shape_keys.key_blocks]
    if not all(any(name in o.data.shape_keys.key_blocks for o in face_objects) for name in controls):
        raise RuntimeError('Missing an exported face key')
def geom(o):
    ev=o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    pts=np.empty(len(ev.data.vertices)*3,dtype='f4')
    ev.data.vertices.foreach_get('co',pts)
    return pts.reshape(-1,3)
def diff(a,b):
    d=np.linalg.norm(a-b,axis=1)
    if not np.isfinite(d).all():raise RuntimeError('Nonfinite deformed geometry')
    return dict(moved=int(np.sum(d>1e-5)),peak_mm=round(float(1000*d.max()),5))
def assign_clip(id,name):
    ad=id.animation_data
    if not ad:return False
    track=next((t for t in ad.nla_tracks if t.name==name),None)
    if not track or not track.strips:return False
    strip=track.strips[0]
    ad.action=strip.action
    if getattr(strip,'action_slot',None):ad.action_slot=strip.action_slot
    return True
def elbow_mesh():
    # Blender gives every skinned surface the full joint list. Use actual weights.
    def influence(o):
        g=o.vertex_groups.get('forearm.L')
        if not g:return 0.
        index=g.index
        return sum(group.weight for v in o.data.vertices for group in v.groups if group.group==index)
    return max(meshes,key=influence)
def sample_frame(f):
    scene.frame_set(math.floor(f),subframe=f-math.floor(f));update()
def test_import():
    if not bodyrig:return
    obj=elbow_mesh()
    if not assign_clip(rig,'Elbows'):return
    clip=rig.animation_data.action
    # Imported rigs can open on a different action. Compare both ends of this clip.
    sample_frame(clip.frame_range[0])
    rest=geom(obj)
    sample_frame(sum(clip.frame_range)*.5)
    result['glb_elbows']=diff(rest,geom(obj))
    sample_frame(clip.frame_range[1])
    result['glb_reset']=diff(rest,geom(obj))
    if not result['glb_elbows']['moved'] or result['glb_reset']['peak_mm']>.10:raise RuntimeError('Elbow playback or reset failure '+obj.name+' '+str(result['glb_elbows'])+' / '+str(result['glb_reset']))
    rig.animation_data_clear()
    for b in rig.pose.bones:b.matrix_basis=Matrix.Identity(4)
    update()
    if primary and 'Smile' in controls:
        ids=primary.data.shape_keys
        if assign_clip(ids,'MW Smile'):
            a=ids.animation_data.action
            scene.frame_set(round(a.frame_range[0]));update()
            before=geom(primary)
            scene.frame_set(round(sum(a.frame_range)*.5));update()
            result['glb_smile']=diff(before,geom(primary))
            if not 0.<result['glb_smile']['peak_mm']<27.:raise RuntimeError('Unexpected smile displacement')
    scene.frame_set(0);update()
test_import()
print('Imported model',result,flush=True)
for o in face_objects:
    o.data.shape_keys.animation_data_clear()
    for k in o.data.shape_keys.key_blocks:
        if k.name in controls:k.value=0.
if bodyrig or creature and rig:
    rig.animation_data_clear()
    for b in rig.pose.bones:b.matrix_basis=Matrix.Identity(4)
update()

def icon(name,radius):
    mesh=bpy.data.meshes.new(name)
    pts=[];edges=[]
    for i in range(3):
        for k in range(32):
            a=2.*math.pi*k/32
            v=[radius*math.cos(a),radius*math.sin(a),0.]
            pts.append(v[i:]+v[:i]);edges.append((32*i+k,32*i+(k+1)%32))
    mesh.from_pydata(pts,edges,[])
    return bpy.data.objects.new(name,mesh)

def scalar_driver(owner,prop,target,path):
    fcurve=owner.driver_add(prop)
    dr=fcurve.driver
    dr.type='AVERAGE'
    var=dr.variables.new()
    var.type='SINGLE_PROP'
    slot=var.targets[0]
    if isinstance(target,bpy.types.Key):slot.id_type='KEY'
    slot.id=target;slot.data_path=path
    return fcurve

def make_edit_skeleton():
    bpy.ops.object.select_all(action='DESELECT')
    rig.select_set(True);bpy.context.view_layer.objects.active=rig
    rig.name='MW • Pose controls'
    rig.show_in_front=True
    rig.data.display_type='STICK'
    rig.data.show_names=False
    height=guides.get('height',float(rig.data.bones['head'].head_local.z)*100/.876)*.01
    root=rig.data
    bpy.ops.object.mode_set(mode='EDIT')
    eb=root.edit_bones
    original={b.name:b.head.copy() for b in eb}
    helpers={'shoulderSupport':('upperarm',.5),'elbowSupport':('forearm',.5),'kneeSupport':('shin',.5),
              'kneeQuarterSupport':('shin',.25),'kneeThreeQuarterSupport':('shin',.75)}
    next_bone={'pelvis':'spine','spine':'chest','chest':'neck','neck':'head','clavicle':'upperarm',
               'upperarm':'forearm','forearm':'hand','hand':'middle1','thigh':'shin','shin':'foot','foot':'toe'}
    digits=['thumb','index','middle','ring','pinky','extra','grasp']
    for name in digits:
        for j in [1,2]:next_bone[name+str(j)]=name+str(j+1)
    for b in eb:b.use_connect=False
    for name,head in original.items():
        b=eb[name];b.head=head
        base,dot,side=name.partition('.')
        suffix=dot+side
        if base in helpers:continue
        after=next_bone.get(base,'')+suffix
        if after in original:tail=original[after]
        elif base=='head':tail=head+Vector((0,0,.100*height))
        elif base=='toe':tail=head+Vector((0,-.036*height,0))
        elif base=='hand' and 'grasp1'+suffix in original:tail=original['grasp1'+suffix]
        elif base=='hand':tail=head+(head-original['forearm'+suffix]).normalized()*(height*.054)
        elif base.endswith('3') and base[:-1] in digits:
            branch=guides.get('hands',{}).get(side,{}).get('digit_paths',{}).get(base[:-1])
            if branch:tail=Vector(guides['origin'])*.01+Vector(branch[-1])*height
            else:tail=head+(head-original[base[:-1]+'2'+suffix])*.76
        else:tail=head+Vector((0.,0.,.02*height))
        b.tail=tail
        roll_axis=Vector((0.,-1.,0.)) if abs((tail-head).normalized().y)<.92 else Vector((0.,0.,1.))
        b.align_roll(roll_axis)
    handle={}
    global_bone=eb.get('Root') or eb.new('Root')
    global_bone.head=Vector((original['pelvis'].x,original['pelvis'].y,guides.get('origin',[0.,0.,0.])[2]*.01))
    global_bone.tail=global_bone.head+Vector((0.,0.,height*.063))
    global_bone.use_deform=False
    eb['pelvis'].parent=global_bone
    for sign,side in [(1,'L'),(-1,'R')]:
        suffix='.'+side
        for key,(dst,frac) in helpers.items():
            if key+suffix not in eb:continue
            b=eb[key+suffix];t=eb[dst+suffix]
            # The clavicle carries the fitted shoulder pivot. Copy the arm
            # basis for the half-turn constraint, retaining its rest offset.
            if key=='shoulderSupport':
                b.head=original[b.name];b.tail=b.head+(t.tail-t.head)
            else:
                b.head=t.head;b.tail=t.tail
            b.roll=t.roll
        for name,child,end in [('Hand IK','forearm','hand'),('Foot IK','shin','foot')]:
            target=eb.new(name+suffix)
            target.parent=global_bone;target.use_deform=False
            link=eb[end+suffix]
            target.head=link.head;target.tail=link.tail
            target.roll=link.roll
            handle[target.name]=(child+suffix,end+suffix)
    bpy.ops.object.mode_set(mode='OBJECT')
    groups={label:root.collections.new(label) for label in ['01 • Body','02 • Fingers','03 • IK targets','04 • Driven supports']}
    shape=icon('MW target sphere',.025*height)
    for b in root.bones:
        base,_,side=b.name.partition('.')
        pb=rig.pose.bones[b.name];pb.rotation_mode='XYZ'
        pb.lock_scale=(True,)*3
        if b.name not in handle and b.name not in ['Root','pelvis']:pb.lock_location=(True,)*3
        for col in list(b.collections):col.unassign(b)
        if b.name in handle or b.name=='Root':
            group='03 • IK targets';b.color.palette='THEME04'
            pb.custom_shape=shape;pb.use_custom_shape_bone_size=False
            if b.name=='Root':pb.custom_shape_scale_xyz=(3.4,3.4,.36)
        elif base in helpers:
            group='04 • Driven supports';b.color.palette='THEME13'
            child,frac=helpers[base]
            c=pb.constraints.new('COPY_ROTATION');c.name='Bend follow'
            c.target=rig;c.subtarget=child+'.'+side
            c.owner_space='POSE';c.target_space='POSE';c.influence=frac
            b.hide_select=True
        elif base[:-1] in digits:
            group='02 • Fingers';b.color.palette='THEME03'
        else:
            group='01 • Body';b.color.palette='THEME09' if side=='L' else 'THEME02' if side=='R' else 'THEME10'
        groups[group].assign(b)
    groups['04 • Driven supports'].is_visible=False
    for target,(joint,end) in handle.items():
        prop=target+' strength'
        rig[prop]=0.
        rig.id_properties_ui(prop).update(min=0.,max=1.,soft_min=0.,soft_max=1.,description='0 uses joint rotation. 1 follows the matching sphere.')
        ik=rig.pose.bones[joint].constraints.new('IK')
        ik.name='Two joint IK';ik.target=rig;ik.subtarget=target;ik.chain_count=2
        ik.use_stretch=False;ik.use_rotation=False;ik.iterations=160;ik.use_tail=True
        scalar_driver(ik,'influence',rig,'["'+prop+'"]')
        rot=rig.pose.bones[end].constraints.new('COPY_ROTATION');rot.name='Target rotation'
        rot.target=rig;rot.subtarget=target;rot.owner_space='POSE';rot.target_space='POSE'
        scalar_driver(rot,'influence',rig,'["'+prop+'"]')
    result['targets']=list(handle)
    result['deform_bones']=sum(b.use_deform for b in root.bones)
    result['height_m']=height
    result['helpers']=sum(len(p.constraints)>0 and 'Support' in p.name for p in rig.pose.bones)
    return handle


def link_face():
    count=0
    if not primary:return
    master=primary.data.shape_keys
    # Distributed control surfaces need a common slider even when a plate
    # or an eye exists on a different object. The host key is neutral there.
    if creature:
        for name in controls:
            if name not in master.key_blocks:primary.shape_key_add(name=name,from_mix=False)
    primary.name='MW • Face shapes'
    for o in face_objects:
        if o==primary:continue
        for k in o.data.shape_keys.key_blocks:
            if k.name not in controls or k.name not in master.key_blocks:continue
            scalar_driver(k,'value',master,master.key_blocks[k.name].path_from_id('value'))
            count+=1
    result['linked_shape_keys']=count
    if 'Smile' in master.key_blocks:primary.active_shape_key_index=master.key_blocks.find('Smile')
    update()
def test_authoring(handle):
    checks={}
    if not bodyrig:return
    def drive(key,value):
        rig[key+' strength']=float(value);rig.update_tag();update()
    obj=elbow_mesh()
    before=geom(obj)
    pose=rig.pose.bones
    for name,(joint,end) in handle.items():
        pos=pose[end].head.copy();target=pose[name]
        drive(name,1.)
        error=(pos-pose[end].head).length
        delta=(pose[joint].parent.head-pos)*.15
        delta+=Vector((0.,-.019,.009))
        mat=target.matrix.copy();mat.translation+=delta;target.matrix=mat
        update()
        residual=(pose[end].head-target.head).length
        span=(pose[end].head-pos).length
        checks[name]=dict(neutral_offset_mm=error*1000.,target_error_mm=residual*1000.,travel_mm=span*1000.)
        if name=='Hand IK.L':checks[name]['deformation']=diff(before,geom(obj))
        target.matrix_basis=Matrix.Identity(4)
        drive(name,0.)
    result['ik_checks']=checks
    update()
    pose['forearm.L'].rotation_euler.x=.75;update()
    result['manual_fk']=diff(before,geom(obj))
    if 'elbowSupport.L' in pose:
        m=pose['elbowSupport.L'].matrix.to_quaternion()
        orig=rig.data.bones['elbowSupport.L'].matrix_local.to_quaternion()
        angle=orig.rotation_difference(m).angle
        result['support_radians']=min(angle,2*math.pi-angle)
    pose['forearm.L'].matrix_basis=Matrix.Identity(4);update()
    result['reset']=diff(before,geom(obj))
    if primary and 'Smile' in controls:
        before=geom(primary)
        k=primary.data.shape_keys.key_blocks['Smile']
        k.value=.9;update()
        result['manual_smile']=diff(before,geom(primary))
        k.value=0.;update()
    if primary and 'BlinkL' in controls:
        key=primary.data.shape_keys.key_blocks['BlinkL']
        key.value=.76;update()
        result['linked_blinks']={o.name:float(o.data.shape_keys.key_blocks['BlinkL'].value) for o in face_objects if o!=primary and 'BlinkL' in o.data.shape_keys.key_blocks}
        key.value=0.;update()
    if not result['manual_fk']['moved'] or result['reset']['peak_mm']>.02:raise RuntimeError('FK or reset test failed on '+obj.name+' '+str(result['manual_fk'])+' / '+str(result['reset']))
    if any(r['travel_mm']<3. or r['target_error_mm']>2.5 for r in checks.values()):raise RuntimeError('IK did not reach a test target. '+str(checks))

if bodyrig:handle=make_edit_skeleton()
link_face()
if bodyrig:test_authoring(handle)
text=bpy.data.texts.new('START HERE')
if creature and rig:
    rig.name='MW • '+notes['profile'].title()+' controls'
    rig.data.display_type='STICK'
    rig.show_in_front=True
    low,high=np.array([o.matrix_world@Vector(corner) for o in meshes for corner in o.bound_box]).min(0),np.array([o.matrix_world@Vector(corner) for o in meshes for corner in o.bound_box]).max(0)
    result['height_m']=float(max(high-low))
    rig.select_set(True)
    bpy.context.view_layer.objects.active=rig
text.write('MORTAL WORKS    /    Studio    •    EDITABLE COPY\n\n'
'This scene starts in its rest pose. The sibling GLB contains the original motion tests.\n'
'Select MW • Pose controls and press Ctrl+Tab for Pose Mode. Rotate the body and finger sticks with R.\n'
'For IK, set the relevant strength to 1 on the armature Object Properties > Custom Properties panel.\n'
'Then move and rotate the matching wire sphere in Pose Mode. Alt+G and Alt+R reset the selected controls.\n'
'The hidden fourth bone collection follows the working joints. Leave these supports constrained.\n')
if controls:
    text.write('Select MW • Face shapes in the Outliner. Open Object Data Properties > Shape Keys to edit expressions.\n'
               'Use one mouth vowel at a time. Return all test sliders to zero, preserving any original non-zero neutral values.\n')
if creature and rig:
    text.clear()
    text.write('MORTAL WORKS    /    '+notes['profile'].upper()+'\n\n'
               'Select the armature and press Ctrl+Tab for Pose Mode. Rotate its sticks with R.\n'
               'Use Alt+R on selected bones to reset rotation.\n')
    if controls:text.write('Select MW • Face shapes and use Object Data Properties > Shape Keys.\n')
    text.write('The adjacent GLB carries the motion tests. This scene starts at rest.\n')
if bodyrig and not controls and not creature and not primary:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import raised_skin
    relief=raised_skin.attach(rig,meshes)
    if relief:
        result['arm_lift']=relief
        text.write('High reaches soften small folds at the front of each shoulder. On the armature, set Shoulder crease relief to 0 to compare the original skin.\n')
scene.name='Mortal Works • Rig'
scene.unit_settings.system='METRIC'
scene.render.fps=24
scene.frame_start=1;scene.frame_end=120
scene.frame_set(1)
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            view=area.spaces.active
            view.clip_start=.001;view.clip_end=100.
            view.shading.type='SOLID';view.shading.color_type='TEXTURE'
            view.shading.light='STUDIO'
            view.overlay.show_floor=False;view.overlay.show_axis_x=False;view.overlay.show_axis_y=False
            region=view.region_3d
            region.view_distance=result.get('height_m',1.6)*1.58
            region.view_location=Vector((0.,0.,.51*result.get('height_m',1.6)))
            if creature and rig:region.view_location=Vector((high+low)*.5)
            region.view_rotation=Quaternion((1.,0.,0.),math.pi/2)
            region.view_perspective='ORTHO'
if bodyrig:
    bpy.context.view_layer.objects.active=rig;rig.select_set(True)
    bpy.ops.object.mode_set(mode='POSE')
    bpy.ops.pose.select_all(action='DESELECT')
    rig.data.bones.active=rig.data.bones['pelvis']
bpy.context.preferences.filepaths.save_version=0
if hasattr(bpy.context.preferences.filepaths,'file_preview_type'):bpy.context.preferences.filepaths.file_preview_type='NONE'
bpy.ops.wm.save_as_mainfile(filepath=str(dest),compress=True,check_existing=True)
result['elapsed_seconds']=round(time.time()-start,2)
dest.with_suffix('.checks.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
print('PASS editable scene',dest.name,result['elapsed_seconds'],flush=True)
