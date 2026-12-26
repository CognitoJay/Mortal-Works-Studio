"""Mechanical faces, sliding shutters, a jaw plate and a segmented voice display."""
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from face_sdk import Asset
from surface import ramp,gauss,length,unit,smooth,triangles
from solve import add,Field,find_face
from organic import SIDES
from eyes import shifts
from attachments import attach
from topology import refine
from mouth import split_crossings,jaw_support,install,carry_lining
from partition import separate_head
from export_face import target_names
from performance import SPEECH,PRESETS

def local_surface(a,fields,key,v,axes,name,xyz,tri,colour,poses,rough=.49,light=None,metal=.15,shading=None):
    xyz=np.asarray(xyz,'f8')
    part=attach(a,key,v,axes,name,xyz,tri,colour,rough,shading=shading)
    material=a.doc['materials'][a.primitive(*part)['material']]
    material['pbrMetallicRoughness']['metallicFactor']=float(metal)
    if light is not None:material['emissiveFactor']=list(light)
    ids=np.arange(len(xyz))
    for label,offset in poses.items():
        delta=np.broadcast_to(offset,xyz.shape)
        add(fields,label,part,len(xyz),ids,delta@axes)
    return part

def circle(cx,cy,z,rings):
    pts=[];tri=[];col=[];n=56
    t=np.arange(n)*(2.*np.pi/n)
    for k,(rad,dh,colour) in enumerate(rings):
        q=np.column_stack((cx+rad*np.cos(t),cy+rad*np.sin(t),np.full(n,z+dh)))
        if k:
            i=np.arange(n)+(k-1)*n;j=np.roll(i,-1)
            tri.extend(np.column_stack((i,i+n,j)))
            tri.extend(np.column_stack((j,i+n,j+n)))
        pts.extend(q);col.extend([colour]*n)
    ofs=len(pts)
    pts.append([cx,cy,z+rings[0][1]])
    col.append(rings[0][2])
    tri.extend([[ofs,i,(i+1)%n] for i in range(n)])
    return np.asarray(pts),np.asarray(tri),np.asarray(col)

def camera_lens(a,fields,key,v,axes,s,f,side,short,sign,reuse=False):
    ex,ey,wx,h,slope=f['eyes'][short]
    r=min(wx,h)*.815
    if r<1.4:r=wx*.6
    x,y=np.meshgrid(np.linspace(-r,r,23),np.linspace(-r,r,23));zone=x*x+y*y<=r*r
    depth=s.sample(ex+x[zone],ey+y[zone])
    if np.median(depth)<-40 or np.median(depth)>50:raise ValueError('A sensor is outside the measured face.')
    z=np.quantile(depth,.92)+.17
    # A stepped seat sits within the original eye bezel. The optics move as
    # rigid pieces. The two shutter edges share the same close position.
    p,t,col=circle(ex,ey,z,[(.06*r,0.,[.004,.011,.017]),(.84*r,0.,[.003,.008,.011]),
              (.89*r,.055*r,[.012,.026,.032]),(.928*r,.063*r,[.16,.23,.24]),
              (.975*r,.047*r,[.067,.104,.13]),(1.0*r,-.052*r,[.041,.06,.073])])
    if not reuse:seat=local_surface(a,fields,key,v,axes,'Bezel '+side,p,t,col,{},rough=.31,metal=.68)
    cp,t,col=circle(ex,ey,z+.071*r,[(.05*r,.017*r,[.007,.027,.033]),(.17*r,.015*r,[.004,.014,.02]),
                    (.213*r,.019*r,[.041,.62,.72]),(.292*r,.024*r,[.23,.85,.92]),
                    (.332*r,.019*r,[.024,.36,.41]),(.407*r,.012*r,[.018,.11,.14]),(.46*r,0.,[.008,.061,.078])])
    poses={name:[dx*r*.364,dy*r*.32,0.] for name,dx,dy in shifts(side)}
    if not reuse:lens=local_surface(a,fields,key,v,axes,'Optic '+side,cp,t,col,poses,rough=.22,light=[.0,.08,.105],metal=.26)
    else:z=float(np.max(depth))+.055-.079*r
    # The strip is parametrised by chord length. Boundary vertices always
    # follow the circular housing. Closing never flattens the outer bezel.
    pts=[];tri=[];col=[];shifts_all=defaultdict(list)
    cols=55;rows=5
    u=np.linspace(-.997,.997,cols)
    arc=.935*r*np.sqrt(1.-u*u)
    for sense in (1.,-1.):
        for j,t in enumerate(np.linspace(0.,1.,rows)):
            base=len(pts)
            edge=.72 if sense>0 else .84
            q=arc*sense*(edge*(1.-t)+t)
            layer=np.column_stack((ex+u*.936*r,ey+q,z+r*(.127-.03*t)+0.*q))
            pts.extend(layer)
            tint=([.022,.034,.043] if j==0 else [.077,.113,.139] if j<rows-1 else [.116,.155,.171])
            col.extend([tint]*cols)
            blink=-(q-arc*t*sense)
            one={'eyeBlink'+side:blink,
                 'eyeWide'+side:sense*arc*(1.-edge)*.89*(1.-t),
                 'eyeSquint'+side:blink*(.44 if sense<0 else .24),
                 'browDown'+side:(-.49*arc*(1.-t)*(.75-.61*sign*u) if sense>0 else q*0.),
                 'browOuterUp'+side:(.22*arc*(1.-t)*(.72+.49*sign*u) if sense>0 else q*0.),
                 'browInnerUp':(.215*arc*(1.-t)*(.72-.5*sign*u) if sense>0 else q*0.),
                 'cheekSquint'+side:(.39*arc*(1.-t) if sense<0 else q*0.)}
            for k,dy in one.items():shifts_all[k].extend(np.column_stack((q*0.,dy,q*0.)))
            if j:
                for l in range(cols-1):
                    b=base+l;a0=b-cols
                    tri.extend([(a0,a0+1,b),(a0+1,b+1,b)] if sense>0 else [(a0,b,a0+1),(a0+1,b,b+1)])
    shutter=local_surface(a,fields,key,v,axes,'Shutter '+short,pts,tri,np.asarray(col),shifts_all,metal=.43,rough=.36)
    if reuse:return dict(mode='Original optics and mechanical shutters',radius=float(r),shutters=shutter[1])
    return dict(mode='Mechanical iris and shutters',radius=float(r),bezel=seat[1],optics=lens[1],shutters=shutter[1])

def light_profile(phoneme,u):
    """Height and centre of speaking segments in fractions of aperture travel."""
    p=np.abs(u)
    def lobe(c,w):return gauss(p-c,w)
    if phoneme=='MBP':return .00*p,.0*p
    if phoneme=='AH':return .90*ramp(p,1.02,.26),.02-p*.1
    if phoneme=='AE':return .80*ramp(p,1.12,.4),.1-p*.09
    if phoneme=='EH':return .76*ramp(p,1.1,.63),.04-p*.1
    if phoneme=='EE':return .80*ramp(p,1.18,.84),.10-.41*p**2
    if phoneme=='IH':return .68*ramp(p,1.1,.56),.12-.25*p**2
    if phoneme=='OH':return .99*np.sqrt(np.clip(1.-(p/.63)**2,0.,1.)),p*0.
    if phoneme=='OO':return .96*np.sqrt(np.clip(1.-(p/.38)**2,0.,1.)),p*0.
    if phoneme=='UH':return .76*ramp(p,.78,.45),.1*p
    if phoneme=='FV':return .8*ramp(p,1.,.39)*(1.-.76*lobe(0.,.19)),-.23+.24*p
    if phoneme=='TH':return .81*lobe(0.,.23)+.18*lobe(.58,.28),.04+.27*p
    if phoneme=='L':return .84*lobe(0.,.18)+.27*lobe(.46,.25),-.18+.40*p
    if phoneme=='CH':return .79*ramp(p,.71,.39),-.23+.24*p
    if phoneme=='S':return .53*ramp(p,1.,.68),.27*np.sin(3.*u)
    if phoneme=='KG':return .76*lobe(.42,.235),.14*p-.21
    if phoneme=='R':return .85*lobe(.26,.185),.1-.23*p
    if phoneme=='TDN':return .84*lobe(0.,.27)+.26*lobe(.49,.23),-.29+.33*p
    return .32*ramp(p,.64,.17),p*.08

def spectrum(a,fields,key,v,axes,s,f,split=None):
    cx,y,r=f['mouth']
    face=s
    travel=6.26
    if split is not None:
        cx=split['cx'];r=split['width'];y=float(np.median(v[split['up'],1]))
    # Keep the display fixed to the upper mounting plate. On a solid face it
    # becomes an external voice array rather than carving an arbitrary slot.
    width=r*.89
    if split is None:
        x0=np.linspace(cx-width,cx+width,39)
        top=float(np.quantile(s.sample(x0,y),.82))
        if f.get('assembly'):top=f['assembly']['panel_z']
        plate=np.array([[cx-width-1.,y+.76,top+.24],[cx+width+1.,y+.76,top+.24],
                        [cx+width+1.,y-6.55,top+.41],[cx-width-1.,y-6.55,top+.41]])
        local_surface(a,fields,key,v,axes,'Readout',plate,[[0,3,1],[1,3,2]],[.003,.008,.012],{},metal=.42)
    count=25
    u=np.repeat(np.linspace(-1.,1.,count),4)
    a0=np.tile([-1.,1.,1.,-1.],count)
    b0=np.tile([-1.,-1.,1.,1.],count)
    x=cx+width*(u+.70*a0/(count-1))
    envelope=ramp(abs(u),1.12,.74)
    z=(s.sample(x,y-.48)-.58) if split is not None else np.full_like(u,top+.69)
    z=np.maximum(z,float(np.median(z))-2.)
    if split is None:envelope=np.ones_like(u)
    neutral=.06*envelope
    q=np.column_stack((x,y-.32+neutral*b0,z))
    triangles=[]
    for i in range(count):
        k=i*4;triangles.extend([(k,k+1,k+2),(k,k+2,k+3)])
    zero=np.zeros_like(x)
    poses={}
    def move(name,dy,dx=0.,dz=0.):poses[name]=np.column_stack((zero+dx,zero+dy,zero+dz))
    move('jawOpen',-travel*.46*envelope-.32)
    move('mouthClose',.2+.12*b0,0.,.65)
    for side,short,sign in SIDES:
        rail=ramp(sign*u,-.13,.72)
        side_fill=ramp(sign*u,-.18,.18)
        move('mouthSmile'+side,rail*3.3+side_fill*(.55*b0-.8),sign*.84*rail,1.94*side_fill)
        move('mouthFrown'+side,-rail*3.11+side_fill*(.55*b0+.41),sign*.56*rail,1.94*side_fill)
        move('mouthStretch'+side,-.37*rail,sign*1.47*rail,.32*rail)
        move('mouthPress'+side,.12*rail+.31*b0*side_fill,-sign*.43*rail,1.62*side_fill)
        move('mouthUpperUp'+side,(.28+.35*b0)*rail,0.,.21*rail)
        move('mouthLowerDown'+side,(-.42+.39*b0)*rail,0.,.16*rail)
        move('mouth'+side,-.26,sign*1.54,.19)
    move('mouthPucker',.26*b0,-width*u*.46,.48)
    move('mouthFunnel',.32*b0,-width*u*.36,.58)
    for k in SPEECH:
        h,off=light_profile(k,u)
        mass=PRESETS[k].get('jawOpen',0.)
        dy=(h*b0*.49-off)*mass*travel*envelope
        dz=np.where(h>.075,.46,-1.25) if split is not None else np.where(h>.075,0.,-.72)
        if k=='MBP':
            dz=np.full_like(u,.74 if split is not None else .10)
            dy=.11*b0
        move('voice_'+k,dy,0.,dz)
    display=local_surface(a,fields,key,v,axes,'Voice array',q,triangles,[.087,.61,.656],poses,
                          rough=.24,light=[.025,.53,.64])
    return dict(mode='Segmented voice aperture',segments=count,voice_targets=len(SPEECH),surface=display[1])

def actuator(fields,key,v,axes,split):
    x,y,z=v.T
    width=split['width'];cx=split['cx']
    lateral=(x-cx)/width
    # Constant linear throw across the front plate. Taper through a limited
    # shoulder only where the original single shell has no separate panel.
    jaw=split['jaw'].astype(float)
    moving=np.flatnonzero(jaw>0.)
    offset=ramp(jaw[moving],.015,.44)
    centre=ramp(abs(lateral[moving]),1.14,.81)
    offset=offset*(.88+.12*centre)
    delta=offset[:,None]*np.array([0.,-6.26,-.94])
    add(fields,'jawOpen',key,len(v),moving,delta@axes)
    add(fields,'jawForward',key,len(v),moving,(offset[:,None]*[0.,-.28,1.19])@axes)
    for side,short,sign in SIDES:
        add(fields,'jaw'+side,key,len(v),moving,(offset[:,None]*[sign*1.51,-.32,0.])@axes)

def retained_plate(fields,key,v,axes,s,f):
    # Conservative pose-only mode for labelled or topology-locked panels.
    mx,my,half=f['mouth']
    x,y,z=v.T
    guides=np.asarray(f['curve'])
    below=np.interp(x,guides[:,0],guides[:,1])-y
    close=ramp(s.sample(x,y)-z,12.,3.)
    jaw=ramp(below,-1.4,4.)*ramp(below,22.,12.)*ramp(abs(x-mx),half+10.,half-3.)*close
    ids=np.flatnonzero(jaw>0.)
    if len(ids):
        add(fields,'jawOpen',key,len(v),ids,(jaw[ids,None]*[0.,-2.56,-.82])@axes)
    for side,short,sign in SIDES:
        ex,ey,wx,h,m=f['eyes'][short]
        u=(x-ex)/wx;t=(y-ey)/max(h,1.5)
        r=np.hypot(u,t)
        amount=ramp(r,1.,.44)*close
        ids=np.flatnonzero(amount>0.)
        if not len(ids):continue
        add(fields,'eyeBlink'+side,key,len(v),ids,(amount[ids,None]*np.column_stack((np.zeros(len(ids)),-.76*t[ids]*h,-.73*np.ones(len(ids)))))@axes)
        for name,dx,dy in shifts(side):
            add(fields,name,key,len(v),ids,(amount[ids,None]*[dx*wx*.26,dy*h*.24,0.])@axes)

def mechanical(a,parts,s,f,out,keep,report):
    main=find_face(parts,s,f)
    v=s.frame.local(main.xyz);axes=main.local_axes(s.frame)
    ni,mi,pi,v,partition=separate_head(a,main.ni,main.mi,main.pi,v,f,out,keep)
    key=mi,pi;prim=a.primitive(mi,pi)
    tri=triangles(a,prim)
    old=target_names(a.doc['meshes'][mi])
    active=any('POSITION' in t and np.max(abs(a.array(t['POSITION'])))>1.e-9 for t in prim.get('targets',[]))
    source=dict(mesh=int(mi),primitive=int(pi),rows=len(v),node=int(ni))
    report.update(source_face=source,partition=partition,original_keys=old)
    fields=defaultdict(dict)
    eyes={}
    split=None
    if 'JawAh' in old and 'jawOpen' not in old:active=False
    if not keep and not active and f['quality'].get('strength',0.)>.18:
        try:
            v,tri,added=refine(a,key,v,tri,f,step=2.04,passes=4)
            report['refinement_rows']=added
            trial=split_crossings(v,tri,s,f)
            split=jaw_support(trial['v'],trial['tri'],f,trial)
        except ValueError as e:
            report['notes'].append(str(e))
    if split is not None:
        split['mechanical']=True
        split['meta'].update(route='Sliding jaw with a recessed voice chamber',lining_depth=5.7)
        install(a,key,split,axes)
        v=split['v']
        actuator(fields,key,v,axes,split)
        from stability import stabilize
        report['stability']=stabilize(fields,key,v,split['tri'],axes,split)
        carry_lining(fields,key,split)
        report['mouth']=split['meta']
        np.savez_compressed(out/'Lips.npz',mesh=mi,primitive=pi,upper=split['up'],lower=split['below'],
                            lining=split['lining'][1],lining_rows=split['rail_indices'],source_a=split['source_a'],
                            source_b=split['source_b'],ratio=split['ratio'])
    else:
        report['mouth']=dict(route='Voice display on a fixed plate')
        retained_plate(fields,key,v,axes,s,f)
    if not keep:
        for side,short,sign in SIDES:
            eyes[short]=camera_lens(a,fields,key,v,axes,s,f,side,short,sign)
        report['anatomy']=spectrum(a,fields,key,v,axes,s,f,split)
        report['notes'].append('Optics and a voice display were fitted to the shell. Speech drives the jaw and signal bars.')
    else:
        report['mouth']=dict(route='Original panel controls')
        for side,short,sign in SIDES:eyes[short]=dict(mode='Original surface only')
        report['notes'].append('Preserving original topology disables the voice array and shutter geometry.')
    report['eyes']=eyes
    return fields
