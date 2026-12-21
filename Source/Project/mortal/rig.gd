extends Skeleton3D
# Rest data in metres, +Z forward. Adjacent parts share an identical weight field.
var female=true
var skin_resource:Skin
var pivot:Array=[]
var last:Array=[]
var active=false
var cached={}
func joint(label:String,parent:int,p:Vector3):
 var i=add_bone(label)
 pivot.append(p)
 if parent>=0:set_bone_parent(i,parent)
 set_bone_rest(i,Transform3D(Basis.IDENTITY,p if parent<0 else p-pivot[parent]))
 reset_bone_pose(i)

func configure(f:bool):
 if skin_resource!=null and f==female:return
 female=f
 clear_bones()
 pivot.clear()
 cached.clear()
 last=[]
 joint("Root",-1,Vector3.ZERO)
 joint("Pelvis",0,Vector3(0,.88,0))
 joint("Spine",1,Vector3(0,1.075,-.006))
 joint("Chest",2,Vector3(0,1.235,-.009))
 joint("Neck",3,Vector3(0,1.412,-.012))
 joint("Head",4,Vector3(0,1.505,.004))
 joint("WaistShape",2,pivot[2])
 joint("HipShape",1,pivot[1])
 for s in [1,-1]:
  var i=get_bone_count()
  var suffix=".L" if s==1 else ".R"
  var pts=([Vector3(75,1357,-7),Vector3(163,1362,-6),Vector3(250,1130,-32),Vector3(356,925,24),Vector3(94,880,14),Vector3(109,498,0),Vector3(131,96,-36),Vector3(155,30,115)] if female else [Vector3(75,1350,-7),Vector3(184,1356,-6),Vector3(292,1140,-5),Vector3(380,923,60),Vector3(96,880,23),Vector3(132,498,-4),Vector3(179,96,-50),Vector3(220,30,118)])
  for j in 8:
   var label=["Clavicle","UpperArm","Forearm","Hand","Thigh","Shin","Foot","Toe"][j]
   joint(label+suffix,[3,i,i+1,i+2,1,i+4,i+5,i+6][j],pts[j]*Vector3(s,1,1)*.001)
 skin_resource=create_skin_from_rest_transforms()
 active=false

func weighted(a:Array,drape:=false,limb:=false,anchors:Dictionary={}):
 var v:PackedVector3Array=a[Mesh.ARRAY_VERTEX]
 var b=PackedInt32Array()
 var w=PackedFloat32Array()
 b.resize(v.size()*4)
 w.resize(v.size()*4)
 for n in v.size():
  var p=anchors.get(n,v[n])
  var x=absf(p.x)
  var y=p.y
  var z=p.z
  var i=n*4
  var off=8 if p.x>=0 else 16
  var j=3
  var k=3
  var h=3
  var l=3
  var t=0.
  var mix=0.
  var q=0.
  if y>1.456:
   j=4;k=5;t=maxf(smoothstep(1.457,1.533,y),smoothstep(.062,.094,z)*smoothstep(1.454,1.477,y))
  elif y>1.16:
   j=3;k=4;t=smoothstep(1.344,1.457,y)
   # Blend across the actual armpit height. A strip on the inner biceps
   # must not follow the ribs when the arm rotates inward from its rest pose.
   var armpit=1.248 if female else 1.205
   var shoulder=smoothstep(armpit-.014,1.377 if female else 1.366,y)
   var inner=lerpf(.134 if female else .168,.069 if female else .087,shoulder)
   var outer=lerpf(.172 if female else .216,.138 if female else .159,shoulder)
   var depth=.026*smoothstep(.047,.116,absf(z+.014))*(1.-shoulder)
   mix=smoothstep(inner,outer,x-depth)*(1.-smoothstep(1.395,1.452,y))
   if not limb:mix*=smoothstep(armpit-.043,armpit-.003,y)
   if y>1.205:
    h=off;l=off+1
    var cap=smoothstep(.122,.208,x+(.0 if female else -.019)+(1.35-y)*.39)
    q=lerpf(1.,cap,smoothstep(1.224,1.312,y))
   else:
    h=off+1;l=off+2;q=1.-smoothstep(1.063,1.192,y)
   if y<1.22:
    k=6;t=1.-smoothstep(1.08,1.22,y)
  elif y>.70 and x> (.182 if female else .195):
   var u=.228+(.0 if female else .026)+(1.17-y)*.394
   mix=smoothstep(u-.077,u-.018,x)
   if y>.997:
    h=off+1;l=off+2;q=1.-smoothstep(1.06,1.209,y)
   else:
    h=off+2;l=off+3;q=1.-smoothstep(.891,.977,y)
  if y<=1.16:
   if y>=1.08:
    j=6;k=3;t=smoothstep(1.08,1.22,y)
   elif y>.913:
    j=7;k=6;t=smoothstep(.913,1.08,y)
   elif y>.615:
    j=7;k=off+4;t=(1.-smoothstep(.733,.929,y))*smoothstep(.0,.047,x)
    if y<.78:t=lerpf(1.,t,smoothstep(.686,.78,y))
   elif y>.274:
    j=off+4;k=off+5;t=1.-smoothstep(.415,.58,y)
   elif y>.09:
    j=off+5;k=off+6;t=1.-smoothstep(.060,.157,y)
   else:
    j=off+5;k=off+6;t=1.-smoothstep(.060,.157,y)
    h=off+7;mix=smoothstep(.08,.145,z)
  # A bent elbow must not draw the inner sleeve toward the spine.
  # The first common shoulder ring stays in the shared torso field.
  var seam_y=1.248 if female else 1.205
  if limb and y<seam_y:
   mix=lerpf(1.,mix,smoothstep(seam_y-.034,seam_y-.002,y))
  if (limb or anchors.has(n)) and y<1.200:
   if not limb:mix=lerpf(1.,mix,smoothstep(1.164,1.200,y))
   var elbow_y=1.130 if female else 1.140
   if y>.997:
    h=off+1;l=off+2;q=1.-smoothstep(elbow_y-.057,elbow_y+.057,y)
   else:
    h=off+2;l=off+3;q=1.-smoothstep(.891,.977,y)
  # The skirt spans two legs. Blend across it rather than splitting the hem at x=0.
  if drape and y<.916:
   var bias=smoothstep(-.18,.18,p.x-.073*smoothstep(.02,.16,z))
   if y>.674:
    j=7;k=12;t=1.-smoothstep(.715,.916,y)
    h=7;l=20;q=t
   else:
    j=12;k=13;t=1.-smoothstep(.403,.59,y)
    h=20;l=21;q=t
   mix=1.-bias
  if drape and y>1.19:
   # The outer yoke follows the collarbones rather than the full upper-arm swing.
   mix=smoothstep(.112,.255,x)*.78*(1.-smoothstep(1.382,1.445,y))
   h=off;l=off+1;q=smoothstep(.16,.29,x)*.54
  b[i]=j;b[i+1]=k;b[i+2]=h;b[i+3]=l
  w[i]=(1.-mix)*(1.-t);w[i+1]=(1.-mix)*t;w[i+2]=mix*(1.-q);w[i+3]=mix*q
 a[Mesh.ARRAY_BONES]=b
 a[Mesh.ARRAY_WEIGHTS]=w
 return a

func bind(item:MeshInstance3D,cache_key:String=""):
 if item.mesh==null:return
 var src=item.mesh
 if not cache_key.is_empty() and cached.has(cache_key):
  var previous=[]
  for j in src.get_blend_shape_count():previous.append(item.get_blend_shape_value(j))
  item.mesh=cached[cache_key]
  for j in previous.size():item.set_blend_shape_value(j,previous[j])
 elif (src.surface_get_format(0)&Mesh.ARRAY_FORMAT_BONES)==0:
  var m=ArrayMesh.new()
  var levels=[]
  for j in src.get_blend_shape_count():
   levels.append(item.get_blend_shape_value(j))
   m.add_blend_shape(src.get_blend_shape_name(j))
  if levels.size():m.blend_shape_mode=src.blend_shape_mode
  for j in src.get_surface_count():
   var ar=weighted(src.surface_get_arrays(j),item.name in [&"Mantle",&"Filigree"],false,item.get_meta("anchors",{}))
   if item.name in [&"Whiskers",&"GoldBands"]:
    var bones:PackedInt32Array=ar[Mesh.ARRAY_BONES]
    var weights:PackedFloat32Array=ar[Mesh.ARRAY_WEIGHTS]
    bones.fill(5)
    weights.fill(0.)
    for k in range(0,bones.size(),4):weights[k]=1.
    ar[Mesh.ARRAY_BONES]=bones
    ar[Mesh.ARRAY_WEIGHTS]=weights
   m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,ar,src.surface_get_blend_shape_arrays(j))
   m.surface_set_material(j,src.surface_get_material(j))
  item.mesh=m
  for j in levels.size():item.set_blend_shape_value(j,levels[j])
  if not cache_key.is_empty():cached[cache_key]=m
 item.skeleton=item.get_path_to(self)
 item.skin=skin_resource
 item.extra_cull_margin=.45

var ancestry=0
# Stature by segment. Translate the joint centres using the same map as the skin.
# Below the shoulders the rib cage and the legs have separate growth rates.
const LEGS=[1.,1.085,.727,1.067]
const RIBS=[1.,1.044,.816,1.123]
const WIDTH=[1.,.92,1.104,1.219]
const DEPTH=[1.,.944,1.086,1.18]
const CRANIUM=[1.,.99,1.023,1.064]
func profile_y(y:float)->float:
 return minf(.88,y)*LEGS[ancestry]+clampf(y-.88,0.,.53)*RIBS[ancestry]+maxf(y-1.41,0.)*CRANIUM[ancestry]

func shape(p:PackedFloat32Array):
 var tall=.097*p[0]
 var leg=.078*p[4]+.54*tall
 var spine=.46*tall
 if ancestry==2:leg*=.78;spine*=.86
 var locations=[]
 var scales=[]
 for i in get_bone_count():
  var part=i if i<16 else i-8
  var s=1. if i<16 else -1.
  var at:Vector3=pivot[i]
  var scale_xyz=Vector3(WIDTH[ancestry],RIBS[ancestry],DEPTH[ancestry])
  if part==0:scale_xyz=Vector3.ONE
  if part in [12,13]:scale_xyz.y=LEGS[ancestry]
  if part in [4,5]:
   scale_xyz=Vector3.ONE*CRANIUM[ancestry]
   if part==4:scale_xyz=scale_xyz.lerp(Vector3(WIDTH[ancestry],CRANIUM[ancestry],DEPTH[ancestry]),.38)
  if part==6:scale_xyz*=Vector3(1.+p[2]*.17,1.,1.+p[2]*.119)
  if part==7:scale_xyz*=Vector3(1.+p[3]*.135,1.,1.+p[3]*.09)
  if part in [14,15,11]:scale_xyz.y=[1.,1.,.933,1.103][ancestry]
  var v=Vector3(at.x*WIDTH[ancestry],profile_y(at.y),at.z*DEPTH[ancestry])
  if part in [8,9,10,11]:
   v.x+=s*.024*p[1]
   if part>=10:v+=Vector3(.005*s,-.019,0)*p[5]*(part-9)
   # Forearm length follows trunk height, with extra reach for the heavier frame.
   if part>=9:
    var reach=float(part-9)
    v.x+=s*reach*[0.,.009,-.013,.006][ancestry]
    v.y+=reach*[0.,-.006,.002,-.014][ancestry]
  if part in [14,15]:v.y=at.y*scale_xyz.y
  elif part==13:v.y+=leg*.5
  elif part in [1,7,12]:v.y+=leg
  elif part in [2,6]:v.y+=leg+.5*spine
  elif part!=0:v.y+=leg+spine
  locations.append(v)
  scales.append(scale_xyz)
  var parent=get_bone_parent(i)
  if parent>=0:
   set_bone_pose_position(i,(v-locations[parent])/scales[parent])
   set_bone_pose_scale(i,scale_xyz/scales[parent])

func head_height(y:float,p:PackedFloat32Array):
 return profile_y(y)+(.078*p[4]+.54*.097*p[0])*(.78 if ancestry==2 else 1.)+.46*.097*p[0]*(.86 if ancestry==2 else 1.)

func breathe(t:float,enable:bool,pose:int=0):
 enable=enable or pose>0
 if not enable and not active:return
 active=enable
 if pose>0:t=0.
 var f=sin(t*1.73)
 var g=sin(t*1.73-.56) if pose==0 else 0.
 var sway=sin(t*.77)
 set_bone_pose_rotation(2,Quaternion(Vector3.FORWARD,.011*sway) if enable else Quaternion.IDENTITY)
 set_bone_pose_rotation(3,Quaternion(Vector3.RIGHT,-.021*f) if enable else Quaternion.IDENTITY)
 set_bone_pose_rotation(4,Quaternion(Vector3.RIGHT,.014*g) if enable else Quaternion.IDENTITY)
 set_bone_pose_rotation(5,Quaternion.from_euler(Vector3(.018*g,.091*sin(t*.69),.011*g)) if enable else Quaternion.IDENTITY)
 for j in [8,16]:
  var side=1. if j==8 else -1.
  set_bone_pose_rotation(j,Quaternion(Vector3.BACK,.018*f*side) if enable else Quaternion.IDENTITY)
  set_bone_pose_rotation(j+1,Quaternion(Vector3.BACK,.028*g*side) if enable else Quaternion.IDENTITY)
  set_bone_pose_rotation(j+2,Quaternion(Vector3.RIGHT,-.055-.042*f) if enable else Quaternion.IDENTITY)
  set_bone_pose_rotation(j+3,Quaternion(Vector3.UP,.06*side*g) if enable else Quaternion.IDENTITY)
  for i in [4,5,6]:set_bone_pose_rotation(j+i,Quaternion.IDENTITY)
 if pose==1:
  set_bone_pose_rotation(4,Quaternion(Vector3.UP,.173))
  set_bone_pose_rotation(5,Quaternion.from_euler(Vector3(-.052,.372,.018)))
  set_bone_pose_rotation(3,Quaternion(Vector3.UP,.094))
 elif pose==2:
  set_bone_pose_rotation(8,Quaternion(Vector3.BACK,.091))
  set_bone_pose_rotation(9,Quaternion.from_euler(Vector3(-.384,0,.117)))
  set_bone_pose_rotation(10,Quaternion(Vector3.RIGHT,-.829))
  set_bone_pose_rotation(11,Quaternion(Vector3.UP,.28))
  set_bone_pose_rotation(5,Quaternion.from_euler(Vector3(.184,.25,0)))
 elif pose==3:
  set_bone_pose_rotation(20,Quaternion(Vector3.RIGHT,-.41))
  set_bone_pose_rotation(21,Quaternion(Vector3.RIGHT,.628))
  set_bone_pose_rotation(22,Quaternion(Vector3.RIGHT,-.23))
  set_bone_pose_rotation(9,Quaternion(Vector3.RIGHT,-.264))
  set_bone_pose_rotation(17,Quaternion(Vector3.RIGHT,.208))
  set_bone_pose_rotation(3,Quaternion(Vector3.UP,-.117))