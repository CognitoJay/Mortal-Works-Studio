    if(theme==0) {
        vec2 frame=(SCREEN_UV-console_bounds.xy)/console_bounds.zw;
        vec2 plate_uv=vec2(.5,.88)+(frame-vec2(.5,.905))*vec2(mix(.856,.99,console_width),.973);
        plate_uv.x+=(frame.y-.65)*console_look.x;
        plate_uv.y+=console_look.y;
        if(console_mode==2) {
            plate_uv=vec2(.5,.899)+(frame-vec2(.5,.836))*vec2(.737,.83);
            plate_uv+=console_look*.29;
        } else if(console_mode==0) {
            plate_uv.y+=.017;
        }
        vec2 mirror_uv=clamp(plate_uv,vec2(.001),vec2(.999));
        vec3 metal=texture(console_room,clamp(mirror_uv,vec2(.001),vec2(.999))).rgb;
        if(console_mode==2) {
            // Defocus just the room behind the face and its attached guide.
            vec2 tap=vec2(.0018,.0027);
            metal=metal*.24+.19*(texture(console_room,mirror_uv+tap).rgb+texture(console_room,mirror_uv-tap).rgb+
                texture(console_room,mirror_uv+tap*vec2(1.,-1.)).rgb+texture(console_room,mirror_uv+tap*vec2(-1.,1.)).rgb);
        }
        float rim=length((plate_uv-vec2(.5,.899))*vec2(2.63,11.38));
        float cut=abs(cos(atan((plate_uv.y-.899)*4.36,plate_uv.x-.5)*8.));
        float shine=.6+.4*sin(51.*plate_uv.x);
        metal+=vec3(.54,.286,.105)*shine*(.63*exp(-abs(rim-.925)*190.)+exp(-abs(rim-1.027)*170.)+.71*exp(-abs(rim-.967)*108.)*step(.975,cut));
        metal+=vec3(.34,.15,.048)*shine*exp(-abs(rim-.66)*160.)*float(console_mode==1);
        metal*=mix(1.,.49,smoothstep(.428,.515,abs(frame.x-.5)));
        float mist=smoothstep(.14,.85,frame.y)*(1.-smoothstep(.69,1.04,frame.y));
        metal+=vec3(.052,.055,.071)*mist;
        if(console_mode!=2) {
            vec2 spark_uv=frame*vec2(9.,8.)+vec2(.04,.141)*TIME;
            vec2 sector=floor(spark_uv);
            float seed=fract(sin(dot(sector,vec2(27.18,143.29)))*4148.);
            vec2 spark=(fract(spark_uv)-vec2(.22+seed*.6,.48+.2*sin(seed*72.+TIME)))*vec2(.98,.64);
            float ember=step(.65,seed)*(.65+.35*sin(TIME*2.9+seed*24.))*exp(-dot(spark,spark)*4560.);
            metal+=vec3(1.25,.55,.185)*ember*smoothstep(.16,.32,abs(frame.x-.5))*(1.-smoothstep(.51,.8,frame.y));
        }
        vec2 delta=(frame-vec2(.5,.905))*vec2(4.1,30.);
        float contact=exp(-dot(delta,delta));
        c=metal*(1.-.6*contact*console_ground);
        c*=1.-.065*pow(abs(frame.x-.5)*2.,2.);
    }
