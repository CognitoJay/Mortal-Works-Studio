// R19. Material coordinates stay on the undeformed bust's XY chart, in mm.
// GGX-like dual lobes use the pore normal. Diffuse uses the smooth surface.
// The wrapped, colour-dependent diffusion model is local, with backlight for
// thin tissue. No framebuffer reads, temporal history or external skin maps.
// Candidate cosmetics share the same tint, hair dye and undeformed landmarks.
uniform float stubble19 : hint_range(0.0,1.0) = 0.0;
uniform float lip19 : hint_range(-1.0,1.0) = 0.0;
uniform float sun19 : hint_range(0.0,1.0) = 0.0;
// Per-vertex depth fills the third dimension of the undeformed chart.
uniform sampler2D rest_depth19 : filter_nearest, repeat_disable;
uniform bool rest_bound19 = false;
varying float depth_chart19;
varying vec3 dermis_normal;
varying vec4 dermis_coat;
varying vec2 dermis_scatter;

float bell1(float v){return exp(-v*v);}
float bell2(vec2 p,vec2 mean,vec2 sd){
 vec2 q=(p-mean)/sd;
 return exp(-dot(q,q));
}
vec2 follicle_key(vec2 x){
 vec3 q=fract(x.xyx*vec3(.116973,.14872,.19465));
 q+=dot(q,q.yzx+49.76);
 return fract((q.xx+q.yz)*q.zy);
}
// Small pigment islands. Random sizes, ellipticity, opacity and spacing
// are independent. This function is only evaluated in freckled regions.
float sunspot(vec2 p,float amount,float noise_at_edge,float texel){
 vec2 key=floor(p);
 vec2 center=.204+.592*follicle_key(key);
 vec2 seed=follicle_key(key+vec2(24.841,7.73));
 vec2 shape=follicle_key(key-vec2(8.394,3.72));
 vec2 delta=fract(p)-center;
 delta.x+=.28*(shape.x-.5)*delta.y;
 delta.y*=.72+.83*shape.y;
 float r=(.069+.118*seed.x*seed.x)*(1.+.28*noise_at_edge);
 float d=dot(delta,delta);
 float d2=r*r+.34*texel*texel;
 float base=exp(-d/d2)*r*r/d2;
 return base*(.53+.54*shape.x)*smoothstep(.0,.36,amount*.79+.095-seed.y);
}

// Short shafts sprout from below the skin, with a wider root shadow.
// Both the depth and apparent length fade into the average at distance.
float beard_dot(vec2 q,float amount,float texel){
 vec2 index=floor(q);
 vec2 r=follicle_key(index);
 vec2 seed=follicle_key(index+vec2(1.472,51.418));
 vec2 delta=fract(q)-(.219+.562*r);
 float rad=.058+.039*seed.y;
 float len=(.031+.224*amount)*(.54+.60*seed.x);
 float t=clamp(delta.y,-min(len,.18+.54*(1.-r.y)),min(len,.18+.54*r.y));
 vec2 point=vec2(delta.x+t*(seed.y-.5)*.69,delta.y-t);
 rad*=1.+.32*t/max(len,.02);
 float area=rad*rad;
 float sampled_area=area+.21*texel*texel;
 float w=sqrt(area/sampled_area);
 float fiber=exp(-dot(point,point)/sampled_area)*w;
 float root=exp(-dot(delta,delta)/(.025+.26*texel*texel))*.025/(.025+.26*texel*texel);
 return (.83*fiber+.39*root)*smoothstep(.07,.49,.38*amount+.96*r.x);
}

// Each cell can contain a pore whose full support stays inside the cell.
// Domain rotation and a low-frequency warp keep the spacing irregular.
float skin_cells(vec2 p,float w){
 vec2 i=floor(p);
 vec2 r=follicle_key(i);
 vec2 delta=fract(p)-(.23+.54*r);
 delta.y*=1.16;
 float d2=dot(delta,delta);
 float rad=.068+.106*r.y;
 float dd=rad*rad+.36*w*w;
 float pit=exp(-d2/dd)*rad*rad/dd;
 float rim=exp(-d2/(dd*2.65))*rad*rad/dd;
 return (pit-.276*rim)*(.51+.79*r.x);
}
vec3 relief_normal(vec3 dp,vec3 n,float h){
 vec3 dx=dFdx(dp);
 vec3 dy=dFdy(dp);
 vec3 sx=cross(dy,n);
 vec3 sy=cross(n,dx);
 float jac=dot(dx,sx);
 vec3 change=(dFdx(h)*sx+dFdy(h)*sy)*(sign(jac)/max(.0005,abs(jac)));
 return normalize(n-clamp(change,vec3(-.19),vec3(.19)));
}
vec3 tissue(vec3 color,vec3 base,vec3 rest,vec3 placed,vec3 n,vec3 surf,vec2 roots_uv,
            bool mapped,bool body,float input_grain,float pigment,float small,
            out vec3 micro_normal,out vec4 micro_coat,out vec2 transport){
 float male=drop>.0185?1.:0.;
 vec2 p=rest.xy*1000.;
 float oriented=placed.z*1000.;
 // Derivatives are evaluated across the full fragment quad, including at edges.
 float footprint=max(length(dFdx(surf)),length(dFdy(surf)));
 float near_face=1.-smoothstep(.35,.82,footprint);
 float face=mapped?smoothstep(58.,92.,oriented):0.;
 vec2 h=vec2(abs(p.x),p.y);
 float u=h.x;
 float y=p.y;
 float eye_y=mix(1596.7,1581.7,male);
 float eye_x=mix(31.8,29.1,male);
 float seam=mix(1529.36,1517.96,male);
 float lip_w=mix(23.7,26.6,male);
 float gap=y-seam;
 float nx=u/lip_w;
 // Trace both peaks of the bow, follow the lower roll to the commissure.
 float span=max(.016,1.-nx*nx);
 float peak=bell1((u-5.9)/4.4);
 float top=(6.02+1.58*peak-.34*male)*pow(span,.78);
 float bottom=(8.46-.43*male)*pow(span,.84);
 float lip_curve=gap-.28*bell1((u-6.)/4.4)+.36*nx;
 float contour=min(top-lip_curve,bottom+lip_curve);
 float lip_zone=(1.-smoothstep(lip_w-4.,lip_w+1.,u))*face;
 float vermilion=smoothstep(-1.22,1.28,contour)*lip_zone;
 float crimson=smoothstep(.14,.27,base.r-base.g)*smoothstep(.012,.079,base.b-base.g+.061);
 float lip=vermilion*mix(.71,1.,crimson);
 float lower_lip=lip*(1.-smoothstep(-.6,1.53,gap));
 float rim=bell1((contour-.18)/1.26)*lip_zone;
 float mucosa=bell1((lip_curve+.19)/.91)*lip_zone;
 float corner=bell2(h,vec2(lip_w-.35,seam-.29),vec2(3.65,1.66))*face;
 float socket=bell2(h,vec2(eye_x,eye_y+.77),vec2(23.,12.7))*face;
 float soft_lid=bell2(h,vec2(eye_x,eye_y-8.45),vec2(17.6,4.2))*face;
 float nose_y=mix(1561.7,1549.8,male);
 float nose=bell2(h,vec2(2.,nose_y),vec2(15.1,10.5))*face;
 float bridge=bell2(h,vec2(1.,nose_y+17.),vec2(8.5,21.))*face;
 float ala=bell2(h,vec2(11.-male,nose_y-7.),vec2(8.8,5.4))*face;
 float nostril=bell2(h,vec2(8.+male,mix(1553.,1542.,male)),vec2(5.55,2.9))*face;
 // Keep indirect bounce out of the nostril lumen. The rest depth and
 // pigment distinguish it from the curved rim, even in a smile.
 float depth_stop=mix(138.5,155.5,male);
 float lumen=bell2(h,vec2(8.5,mix(1554.2,1542.,male)),vec2(7.8,5.7))*face;
 lumen*=1.-smoothstep(.140,.29,base.r);
 lumen*=1.-smoothstep(depth_stop-2.,depth_stop+5.,rest.z*1000.);
 lumen=smoothstep(.09,.56,lumen);
 float cheek=bell2(h,vec2(41.,eye_y-24.),vec2(21.8,17.6))*face;
 float blush=bell2(h,vec2(39.,eye_y-17.),vec2(29.,13.7))*face;
 float forehead=bell2(h,vec2(1.,eye_y+34.),vec2(42.,31.))*face;
 float chin=bell2(h,vec2(2.,seam-18.),vec2(23.,12.))*face;
 float ear=(mapped?smoothstep(58.,75.,u):0.)*bell2(vec2(oriented,y),vec2(33.,eye_y-6.),vec2(42.,34.8));
 float thin=clamp(.94*ear+.48*ala+.36*lip+.12*cheek,0.,1.);
 float hair=clamp(max(cover.x*roots_uv.x,cover.y*roots_uv.y),0.,1.);
 float uncovered=mapped?1.-smoothstep(.12,.88,hair):1.;
 float front_mask=face*smoothstep(1440.,1533.,y)*(1.-smoothstep(1660.,1700.,y));
 float surface=(body||mapped)?smoothstep(.043,.202,base.r)*uncovered:0.;
 // Skin grain at three scales, converging smoothly at a distance.
 vec2 cell_uv=mat2(vec2(1.156,-.643),vec2(.63,1.184))*p+vec2(.96*small,1.324*pigment);
 float pore=skin_cells(cell_uv,footprint*1.16);
 float micro=grain(vec3(p*3.15,20.13))-.5;
 float lines=grain(vec3(p*1.55,17.36))-.5;
 float grain_detail=near_face*(.37*input_grain+.41*lines+.36*micro);
 float oil=clamp(.52*nose+.365*bridge+.055*forehead+.086*cheek+.09*chin+.034*socket,0.,1.);
 float pit=pore*near_face*(.35+cheek+.57*nose+.22*forehead);
 float dot_tone=grain(vec3(p*.71,25.5));
 float meso=grain(vec3(p*.28,11.2))-.5;
 float sparse=smoothstep(.715,.942,dot_tone+.146*meso)*(.46*blush+.33*nose+.11*forehead);
 float warp=grain(vec3(p.x*.87,gap*.32,16.2))-.5;
 float combx=p.x*(1.+.01*gap)+warp*.44;
 float groove=grain(vec3(combx*1.38,gap*.226,61.))-.5;
 float fold=grain(vec3(combx*2.89,gap*.5,95.33))-.5;
 // Radially splayed furrows gather where the lips meet. The upper
 // and lower tracks have independent offsets and taper into the border.
 float track=(p.x*(.546+.0049*abs(gap))+.292*warp+.033*gap+.041*gap*meso)+step(0.,gap)*16.42;
 vec2 segment=follicle_key(vec2(floor(track),42.9));
 float across=fract(track)-.23-.54*segment.x;
 across+=.022*gap*(.5-segment.y)+.064*fold;
 float depth=abs(gap)/(gap>0.?top+.24:bottom+.24);
 float radius=.042+.053*segment.y;
 float w=sqrt(radius*radius+.042*footprint*footprint);
 float valley=bell1(across/w)*radius/w*(.48+.52*segment.y);
 valley*=mix(.29,1.,smoothstep(.18,.54,segment.x+segment.y));
 valley*=bell1((depth-(.24+.33*segment.x))/(.25+.42*segment.y));
 valley*=smoothstep(-.5,1.6,contour)*(1.-smoothstep(.73,1.67,footprint));
 float variable=groove+.34*fold-.59*valley;
 float fine_mask=1.-smoothstep(.065,.36,footprint);
 // Height values are in mm. The optical highlight breaks first at
 // lip creases while the low frequencies continue to shade the form.
 float height=.044*grain_detail+.039*small-.048*pit+.021*meso;
 height=mix(height,.036*lines+.148*variable,lip*near_face);
 vec3 bump=relief_normal(surf,n,height);
 float bump_weight=surface*clamp(near_face+.25*fine_mask,0.,1.);
 micro_normal=normalize(mix(n,bump,bump_weight));
 float coat=(.31+.36*oil+.33*lip+.35*lower_lip)*(.992+.143*lines+.072*fine_mask*micro);
 float wet=mix(.061+.625*oil,.64+.54*lower_lip,lip)+.139*rim;
 wet*=max(.02,1.+.77*grain_detail+.85*lip*variable-.49*pit);
 wet*=1.-male*(.29-.158*oil);
 wet*=1.-.82*mucosa;
 micro_coat=vec4(surface,coat,wet,clamp(oil+.73*lip,0.,1.));
 transport=vec2(thin,body?.87:1.);
 transport*=1.-.923*lumen;
 if(mapped||body){
  // Keep the wheel and ancestry tint. The neutral mask is tied to the
  // undeformed mesh rather than to the camera or the active expression.
  float k=surface;
  float blood=clamp(1.-.61*float(heritage==3),0.,1.);
  color*=1.-.038*k;
  color+=k*vec3(.012,.015,.013);
  color+=k*front_mask*vec3(.009,.019,.017);
  color+=k*vec3(.026,.021,.022)*(grain_detail+.36*meso);
  color-=k*vec3(.076,.094,.072)*sparse;
  color-=k*vec3(.069,.088,.084)*pit;
  color+=k*blood*vec3(.021,-.006,-.002)*blush;
  color+=k*vec3(.019,-.011,-.007)*ear;
  color+=k*vec3(.004,.016,.012)*ala;
  color+=k*vec3(.021,-.006,.003)*nose;
  color+=k*vec3(.055,.032,.016)*soft_lid;
  color+=k*vec3(.012,-.009,-.006)*socket*(1.-soft_lid);
  color+=k*vec3(.009,-.012,-.021)*forehead;
  color*=1.-.39*nostril*(1.-smoothstep(.105,.315,base.r));
  color=mix(color,color*vec3(.69,.61,.66)+vec3(.044,.017,.021),lumen);
  color*=1.-.134*corner;
  // Softened vermilion and a darker contact margin. Pigment, not emission.
  vec3 hue=mix(vec3(.626,.273,.238),vec3(.565,.292,.228),male);
  vec3 lip_target=hue*pow(max(tint,vec3(.003)),vec3(.388));
  lip_target*=.825+.47*smoothstep(.16,.63,base.r);
  float glaze=k*lip*smoothstep(.069,.287,base.r);
  color=mix(color,lip_target,glaze*(.68-.17*male));
  color*=1.-.123*mucosa;
  color+=vec3(.089,.047,.048)*glaze*variable;
  color-=vec3(.047,.031,.024)*glaze*valley;
  color+=vec3(.036,.019,.012)*rim*k;
  if(mapped&&sun19>0.){
   float field=clamp(.78*blush+.55*cheek+.76*nose+.69*bridge+.24*forehead,0.,1.);
   field*=clamp(1.-1.21*socket-.89*nostril-.86*lip,0.,1.);
   if(field>.001){
    float strength=clamp(sun19,0.,1.);
    vec2 island=mat2(vec2(.191,.122),vec2(-.122,.191))*p;
    vec2 drift=vec2(grain(rest*237.),grain(rest*71.))-.5;
    float a=sunspot(island+vec2(.15,.32)*drift,strength,lines,.227*footprint);
    vec2 dust=mat2(vec2(.407,-.196),vec2(.196,.407))*p;
    float b=sunspot(dust+vec2(.43,.23)*drift.yx,strength,meso,.452*footprint);
    float pigment_mask=clamp((1.12*a+.69*b+.036)*field*k,0.,1.)*sqrt(strength);
    color*=1.-pigment_mask*vec3(.283,.422,.419);
   }
  }
  if(mapped&&lip19!=0.){
   float shade=clamp(lip19,-1.,1.);
   // Alter pigment only. Existing lip ridges and the seam retain their relief.
   vec3 soft=color*vec3(1.02,1.324,1.37)+vec3(.027,.034,.02);
   vec3 rose=color*vec3(.839,.459,.769)+vec3(.036,.0,.012);
   vec3 garnet=color*vec3(.636,.165,.352)+vec3(.046,.005,.022);
   rose=mix(rose,garnet,smoothstep(.47,.92,shade));
   vec3 pigment_hue=shade<0.?soft:rose;
   color=mix(color,pigment_hue,glaze*abs(shade)*(1.-.34*mucosa));
  }
  if(mapped&&liner>0.){
   float outer=u-eye_x;
   float sweep=y-eye_y-.37*max(0.,outer-10.);
   float smoke=bell2(vec2(outer,sweep),vec2(5.7,4.9),vec2(14.6,5.5));
   float corner_line=bell1((sweep+.44)/(1.+.44*clamp((20.-outer)*.125,0.,1.)));
   corner_line*=smoothstep(10.,14.,outer)*(1.-smoothstep(14.,21.5,outer));
   float wash=liner*face;
   color*=1.-wash*smoke*vec3(.54,.62,.485);
   color=mix(color,color*.13+vec3(.065,.042,.064),wash*corner_line);
  }
  if(mapped&&male>.5&&stubble19>0.&&cover.y<.5&&roots_uv.y>.008){
   float growth=clamp(stubble19,0.,1.);
   float moustache=bell2(h,vec2(11.,1531.),vec2(14.,6.));
   // Sweep the grain from the moustache to the jaw, then unwrap
   // the cheek onto its depth plane as the frontal chart folds back.
   float flow=.162-.48*moustache+.18*smoothstep(22.,61.,u);
   float depth=.862*(rest.z*1000.-48.);
   float side=smoothstep(16.,53.,u);
   float jaw=1.-smoothstep(1480.,1513.,y);
   float arc=atan(p.x,mix(max(38.,depth),depth,side));
   float radius=length(vec2(p.x,depth));
   float elevation=(y-1528.)-.79*jaw*max(0.,60.-radius);
   vec2 q=vec2(65.*arc+sign(p.x)*elevation*flow,elevation);
   float zone_noise=grain(vec3(.27*q,0.231))-.5;
   float patch=grain(vec3(.114*q,35.69))-.5;
   vec2 drift=vec2(grain(vec3(q*.514,4.95)),grain(vec3(q*.41,1.94)))-.5;
   float root_mask=smoothstep(.009,.81,roots_uv.y*(1.+.28*drift.x+.27*zone_noise));
   float density=mix(root_mask,sqrt(root_mask),.32*growth)*(1.-lip);
   density*=clamp(.790+.22*zone_noise+.16*patch+.094*moustache,0.,1.);
   float main_hair=beard_dot(vec2(.872,.655)*q+.68*drift+vec2(.33*patch,.24*zone_noise),growth,footprint*.79);
   float fine_hair=beard_dot(vec2(1.19,.932)*q+.56*drift.yx+vec2(14.4+.26*zone_noise,.46*patch),growth,footprint*1.071);
   float resolved=1.-smoothstep(.53,1.5,footprint);
   float dots=mix(.14,1.13*main_hair+.64*fine_hair,resolved);
   float amount=clamp(.157*growth+(.149+dots*1.29)*sqrt(growth),0.,1.);
   vec3 growth_color=clamp(.339*color+.28*roots+vec3(-.031,.008,.019),vec3(.039),vec3(1.));
   color=mix(color,growth_color,density*amount);
   micro_coat.yz*=1.-.65*density*growth;
  }
 }
 return color;
}

void dermal_light(vec3 v,vec3 norm,vec3 l,vec3 radiance,float eye,vec3 micro_normal,vec4 micro_coat,vec2 transport,
                  inout vec3 diffuse_out,inout vec3 spec_out){
 float d=dot(norm,l);
 float surface=micro_coat.x;
 vec3 h=normalize(v+l);
 // A single opaque forward pass. For each band, replace hard Lambert
 // cutoff with the integral over a finite width tangent neighborhood.
 vec3 width=vec3(.238,.156,.122)+transport.x*vec3(.235,.11,.061);
 vec3 diffusion=.5*(d+sqrt(d*d+width*width));
 vec3 broad=max((d+vec3(.32,.24,.21))/vec3(1.32,1.24,1.21),vec3(0.));
 vec3 lit=mix(diffusion,broad,.61)*.904;
 vec3 old=max((d+vec3(.243,.212,.203))/vec3(1.243,1.212,1.203),vec3(0.))*.915;
 float trans=transport.x*(.054+.325*pow(max(0.,dot(v,-l)),3.))*
             (1.-smoothstep(-.86,.21,d));
 lit+=vec3(.83,.259,.117)*trans;
 diffuse_out+=mix(old,lit,surface)*radiance;
 float original=pow(max(dot(h,norm),0.),mix(37.,88.,eye))*mix(.031,.045,eye)*transport.y;
 float nh=clamp(dot(h,micro_normal),0.,1.);
 float nv=clamp(dot(v,norm),0.,1.);
 float a=1.-nh*nh;
 float side=pow(1.-nv,3.);
 float narrow=1./(1.+a*mix(34.,74.,micro_coat.w));
 float wide=1./(1.+a*6.7);
 float film=(.157*micro_coat.y*wide*wide+.334*micro_coat.z*narrow*narrow)*smoothstep(.0,.38,d);
 float sheen=.077*side*max(d+.137,0.);
 float returned=(film*(1.+.64*side)+sheen)*transport.y;
 spec_out+=radiance*mix(original,returned,surface);
}

/* Across-nail distance and axial distance from the fingertip are authored
   before bending. Surface highlights and skin folds follow every hand pose. */
vec3 digit_detail(vec3 c, vec2 chart, vec2 coverage, vec3 dye, inout vec4 coat){
 float ax=chart.x;
 float y=chart.y;
 float dorsal=smoothstep(.32,.91,coverage.x);
 float palmar=smoothstep(.35,.9,coverage.y);
 float far=1.-smoothstep(47.,60.,y);
 float t=(y-8.)/6.3;
 float u=ax*(1.03+.11*t);
 float dist=pow(pow(abs(u),3.3)+pow(abs(t),3.3),1./3.3);
 float plate=(1.-smoothstep(.81,1.035,dist))*dorsal;
 float cuticle=bell1((dist-1.102)*7.85)*dorsal;
 float line=bell1((dist-1.24)*10.2)*dorsal;
 float free_edge=1.-smoothstep(-.91,-.65,t-.13*ax*ax);
 float pale=bell2(vec2(u,t),vec2(.0,1.13),vec2(.64,.35));
 float shaft=grain(vec3(u*29.,chart.y*.25,1.9))-.5;
 vec3 nail=vec3(.842,.618,.546)*pow(max(dye,vec3(.001)),vec3(.325));
 nail+=vec3(.096,.153,.16)*free_edge+.04*shaft+.096*pale;
 nail-=vec3(.023,.068,.074)*bell1((y-8.5)/2.56);
 c=mix(c,nail,.68*plate);
 c*=1.-.148*cuticle+.054*line;
 coat.y+=.22*plate;
 coat.z+=.57*plate;
 coat.w+=.42*plate;
 float warp=y+.73*ax*ax+.169*sin(ax*4.4+y*.19);
 float a=warp-18.8;
 float b=warp-36.3;
 float folds=bell1(a*2.)+.56*bell1((a-1.93)*2.)+.32*bell1((a+1.6)*2.);
 folds+=bell1(b*1.8)+.64*bell1((b-2.4)*2.)+.36*bell1((b+2.11)*2.6);
 float width=bell1(ax*.73);
 float joint=(bell1(a/6.)+bell1(b/6.5))*width;
 c-=vec3(.023,.058,.062)*joint*far*(dorsal+.4*palmar);
 c*=1.-(.164*dorsal+.228*palmar)*folds*width*far;
 c+=.034*dorsal*width*(bell1((a+.7)*2.)+bell1((b+.8)*2.));
 return c;
}


// Matte wool training layer. The stripe boundary moves with the same rest
// chart as the torso and remains anchored under every proportion change.
vec3 practice_knit(vec3 c, vec2 chart,float dist,inout vec4 coat){
 float x=abs(chart.x)*1000.;
 float y=chart.y*1000.;
 float hem=dist*1000.;
 float side=smoothstep(9.,138.,x);
 float waist=y-961.-31.*side;
 float belt=abs(waist);
 float panel=x-84.-.172*abs(y-1080.);
 float print=1.-smoothstep(5.,25.,panel);
 vec3 jersey=mix(vec3(.067,.115,.18),vec3(.114,.206,.307),print);
 float braid=step(.05,sin(.13*y+.072*x))*.018;
 jersey+=vec3(.018,.029,.043)*bell1((x-24.)/37.);
 float inset=1.-smoothstep(1.5,3.8,abs(panel));
 jersey=mix(jersey,vec3(.268,.422,.516),inset*.77);
 float arrow=abs(y-1266.-.63*x);
 jersey+=vec3(.027,.052,.052)*bell1(arrow/14.);
 jersey+=vec3(.103,.156,.145)*bell1(arrow/1.98);
 vec3 kit=mix(vec3(.066,.091,.147),jersey,smoothstep(-1.,1.,waist));
 kit=mix(kit,vec3(.119,.193,.279),1.-smoothstep(25.,28.,belt));
 kit+=vec3(.05,.07,.086)*bell1((belt-13.)/5.);
 float cord=max(bell1((hem-12.)/2.7),bell1((belt-22.)/2.65));
 cord=max(cord,.48*bell1((hem-5.)/1.37));
 kit=mix(kit,vec3(.505,.632,.667),cord);
 float thread=grain(vec3(x*1.7,y*.95,.2))-.5;
 kit+=vec3(.061,.066,.072)*thread;
 kit+=braid*smoothstep(20.,29.,belt);
 float influence=smoothstep(-.57,.57,hem);
 coat=mix(coat,vec4(1.,.1,.003,.011),influence);
 return mix(c,kit,influence);
}

