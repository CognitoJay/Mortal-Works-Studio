shader_type spatial;
render_mode cull_back;
#include "res://studio/chart.gdshaderinc"
uniform vec2 cover=vec2(0.);
uniform vec3 roots=vec3(.415,.227,.13);
uniform bool portrait=true;
uniform bool fitted_tank=false;
uniform float liner : hint_range(0.,1.) = 0.;
uniform int heritage=0;
uniform vec3 tint=vec3(1.);
uniform vec3 custom_iris=vec3(-1.,0.,0.);
uniform vec3 iris=vec3(.27,.39,.46);
uniform float iris_strength=.52;
uniform float warmth=0.;
uniform float beard=0.;
uniform float retreat=0.; uniform float drop=0.; varying vec3 pos;
float hash3(vec3 p){
 p=fract(p*vec3(.1031,.11369,.13787));
 p+=dot(p,p.yzx+19.19);
 return fract((p.x+p.y)*p.z);
}
float grain(vec3 p){
 vec3 i=floor(p), f=fract(p);
 f=f*f*(3.-2.*f);
 vec3 x=vec3(1,0,0), y=x.yxz, z=x.zyx;
 return mix(mix(mix(hash3(i),hash3(i+x),f.x),mix(hash3(i+y),hash3(i+y+x),f.x),f.y),
 mix(mix(hash3(i+z),hash3(i+x+z),f.x),mix(hash3(i+y+z),hash3(i+y+x+z),f.x),f.y),f.z);
}
uniform vec4 left_map=vec4(1.,0.,0.,1.);
uniform vec4 right_map=vec4(1.,0.,0.,1.);
#include "res://visage/eyes19.gdshaderinc"
#include "res://visage/dermis19.gdshaderinc"

uniform sampler2D contact19 : filter_nearest, repeat_disable;
uniform bool has_contact19=false;
uniform vec3 shadow_a=vec3(0.);
uniform vec3 shadow_b=vec3(0.);
varying float shade19;
void vertex(){
 shade19=0.;
 if(has_contact19 && cover.x>0. && portrait && UV.x<-.4){
  ivec2 index=ivec2(VERTEX_ID%256,VERTEX_ID/256);
  vec4 under=texelFetch(contact19,index,0);
  vec3 upper=texelFetch(contact19,index+ivec2(0,256),0).rgb;
  vec3 a=(under.gba*255.-128.)/127.;
  vec3 b=(upper*255.-128.)/127.;
  shade19=clamp(under.r+dot(a,shadow_a)+dot(b,shadow_b),0.,1.);
 }
 vec4 rim;
 vec3 opt;
 move_lids(VERTEX,NORMAL,VERTEX_ID,UV,rim,opt);
 rim_dist=rim;
 optical_uv=opt;
 pos=VERTEX;
 pos.z+=retreat*smoothstep(1.411,1.486,pos.y);
 pos.y+=drop*smoothstep(1.419,1.476,pos.y);
 depth_chart19=pos.z;
 if(rest_bound19&&portrait){
  float rest_z=texelFetch(rest_depth19,ivec2(VERTEX_ID%256,VERTEX_ID/256),0).r;
  depth_chart19=rest_z+retreat*smoothstep(1.411,1.486,UV.y);
 }
}
void fragment(){
 vec3 ink=COLOR.rgb*tint;
 vec3 srgb=1.055*pow(max(ink,vec3(0.0001)),vec3(.4166667))-.055;
 vec3 anchor=(portrait&&UV.x<-.4)?vec3(-UV.x-1.,UV.y,pos.z):pos;
 float pores=grain(anchor*1620.)-.5;
 float fleck=grain(anchor*573.);
 float small=grain(anchor*237.)-.5;
 float pigment=grain(anchor*71.)-.5;
 vec3 local=pos;
 float cheek=float(portrait)*smoothstep(.068,.103,local.z)*(1.-smoothstep(.01,.033,abs(local.y-1.585)));
 float freckles=smoothstep(.735,.915,fleck)*(.055+cheek*.41);
 srgb+=vec3(.026,.034,.029)*(small+.39*pigment)+vec3(.033)*pores-vec3(.066,.092,.075)*freckles;
 srgb=mix(srgb,srgb*vec3(1.,1.061,1.088),.68);
 float eye=(portrait&&UV.x>1.)?1.:0.;

 float mask=smoothstep(1.467,1.573,pos.y)*(1.-smoothstep(1.642,1.68,pos.y))*smoothstep(.026,.085,pos.z);
 float value=dot(srgb,vec3(.27,.61,.12));
 srgb*=1.+warmth*mask*vec3(.035,.01,-.03);
 float jaw=smoothstep(1.49,1.515,pos.y)*(1.-smoothstep(1.543,1.589,pos.y))*smoothstep(.055,.103,pos.z);
 float mouth=(1.-smoothstep(.024,.043,abs(pos.x)))*(1.-smoothstep(.009,.018,abs(pos.y-1.538)));
 float beardmask=jaw*(1.-mouth)*smoothstep(.086,.24,value);
 srgb+=beardmask*(beard<0.?mix(vec3(0.),vec3(.14,.083,.05),(1.-smoothstep(.26,.63,value)))*(-beard):vec3(-.20,-.162,-.127)*beard);
 float skin=mask*(1.-eye)*smoothstep(.20,.39,value);
 vec3 undertone=vec3(0.);
 if(heritage==1){
  undertone=vec3(-.01,.007,.016);
  srgb+=skin*cheek*smoothstep(.835,.939,fleck)*vec3(.116,.083,.054);
 }else if(heritage==2){
  undertone=vec3(.015,-.013,-.02);
  srgb+=skin*cheek*vec3(.024,-.009,-.005);
 }else if(heritage==3){
  undertone=vec3(.01,.022,-.015);
  srgb+=skin*cheek*(.055*pigment+.063*small-.02);
 }
 srgb+=skin*undertone;
 if(eye>.5)srgb=cornea(UV,normalize(transpose(mat3(VIEW_MATRIX)*mat3(MODEL_MATRIX)*ocular_pose)*VIEW)); else srgb=lid_tint(srgb);
 if(portrait && UV.x<-.4 && pos.z>.064){
  float x=abs(anchor.x)*1000.;
  if(drop>.0185){
   float y=anchor.y*1000.-1581.72;
   float arch=10.+4.5*exp(-pow(abs(x-36.)/11.,2.))-.009*pow(max(x-39.,0.),2.);
   float width=clamp(3.05-.058*(x-17.),.92,3.7);
   float line=(y-arch)/width;
   float density=smoothstep(10.,17.,x)*(1.-smoothstep(43.,52.,x))*(1.-smoothstep(.15,1.47,abs(line)));
   float hair=grain(vec3(x*.19,(y-arch)*2.18-x*.91+line*line*.41,4.));
   float strokes=smoothstep(.24,.69,hair);
   srgb*=1.+density*(.34*strokes-.176);
  }
  float vermilion=(1.-smoothstep(15.,26.,x))*(1.-smoothstep(4.,10.,abs(anchor.y*1000.-(drop>.0185?1519.:1532.))));
  srgb+=vermilion*vec3(.037,.027,.025)*(grain(vec3(anchor.x*1710.,anchor.y*297.,.5))-.5);
 }
 if(portrait && UV.x<-.4){
  float h=anchor.y*1000.;
  float xx=abs(anchor.x)*1000.;
  float under=1.-smoothstep(1445.,drop>.0185?1483.:1501.,h);
  float throat=smoothstep(1380.,1441.,h)*under*smoothstep(.009,.052,pos.z);
  float tendon=exp(-pow(abs(xx-23.-.24*(h-1442.))/11.,2.));
  srgb*=1.+throat*(.066*tendon-.106-.038*exp(-xx*.045));
  float scalp=cover.x*UV2.x*.85;
  float face_hair=cover.y*UV2.y;
  float m=max(scalp,face_hair);
  vec2 mm=anchor.xy*1000.;
  // Stable root pigment follows rest UV through speech and jaw edits.
  float stubble=grain(vec3(mm.x*2.34+sign(mm.x)*.42*mm.y,.99*mm.y,11.636));
  float tip=grain(vec3(mm.x*3.56-.27*mm.y,1.93*mm.y,87.944));
  float strand=smoothstep(.58,.82,.59*stubble+.41*tip+.092*small);
  float short_hair=smoothstep(.04,.49,face_hair);
  float amount=mix(.87+.25*strand+.15*small,.63+.29*short_hair+.31*strand+.052*small,step(scalp,face_hair));
  vec3 base=mix(srgb*.48,roots*.46,.51);
  srgb=mix(srgb,base,clamp(m*amount,0.,1.));
 }
 vec3 pore_n;vec4 film;vec2 scatter;
 srgb=tissue(srgb,COLOR.rgb,vec3(anchor.xy,depth_chart19),pos,NORMAL,VERTEX*1000.,UV2,portrait&&UV.x<-.4,!portrait,pores,pigment,small,pore_n,film,scatter);
 if(!fitted_tank && portrait && UV.x<-.4 && anchor.y<1.466){
  float edge=1.328+.137*smoothstep(.006,.108,abs(anchor.x))-anchor.y;
  if(edge>-.001)srgb=practice_knit(srgb,anchor.xy,min(edge,.025),film);
 }
 if(!portrait && UV2.x<-.5 && UV2.y>-.001){
  if(!fitted_tank)srgb=practice_knit(srgb,UV,UV2.y,film);
  else if(UV.y<1.262 && abs(UV.x)<(UV.y>1.06 ? .119 : .203))srgb=vec3(.076,.083,.095);
 }
 if(!portrait && UV2.x+UV2.y>.001)srgb=digit_detail(srgb,UV,UV2,tint,film);
 // Warm bounce and attenuated film beneath fitted locks.
 srgb*=1.-vec3(.224,.25,.266)*shade19;
 scatter.y*=1.-.57*shade19;
 dermis_normal=pore_n;dermis_coat=film;dermis_scatter=scatter;
 ALBEDO=OUTPUT_IS_SRGB?srgb:pow(max((srgb+.055)/1.055,vec3(0.)),vec3(2.4));
 if(mw_guide>0 && portrait && UV.x<-.4 && FRONT_FACING){
  float sight=drop>.0185?1.582:1.596;
  vec3 mm=vec3(anchor.x,anchor.y-sight,depth_chart19-.115)*1000.;
  vec4 cage=mw_map(mm,1.);
  ALBEDO*=1.-cage.a*.91;
  EMISSION=cage.rgb*cage.a*1.04;
 }
 if(!FRONT_FACING){ALBEDO*=.55;}
 ROUGHNESS=mix(.54+pores*.16,.19,eye);
 SPECULAR=.21;
}
void light(){
 float eye=(portrait&&UV.x>1.)?1.:0.;
 dermal_light(VIEW,NORMAL,LIGHT,LIGHT_COLOR*ATTENUATION/PI,eye,dermis_normal,dermis_coat,dermis_scatter,DIFFUSE_LIGHT,SPECULAR_LIGHT);
}
