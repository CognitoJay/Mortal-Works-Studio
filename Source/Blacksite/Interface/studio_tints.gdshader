shader_type canvas_item;
// Translate Studio's hard-coded swatches at the point where the UI is drawn.
// Sampling stays untouched, so a blue costume, project photo or video is safe.
bool match_stock(vec3 a,vec3 b){return distance(a,b/255.)<.003;}
varying float emboss;
void vertex(){
    emboss=0.;
    if(match_stock(COLOR.rgb,vec3(229.,107.,173.)) && abs(COLOR.a-.914)<.006)emboss=1.;
    else if(match_stock(COLOR.rgb,vec3(100.,207.,181.)) && abs(COLOR.a-.937)<.006)emboss=2.;
    else if(match_stock(COLOR.rgb,vec3(215.,160.,211.)) && abs(COLOR.a-.918)<.006)emboss=3.;
    vec3 c=COLOR.rgb;
    if(match_stock(c,vec3(244,248,255)) || match_stock(c,vec3(224,233,237)) || match_stock(c,vec3(158,223,249)) || match_stock(c,vec3(146,169,189))){
        COLOR.rgb=vec3(.941,.123,.165);
    }else if(match_stock(c,vec3(93,233,255)) || match_stock(c,vec3(101,217,238))){
        COLOR.rgb=vec3(1.,.16,.15);
    }else if(match_stock(c,vec3(52,72,90))){
        COLOR.rgb=vec3(.34,.33,.34);
    }else if(match_stock(c,vec3(11,21,33)) || match_stock(c,vec3(9,19,30)) || match_stock(c,vec3(7,17,27))){
        COLOR.rgb=vec3(.06,.06,.065);
    }else if(COLOR.a<.98 && c.b<.19 && c.b>c.r*1.24 && c.b>c.g*1.16){
        COLOR.rgb=vec3(.012,.012,.014);
    }
}

// Re-ink the small monochrome pictograms when a key switches state.
// Photographs, text, flat controls and the 3D canvas pass through unchanged.
void fragment(){
    if(emboss>.5){
        vec3 value=texture(TEXTURE,UV).rgb;
        if(emboss<1.5){
            COLOR=vec4(.023,.019,.02,smoothstep(.23,.69,max(value.r,max(value.g,value.b))));
        }else if(emboss<2.5){
            COLOR=vec4(.87,.85,.82,1.-smoothstep(.13,.56,value.r));
        }else{
            COLOR=vec4(.87,.85,.82,smoothstep(.42,.91,value.r));
        }
    }
}
