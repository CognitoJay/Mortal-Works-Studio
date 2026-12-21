// Rest-space facial guide. Its coordinates are carried by the actual deformed skin.
// A curved chart is different from the raw triangle mode, which uses actual edges.
uniform int mw_guide=0;
uniform float mw_intensity=0.89;
uniform bool mw_press=false;
float mw_line(float t) {
 float w=max(fwidth(t),0.001);
 float d=abs(fract(t+0.5)-0.5)/w;
 return (1.0-smoothstep(0.14,1.08,d))*(1.0-smoothstep(.29,.65,w));
}
float mw_ring(vec2 q, vec2 sz, float count, float cut) {
 vec2 uv=q/sz;
 float radius=length(uv);
 float crown=atan(uv.y,uv.x)/6.28318530718;
 float spokes=mw_line(crown*count);
 float fill=max(mw_line(radius*2.26),spokes*smoothstep(.59,1.12,radius));
 return fill*smoothstep(cut-.15,cut+.16,radius);
}
vec4 mw_map(vec3 mm, float has_skin) {
 float x=abs(mm.x);
 float y=mm.y;
 float side=1.0;
 if (mw_guide==1) side=smoothstep(-1.8,4.6,mm.x);
 if (mw_guide==3) side=1.0-smoothstep(-4.6,1.8,mm.x);
 float edge=(1.0-smoothstep(63.,83.,x))*(1.0-smoothstep(105.,136.,y))*smoothstep(-114.,-91.,y);
 float mask=side*edge*has_skin*smoothstep(-80.,-35.,mm.z);
 vec2 e=vec2(x-32.,y-0.065*(x-32.));
 vec2 l=vec2(mm.x,y+63.0-.0035*x*x);
 vec2 n=vec2(x,y+37.);
 float me=length(e/vec2(25.,16.));
 float ml=length(l/vec2(31.,17.5));
 float eye_zone=1.-smoothstep(.89,1.23,me);
 float lip_zone=1.-smoothstep(.94,1.22,ml);
 float folded=x+3.8*exp(-dot(n/vec2(15.,26.),n/vec2(15.,26.)))*sin(x*.15)+.000046*x*x*x;
 float arch=y-3.4*sin(x*.070-.52)*exp(-abs(y-19.)*.018)-.15*x*smoothstep(33.,83.,-y);
 float weave=max(mw_line(folded/6.2),mw_line(arch/6.18));
 float mesh=mix(weave,mw_ring(e,vec2(15.,8.),24.,.88),eye_zone);
 mesh=mix(mesh,mw_ring(l,vec2(23.,9.6),22.,.32),lip_zone);
 float coast=1.-smoothstep(8.,48.,x);
 vec3 sky=mix(vec3(.00,.97,1.),vec3(.11,.73,1.),coast);
 if(mw_press) sky=vec3(1.,.83,.08);
 float glow=smoothstep(.03,.96,mesh);
 return vec4(sky,mask*mw_intensity*(.037+.963*glow));
}
