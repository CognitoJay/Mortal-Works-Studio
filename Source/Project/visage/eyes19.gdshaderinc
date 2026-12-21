// Genesis local eye rig. Socket and eyelid records use millimetres throughout.
// ocular_field encodes rim station, weight, distance and tissue class.
// ocular_profile tracks each of the 99 active facial channels in the editor.
uniform sampler2D ocular_field : filter_nearest, repeat_disable;
uniform sampler2D ocular_profile : filter_linear, repeat_disable;
uniform bool ocular_live=false;
uniform vec3 ocular_motion=vec3(0.0);
uniform float ocular_dilation=0.;
uniform vec4 lens19=vec4(1.,0.,1.,1.);
uniform vec3 other_iris=vec3(-1.,0.,0.);
uniform vec2 wink19=vec2(0.);
uniform float curl19=0.;
uniform mat3 ocular_pose=mat3(1.);
varying vec4 rim_dist;
varying vec3 optical_uv;

void move_lids(inout vec3 vertex, inout vec3 normal, int vid, vec2 uv, out vec4 rim_out, out vec3 uv_out){
 rim_out=vec4(30.,30.,0.,0.);
 uv_out=vec3(uv,0.);
 if(ocular_live){
  vec4 field=texelFetch(ocular_field,ivec2(vid%256,vid/256),0);
  if(field.w>0.){
   float t=clamp(abs(field.x)-.01,0.,1.);
   float s=sign(field.x);
   vec3 span=textureLod(ocular_profile,vec2((t*63.+.5)/64.,s<0.?.25:.75),0.).xyz;
   float upper=step(0.,field.y);
   float whole=abs(field.y);
   float x=t*2.-1.;
   float mid=sqrt(max(0.,1.-x*x));
   float b=max(ocular_motion.z,s<0.?wink19.x:wink19.y);
   b*=1.-.048*s*(1.-b);
   uv_out.z=-b;
   float h=(field.w==2.)?field.z:upper;
   float listen=ocular_motion.y*mix(.053,.145,clamp(h,0.,1.))*(1.-b);
   float shift=whole*(b*(.145-h)+listen);
   vec3 d=shift*span;
   if(field.w==2.){
    // Both exposed parts move together at the aperture. Counter-transport
    // their optical coordinates so the pupil stays round during closure.
    d.z=-mid*b*(.63+1.2*b);
    uv_out.xy+=d.xy/(drop>.0185?5.94:6.41);
    uv_out.z=1.;
    rim_out=vec4((1.-h)*span.y,h*span.y,t,2.);
    rim_out.xy*=max(.01,1.-b+.092*ocular_motion.y*(1.-b));
    // Low, round optical normals maintain a continuous highlight across the
    // original disc boundary, including the compressed centre triangles.
    vec2 base=(uv_out.xy-vec2(s>0.?13.:5.,0.))*vec2(.315,.37);
    vec3 shape=vec3(base.x+.115*s,base.y,1.-.36*dot(base,base));
    normal=normalize(ocular_pose*shape);
   }else{
    float arch=sin(b*3.14159265);
    float direction=upper*2.-1.;
    // The upper fold rides forward over the cornea before settling on the
    // lower rim. The slight overtravel avoids a sliver at full contact.
    d.y-=whole*mid*direction*b*.24;
    d.z=whole*(b*max(0.,-span.z*direction)+mid*(b*mix(.32,1.03,upper)+arch*mix(.19,1.09,upper)));
    if(field.w==1.){
     vec3 closed_normal=normalize(ocular_pose*vec3(.13*s+.47*s*x,-.11*direction,1.));
     normal=normalize(mix(normal,closed_normal,.88*whole*b));
     rim_out=vec4(upper>.5?field.z:30.,upper>.5?30.:field.z,t,1.);
    }else if(field.w==3.){
     rim_out=vec4(30.,.05,t,3.);
    }else if(field.w==4.){
     // Rotate individual fibres towards the cheek with the upper margin.
     d.y-=b*field.z*.61;
     d.z-=b*field.z*.12;
     rim_out=vec4(.0,30.,t,4.);
    }else if(field.w==5.){
     // Individual hairs pivot around the same station as their follicle.
     d.y-=b*field.z*(.81+.39*curl19);
     d.z-=b*field.z*(.11+.05*curl19);
     rim_out=vec4(field.z,30.,t,5.);
    }else{
     if(field.w==8.)d.z-=b*1.7;
     rim_out=vec4(field.z,30.,t,field.w);
    }
   }
   vertex+=ocular_pose*d*.001;
  }
 }
}

float eye_soft(vec2 delta,vec2 radius){
 vec2 p=delta/radius;
 return exp(-dot(p,p));
}

// A shallow refractive bowl behind a convex precorneal tear film. UV is
// expressed in iris radii so the optical axis survives proportional editing.
vec3 cornea(vec2 uv,vec3 sight){
 float side=uv.x>9.?1.:-1.;
 vec4 m=side>0.?right_map:left_map;
 vec2 raw=(optical_uv.z>.5?optical_uv.xy:uv)-vec2(side>0.?13.:5.,0.);
 vec2 surface=vec2(dot(m.xy,raw),dot(m.zw,raw));
 surface+=vec2(.045*side,-.044);
 vec2 gaze=ocular_motion.xy*vec2(.79,.49);
 vec2 viewer=clamp(sight.xy,vec2(-1.),vec2(1.));
 vec2 q=surface-gaze;
 // The deeper pigment shifts slightly relative to the reflected image.
 float parallax=1.-smoothstep(.15,1.17,length(q));
 q-=viewer*(.059+.104*parallax);
 q*=(1.+.083*gaze*gaze)/lens19.x;
 float r=length(q);
 float pix=clamp(fwidth(r),.002,.135);
 float az=atan(q.y,q.x+.000001);
 vec2 dir=q/max(r,.0001);
 float fan=grain(vec3(dir*6.7,r*6.1))-.5;
 float pull=(.037*fan+.009*sin(11.*az+3.*r))*smoothstep(.3,1.,r);
 dir+=vec2(-dir.y,dir.x)*pull;
 vec3 strand=vec3(dir*21.,r*4.);
 float noise=grain(strand+vec3(1.2,7.2,2.2))-.5;
 float knot=grain(vec3(dir*9.,r*6.))-.5;
 float fine=grain(vec3(dir*48.,r*7.)+vec3(6.1,3.3,6.9))-.5;
 float ridge=.59+.076*knot+.111*noise;
 float web=sin(az*46.+3.*sin(az*7.)+knot*6.+r*4.);
 float pits=grain(vec3(dir*14.9,11.*r+3.*noise));
 float stromal=grain(vec3(q*94.,5.5))-.5;
 float fibres=.36*noise+.225*knot+.36*fine+.049*web+.15*stromal;
 float webbing=grain(vec3(dir*12.,5.1*r+1.24*knot))-.5;
 fibres+=.224*webbing+.17*fan;
 fibres*=lens19.z;
 fibres-=.20*smoothstep(.56,.89,pits)*(1.-smoothstep(.041,.24,abs(r-.622)));
 fibres*=1.-.76*smoothstep(.024,.085,pix);
 vec3 choice=(other_iris.r>=0. && side>0.)?other_iris:custom_iris;
 vec3 hue=choice.r>=0.?choice:mix(vec3(.24,.354,.397),iris,.63+.37*iris_strength);
 if(choice.r<0.)hue=mix(hue,vec3(.239,.292,.303),.28);
 else{
  // The colour editor supplies screen swatches. Convert to a bounded tissue
  // reflectance so a saturated choice keeps detail under the bright key.
  float peak=max(hue.r,max(hue.g,hue.b));
  float brown=smoothstep(.035,.255,hue.r-hue.b);
  float luma=dot(hue,vec3(.25,.61,.14));
  hue=mix(hue,vec3(luma),.076);
  hue*=mix(.892,.57,smoothstep(.294,.91,peak))*(1.-.101*brown);
 }
 vec3 c=hue*(.907+fibres-.239*q.y);
 c*=1.-.15*exp(-pow(abs(r-.78)*16.,2.))*(.5+knot);
 float inner=1.-smoothstep(ridge-.11,ridge+.12,r);
 c=mix(c,c*vec3(1.09,.87,.58)+vec3(.096,.062,.034),.5*inner);
 c*=.68+.32*smoothstep(.381,.702+.028*knot,r);
 c+=vec3(.055,.044,.028)*exp(-pow(abs(r-ridge)*34.,2.))*(.81+noise);
 float pupil=.382+ocular_dilation+lens19.y;
 c=mix(vec3(.026,.034,.049),c,smoothstep(pupil-.024-pix*.44,pupil+.041+pix*.44,r));
 float rim=smoothstep(.735,.982,r+.041*noise);
 c=mix(c,vec3(.041,.056,.078)+.059*hue,.91*rim);
 float u=side*raw.x;
 float corner=smoothstep(.95,2.38,abs(u));
 float medial=smoothstep(1.24,2.31,-u);
 vec3 white=mix(vec3(.571,.557,.559),vec3(.516,.353,.34),corner);
 white+=vec3(.04,.036,.026)*exp(-.8*dot(raw,raw));
 float vascular=grain(vec3(raw*vec2(3.,9.),side+3.));
 float capillary=1.-smoothstep(.01,.1,abs(vascular-.46));
 float dendrite=smoothstep(.33,.78,grain(vec3(raw*vec2(1.8,5.),side+2.5)));
 // A handful of fine vessels curve away from the inner and outer canthi.
 float cap=0.;
 for(int branch=0;branch<4;branch++){
  float fi=float(branch);
  float branch_y=sin(3.17*fi+side*2.74)*.39-.18+.075*fi;
  float amp=.058*sin(8.2*u+4.19*fi+side)+.021*sin(19.3*u+2.25*fi+side)+.009*sin(44.2*u+fi);
  float bend=raw.y-(branch_y+amp+sin(2.6*fi+side)*.14*(abs(u)-1.26));
  float rad=(.007+.009*fi)*(.5+corner*.72);
  cap+=exp(-pow(abs(bend)/(rad+.45*pix),2.))*.92;
 }
 cap*=smoothstep(1.,1.85,abs(u))*(1.-smoothstep(2.16,2.47,abs(u)))*(.66+.38*dendrite);
 white-=vec3(.009,.106,.091)*(cap+.90*capillary*dendrite*corner)*(1.-smoothstep(.026,.085,pix));
 white+=vec3(.024,.026,.021)*(vascular-.5)*corner;
 c=mix(c,white,smoothstep(.935-pix*.52,1.083+pix*.52,r));
 // Contact occlusion is in physical units, tracking both moving lid margins.
 float roof=(drop>.0185?.60:.745)+.145*u-.115*u*u;
 float upper=optical_uv.z>.5?rim_dist.x:6.*(roof-raw.y);
 float lower=optical_uv.z>.5?rim_dist.y:6.*(raw.y+.762);
 float edge=min(upper,lower);
 c*=1.-.508*(1.-smoothstep(-.37,5.42,upper))-.158*(1.-smoothstep(-.12,2.48,lower))-.082*corner;
 c*=1.-.19*(1.-smoothstep(-.067,.83,edge));
 c=mix(c,vec3(.497,.227,.204),.68*medial);
 c+=vec3(.031,.028,.025)*eye_soft(vec2(u+.34,raw.y+.51),vec2(.78,.13));
 // Broad reflected sky, softbox with a mullion, and a second bounce are
 // driven by the local view direction, independent of the moving pupil.
 vec2 mirror=surface-.24*gaze-.77*viewer;
 float glass=smoothstep(-.24,1.25,upper)*(1.-.65*corner)*lens19.w;
 float power=.87+.13*clamp(sight.z,0.,1.);
 c+=vec3(.046,.056,.061)*eye_soft(mirror-vec2(.39,.14),vec2(.63,.21))*glass;
 c+=vec3(.089,.106,.137)*eye_soft(mirror-vec2(-.05,.36),vec2(.72,.41))*glass;
 vec2 key=mirror-vec2(-.302,.257);
 key.y-=key.x*.15;
 vec2 panel=abs(key)/(vec2(.105,.055)+pix*.31);
 float footprint=1.-smoothstep(.69,1.38,pow(dot(panel*panel,panel*panel),.25));
 footprint*=1.-.51*(1.-smoothstep(.004,.02,abs(key.x-.025)))*(1.-smoothstep(.012,.035,pix));
 c+=vec3(.645,.693,.76)*footprint*glass*power;
 // Cooler fill from a second rectangular window, visible through the limbus.
 vec2 foil=mirror-vec2(.521,.167);
 foil.x+=.19*foil.y;
 vec2 pad=abs(foil)/(vec2(.081,.095)+pix*.29);
 float fill=1.-smoothstep(.61,1.37,pow(dot(pad*pad,pad*pad),.25));
 c+=vec3(.214,.253,.295)*fill*glass;
 c+=vec3(.044,.062,.08)*eye_soft(foil,vec2(.23,.29))*glass;
 c+=vec3(.233,.248,.265)*eye_soft(mirror-vec2(-.102,.301),vec2(.061,.043)+pix*.2)*glass;
 c+=vec3(.115,.143,.158)*eye_soft(mirror-vec2(.39,-.49),vec2(.212,.064))*glass;
 float film=eye_soft(vec2(lower-.20,0.),vec2(.165,1.))*(.41+.59*pow(.5+.5*cos(raw.x*4.8+.5),2.));
 c+=film*vec3(.135,.103,.099)*lens19.w;
 float boundary=exp(-pow(abs(lower-.09)/(.093+1.6*pix),2.))*(1.-.83*corner);
 c+=boundary*vec3(.245,.267,.292)*lens19.w*(.314+.69*pow(.5+.5*sin(6.2*raw.x+viewer.x),2.));
 return c;
}

vec3 lid_tint(vec3 c){
 if(rim_dist.w>.5 && rim_dist.w<1.5){
  float u=rim_dist.z;
  float inside=smoothstep(.0,.13,u)*(1.-smoothstep(.86,1.,u));
  float lower=rim_dist.y;
  float upper=rim_dist.x;
  float depth=exp(-upper*1.61);
  // The crease follows the same station as the upper fibre roots, and
  // relaxes as the stretched lid covers the cornea.
  float open=1.+min(0.,optical_uv.z);
  float fold=upper-(2.9+1.34*sin(3.14159*u)+.22*sin(9.3*u));
  float contact=exp(-pow(abs(fold)*1.2,2.));
  float curl=exp(-pow(abs(fold+1.01)*.87,2.));
  float crease=(drop>.0185?.28:.86)*open*inside;
  c*=1.+crease*(.073*curl-.168*contact);
  c+=vec3(.023,.012,.01)*exp(-pow(abs(lower-1.7)*.87,2.))*inside;
  float blush=exp(-lower*.49);
  float shade=exp(-pow(abs(lower-4.4)*.35,2.));
  float rim_fold=exp(-pow(abs(lower-.8)*1.03,2.));
  c*=1.-(.213*blush+.448*depth+.108*shade-.103*rim_fold)*inside;
  c+=vec3(.04,-.029,-.015)*inside*blush;
  // The cosmetic follows the physical rim when the actor blinks.
  float stroke=(1.-smoothstep(.19,.76+1.07*u,upper))*smoothstep(.05,.33,u)*(1.-smoothstep(.935,1.,u));
  c=mix(c,vec3(.065,.045,.069)+c*.075,liner*stroke);
  c*=1.-.46*liner*exp(-lower*.86)*inside*smoothstep(.29,.79,u);
  float sheen=exp(-pow(abs(lower-.135)*4.5,2.));
  c+=vec3(.125,.113,.09)*sheen*inside*(.71+.29*cos(20.*u));
 }else if(rim_dist.w>2.5 && rim_dist.w<3.5){
  c*=vec3(.91,.868,.89);
  c+=vec3(.044,.036,.025)*(.7+.3*cos(26.*rim_dist.z));
 }else if(rim_dist.w>6.5 && rim_dist.w<7.5){
  float catchlight=.018+.179*pow(.5+.5*cos(rim_dist.z*16.1),8.);
  catchlight*=.77+.23*sin(rim_dist.z*71.3);
  c+=vec3(.92,.95,1.)*catchlight*(1.+min(0.,optical_uv.z))*lens19.w;
 }else if(rim_dist.w>7.5){
  c+=vec3(.318,.28,.259)*eye_soft(vec2(rim_dist.z-.037,0.),vec2(.0086,1.))*lens19.w*(1.+min(0.,optical_uv.z));
 }
 return c;
}
