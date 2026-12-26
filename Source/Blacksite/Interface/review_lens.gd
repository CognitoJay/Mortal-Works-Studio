extends RefCounted
## Measure imported rigs in world units. Do this once per in-memory model.
## Keep original GLB materials on disk. A neutral surface override only on
## untextured white meshes preserves detail under the studio's strong lamps.
var present=0
var bounds=AABB()
var face_span=.17
var oblong=false
var adjusted=false
var base_point=Vector3.ZERO
var drawn_point=Vector3.INF

var fitted=false
var pivot=Vector3.ZERO
var axis=Basis.IDENTITY
var span=1.
var unit=.001
var input_pose=Transform3D.IDENTITY
var output_pose=Transform3D.IDENTITY
var shifted=false
var near0=.01
var far0=100.
var near1=.01
var far1=100.
func vec(r):
    return Vector3(float(r[0]),float(r[1]),float(r[2]))
func reset(cam):
    if not shifted:return
    shifted=false
    if cam.global_transform.is_equal_approx(output_pose):cam.global_transform=input_pose
    if is_equal_approx(cam.near,near1):cam.near=near0
    if is_equal_approx(cam.far,far1):cam.far=far0
func portrait(live,cam):
    # Apply the original user's orbit and zoom in fitted face coordinates.
    # Even a rotated bust, a small mask or a long snout has a known eye line.
    # Never rotate, rescale or translate the original character or its bones.
    var height=maxf(.000000001,live.height)
    input_pose=cam.global_transform
    near0=cam.near
    far0=cam.far
    var zoom=clampf((input_pose.origin-live.face).length()/(height*.65),.2,6.)
    var camera_axis=axis*input_pose.basis
    var travel=zoom*span*unit/.184
    output_pose=Transform3D(camera_axis,pivot+camera_axis.z*travel)
    near1=maxf(1.e-8,minf(near0,travel*.02))
    far1=maxf(far0,travel+height*3.)
    cam.global_transform=output_pose
    cam.near=near1
    cam.far=far1
    shifted=true

func prepare(live):
    if not live.has_data or not is_instance_valid(live.model):return
    var code=live.model.get_instance_id()
    if present==code:return
    present=code
    adjusted=false
    fitted=false
    var view=live.report.get("portrait",{})
    if view:
        pivot=vec(view.pivot)
        unit=float(view.unit)
        span=float(view.span)
        axis=Basis(vec(view.axes[0]),vec(view.axes[1]),vec(view.axes[2])).transposed().orthonormalized()
        fitted=true
    drawn_point=Vector3.INF
    bounds=AABB()
    for node in live.meshes:
        if not node is MeshInstance3D or not node.mesh:continue
        var box=node.global_transform*node.mesh.get_aabb()
        if not box.has_volume():continue
        bounds=box if not bounds.has_volume() else bounds.merge(box)
        for index in node.mesh.get_surface_count():
            var mat=node.get_active_material(index)
            if not mat is BaseMaterial3D or mat.albedo_texture or mat.vertex_color_use_as_albedo:continue
            if mat.albedo_color.r<.895 or mat.albedo_color.g<.895 or mat.albedo_color.b<.895 or mat.albedo_color.a<.99:continue
            var preview=mat.duplicate()
            preview.albedo_color=Color("b2aaa5")
            preview.roughness=.71
            node.set_surface_override_material(index,preview)
    for pass_mat in live.guide_passes:
        if not pass_mat is ShaderMaterial or not pass_mat.shader:continue
        var source=pass_mat.shader.code
        if not "ALBEDO=cage.rgb;" in source:continue
        var metal=Shader.new()
        metal.code=source.replace("ALBEDO=cage.rgb;","ALBEDO=mw_press ? vec3(1.,.20,.14) : vec3(.92,.95,1.);")
        pass_mat.shader=metal
    var height=maxf(.01,live.height)
    if not bounds.has_volume():bounds=AABB(live.center-Vector3(.26,.5,.16)*height,Vector3(.52,1.,.32)*height)
    oblong=bounds.size.z>height*.72
    face_span=.177
    if not live.controls.is_empty():return
    var bones=live.bones
    var index=live.find_bone("Head")
    if index==null or index<0 or index>=bones.get_bone_count():return
    var skull=bones.global_transform*bones.get_bone_global_rest(index).origin
    var delta=clampf((bounds.end.y-skull.y)/height,.10,.28)
    var travel=clampf((bounds.end.z-skull.z)/height,.03,.48)
    oblong=oblong or travel>.29
    face_span=clampf(delta*1.35,.175,.37)
    if oblong:face_span=maxf(face_span,travel*1.28)
    # On rigs without facial markers this point is strictly a camera target.
    # A dog's head is forward of its shoulders. A biped's is usually above.
    live.face=skull+Vector3(0.,delta*(.20 if oblong else .38),travel*.41)*height
    adjusted=true

func projection(live,cam,focus,base):
    reset(cam)
    prepare(live)
    if fitted and focus==0:
        portrait(live,cam)
        return base
    var height=maxf(.01,live.height)
    var w=bounds.size/height
    if focus==2:
        var depth=absf(cam.global_basis.z.x)*w.x+absf(cam.global_basis.z.z)*w.z
        var width=absf(cam.global_basis.x.x)*w.x+absf(cam.global_basis.x.z)*w.z
        var perspective=1./maxf(.6,1.-maxf(0.,depth-.19)*.177)
        return base*maxf(1.,width*.66)*perspective*(1.06 if oblong else 1.)
    if adjusted and focus==0:
        # Account for perspective on long snouts. Keep orbit, zoom and pan.
        if oblong:
            if not cam.global_position.is_equal_approx(drawn_point):base_point=cam.global_position
            cam.global_position=base_point+cam.global_basis.z*.44*height
            drawn_point=cam.global_position
        return base*clampf(face_span/(.197 if oblong else .123),1.,3.8)
    return base
func focal_point(live,focus):
    if focus==0:return pivot if fitted else live.face
    if focus in [4,5]:
        var id=live.find_bone("Hand.L" if focus==4 else "Hand.R")
        if id!=null and id>=0 and id<live.bones.get_bone_count():
            return live.bones.global_transform*live.bones.get_bone_global_pose(id).origin
    return live.center
