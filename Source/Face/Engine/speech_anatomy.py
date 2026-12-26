"""Inset oral geometry and lip-to-incisor and tongue controls for closed human faces.

The dental arch is in the face frame. Teeth are translated with the mandible as
a group, never warped by an upper-lip, smile or pucker field.
"""
import numpy as np
from surface import unit, length, gauss, ramp, smooth
from solve import add
from organic import hinge
from attachments import attach

def bridge(faces,a,b,reverse=False):
    n=len(a)
    for i in range(n):
        j=(i+1)%n
        t=[(a[i],a[j],b[i]),(a[j],b[j],b[i])]
        faces.extend([q[::-1] if reverse else q for q in t])

def arch_data(v,split):
    rail=v[split['up']]
    cx=float(split['cx']);half=float(split['width'])
    cen=rail[abs(rail[:,0]-cx)<half*.44]
    if not len(cen):cen=rail
    y0=float(np.median(cen[:,1]))
    z0=float(np.median(cen[:,2]))
    scale=float(np.clip(half/12.5,.77,1.28))
    # The arch curves away from the labial surface, including at the canines.
    radius=20.4*scale
    x=rail[:,0]-cx
    fit=rail[:,2]+radius*(1.-np.sqrt(np.maximum(.14,1.-(x/radius)**2)))
    front=min(z0-3.55*scale,float(np.quantile(fit,.29))-3.20*scale)
    if z0-front>4.53*scale:
        # A wide mouth may wrap sharply around the cheek. A flat arch fit to
        # both corners puts the incisors too far back for a rolled-in F or V.
        # Fit the radius to the lateral returns without moving the central
        # edge forward through either lip.
        for r in np.linspace(radius,15.7*scale,24)[1:]:
            curve=rail[:,2]+r*(1.-np.sqrt(np.maximum(.09,1.-(x/r)**2)))
            edge=min(z0-3.55*scale,float(np.quantile(curve,.29))-3.20*scale)
            if edge>front:radius,front=r,edge
            if z0-front<4.32*scale:break
    return np.array([cx,y0,front]),scale,radius

def teeth_and_tongue(a,fields,key,v,axes,split,f,pivot,has_upper=False):
    base,scale,r=arch_data(v,split)
    cx,cy,cz=base
    vertices=[];faces=[];colors=[]
    def vertex(point,col):
        vertices.append(point);colors.append(col)
        return len(vertices)-1
    def crown(upper,index,sign,arc,width,height):
        # A tapered rounded trapezoid with a softened incisal edge. Unequal
        # crowns and a shallow canine point break up the silhouette.
        angle=sign*arc/r
        arch=np.array([np.sin(angle),0.,np.cos(angle)])
        horizontal=np.array([np.cos(angle),0.,-np.sin(angle)])
        d=1. if upper else -1.
        off=[.0,.27,-.09,.25][index]
        edge=base+arch*r-[0.,0.,r]-(.96+.33*index)*scale*arch
        edge[1]+=(-1.46 if upper else -1.83)*scale+d*off*scale
        if not upper:edge-=2.95*scale*arch
        # Ambient occlusion survives unshadowed preview and game lighting.
        # The recess behind each cheek is darker than the middle of the arch.
        shade=(.61 if upper else .36)*[1.,.82,.52,.275][index]
        previous=None
        for t,w,depth,z0 in [(-.02,.03,.06,.12),(.0,.78,.36,.15),(.065,.98,.68,.08),(.37,1.,1.,0.),
                         (.74,.91,1.13,-.14),(.96,.76,1.04,-.28),(1.,.04,.03,-.3)]:
            ring=[]
            for theta in np.arange(16)*np.pi/8:
                ax=np.cos(theta);az=np.sin(theta)
                sx=np.sign(ax)*abs(ax)**.58
                sz=np.sign(az)*abs(az)**.61
                dx=sx*.5*width*w
                z=(z0+sz*depth*.88)*scale-.045*dx*dx
                dy=t*height+(.63*(abs(sx)**1.22) if index==2 else .115*sx**2)*scale*(1.-t)
                point=edge+horizontal*dx+arch*z
                point[1]+=d*dy
                rim=(.39+.61*max(0.,sz)**.86)*(.94-.38*abs(sx)**5)
                value=(.95-.71*t)*(1.-.31*np.exp(-((t+.011)/.048)**2))
                tint=shade*rim*value
                ring.append(vertex(point,np.array([.878,.794,.682])*tint))
            if previous is not None:bridge(faces,previous,ring,upper)
            else:
                for k in range(1,len(ring)-1):
                    tri=(ring[0],ring[k],ring[k+1])
                    faces.append(tri if upper else tri[::-1])
            previous=ring
        for k in range(1,len(previous)-1):
            tri=(previous[0],previous[k],previous[k+1])
            faces.append(tri[::-1] if upper else tri)
    for upper in (True,False):
        if upper and has_upper:continue
        widths=[4.53,3.66,3.97,3.86] if upper else [3.07,3.22,3.72,3.87]
        if not upper:lower_start=len(vertices)
        for sign in (1.,-1.):
            arc=.026*scale
            for i,wide in enumerate(widths):
                width=wide*scale
                crown(upper,i,sign,arc+.5*width,width,scale*(5.49-.22*i if upper else 4.38-.09*i))
                arc+=width+.051*scale
    tongue_start=len(vertices)
    previous=None
    for u in np.linspace(0.,1.,19):
        ring=[]
        for theta in np.arange(28)*np.pi/14:
            sx=np.cos(theta);sy=np.sin(theta)
            fade=np.clip((1.-u)/.48,0.,1.)
            width=(6.4+1.2*u)*np.sqrt(max(.001,1.-(1.-fade)**2))
            amp=(1.1+.57*fade)*np.sqrt(max(.001,1.-(1.-fade)**2))
            height=amp*(sy-.105*np.exp(-(sx/.32)**2)*max(0.,sy))
            # A broad darker underside continues toward the mandibular floor.
            height+=min(0.,sy)*amp*(.65+.93*(1.-u))
            # The thin blade folds under the upper incisors. Preserve a
            # rounded dorsum behind the lower teeth.
            blade=smooth((u-.51)/.37)
            height+=.36*blade*(amp*.82-height)
            p=base+np.array([sx*width,-2.55+height-.82*(1.-u)**2,-13.6+10.4*u])*scale
            back=.15+.67*smooth((u-.36)/.65)
            midline=.17*np.exp(-(sx/.154)**2)*smooth((1.-u)/.22)
            edge=.25+.75*(1.-abs(sx)**2.2)
            tip=smooth((u-.75)/.25)
            fill=(.61+.39*sy)*(1.-tip)+(.91+.09*sy)*tip
            c=np.array([.366,.071,.088])*back*(edge+.39*tip*(1.-edge))*(1.-midline)*fill
            ring.append(vertex(p,c))
        if previous is not None:bridge(faces,previous,ring)
        previous=ring
    for i in range(1,len(previous)-1):faces.append((previous[0],previous[i],previous[i+1]))
    xyz=np.array(vertices)
    if not has_upper:split['incisors']=xyz[:lower_start]
    # A common head bind avoids shearing the teeth under body animation.
    anchor=split['up'][np.argmin(abs(v[split['up'],0]-cx))]
    ids=np.arange(lower_start,len(xyz))
    move=hinge(xyz[ids],pivot,.175)
    move[:,2]+=2.9
    tongue=np.arange(tongue_start,len(xyz))
    q=xyz[tongue]
    u=np.clip(((q[:,2]-cz)/scale+14.)/10.2,0.,1.)
    edge=smooth(u)
    move[tongue_start-lower_start:]*=(.78-.27*edge[:,None])
    custom=bool(split.get('supply'))
    if custom:motions={}
    else:
        posed_xyz=xyz
        if 'rest_dose' in split:
            posed_xyz=xyz.copy()
            posed_xyz[ids]+=move*split['rest_dose']
        mouth=attach(a,key,split.get('source_view',v),axes,'Dental arch and tongue',posed_xyz,faces,np.asarray(colors),.67,
                     inherit=np.full(len(xyz),anchor,'i4'))
    def bind(name,i,d):
        if custom:
            if name not in motions:motions[name]=np.zeros_like(xyz)
            motions[name][i]+=d
        else:add(fields,name,mouth,len(xyz),i,d@axes,combine=True)
    bind('jawOpen',ids,move)
    if not custom and 'rest_dose' in split:
        for name in ('jawOpen','mouthRest','mouthClose'):bind(name,ids,-move*split['rest_dose'])
    # The lower incisal edge should sit under the lip in both rounded vowels.
    # Follow the open hinge a little farther when the lips project forward.
    crowns=ids[ids<tongue_start]
    lower=move[:len(crowns)]
    central=abs(xyz[crowns,0]-cx)<scale*5.4
    rim=split['below']
    contact=abs(v[rim,0]-cx)<split['width']*.48
    adjustment={}
    for name,token,dose in [('lipsWhistle','OO',.51),('lipsRound','OH',.81)]:
        angle=0.
        if key in fields.get(name,{}) and contact.any() and central.any():
            boundary=posed(fields,key,v,axes,rim[contact],token)
            floor=np.quantile(boundary[:,1],.12)-.62*scale
            leading=xyz[crowns[central],1]+dose*lower[central,1]
            need=(leading-floor)/np.maximum(2.,-lower[central,1])
            angle=float(np.clip(need.max(),0.,.84))
        adjustment[token]=angle
        bind(name,crowns,lower*angle)
    # Lip rounding retracts the front of the tongue. Keep the dorsum high
    # toward the back, with the tip on the floor behind the lower incisors.
    for name,factor in [('lipsWhistle',1.),('lipsRound',.92)]:
        back=np.column_stack((0*u,(1.3*np.sin(np.pi*u)-3.28*edge)*scale,-4.16*edge*scale))
        bind(name,tongue,back*factor)
    for name,d in [('jawForward',[0.,-.48,3.65]),('jawLeft',[3.29,-.61,0.]),('jawRight',[-3.29,-.61,0.])]:
        bind(name,ids,np.broadcast_to(d,(len(ids),3)))
    reach=np.column_stack((-.30*(q[:,0]-cx)*edge,-.25*edge*scale,14.83*u**1.65*scale))
    lift=np.column_stack((-.23*(q[:,0]-cx)*edge,4.5*u**2*scale,.68*edge*scale))
    # A deep dental arch or unusually full lips can hide the tongue in
    # running speech. Measure reach against the displaced lips, not a
    # constant added to the incisor depth. Keep the base of the tongue fixed.
    tip_adjustment=0.
    center=abs(v[split['up'],0]-cx)<max(3.,.29*split['width'])
    if center.any():
        high=posed(fields,key,v,axes,split['up'][center],'TH')
        low=posed(fields,key,v,axes,split['below'][center],'TH')
        at_lips=.5*(np.median(high[:,2])+np.median(low[:,2]))
        probe=q+move[tongue_start-lower_start:]*.52+reach*.68+lift*.28
        tip_adjustment=float(np.clip(at_lips+1.57*scale-probe[:,2].max(),-4.22*scale,2.84*scale))
        reach[:,2]+=tip_adjustment*u**1.65/.68
    # Narrow the extension vertically as it clears the dental arch.
    # Keep all rings ordered even at the full tongue-out control.
    top=q[:,1].reshape(-1,28).max(axis=1).repeat(28)
    reach[:,1]+=.58*(top-q[:,1])*smooth((u-.50)/.41)
    if 'incisors' in split:
        # Register the top of the protruding tongue to the central edge in TH.
        # Match the active speech pose even on a recessed authored arch.
        teeth=split['incisors']
        central=teeth[np.abs(teeth[:,0]-cx)<4.8]
        probe=q+move[tongue_start-lower_start:]*.52+reach*.68+lift*.28
        tip=probe[probe[:,2]>probe[:,2].max()-3.1]
        if len(central) and len(tip):
            y_target=central[:,1].min()-.17
            reach[:,1]+=np.clip(y_target-tip[:,1].max(),-1.7,1.8)*edge/.68
    # Give the blade room just behind the lip. Move the lower arch as a
    # rigid unit, letting the broad base of the tongue pass over the edge.
    bind('tongueOut',crowns,lower*.22)
    bind('tongueOut',tongue,reach)
    bind('tongueTipUp',tongue,lift)
    bind('tongueBack',tongue,np.column_stack((0*u,2.4*np.sin(np.pi*u)*scale,-1.21*edge*scale)))
    for side,sign in [('Left',1.),('Right',-1.)]:
        bind('tongue'+side,tongue,np.column_stack((sign*3.34*edge*scale,0*u,0*u)))
    if custom:
        from oral_parts import attach_subset
        segments=attach_subset(a,fields,key,v,axes,split,xyz,faces,colors,anchor,lower_start,tongue_start,pivot,scale,adjustment,motions)
        return dict(**segments,incisor_frame=base.tolist(),scale=scale,rounded_jaw=adjustment,reach_correction=tip_adjustment)
    return dict(mesh=mouth[0],primitive=mouth[1],incisor_frame=base.tolist(),scale=scale,rounded_jaw=adjustment,reach_correction=tip_adjustment,
                generated_teeth=8 if has_upper else 16,tongue_rows=len(tongue),lower_start=lower_start,tongue_start=tongue_start)

def labiodental(fields,key,v,axes,split,f,dental=None):
    # Neutral FF and VV shape. The lower vermilion rolls inward while the
    # upper lip lifts enough to expose the incisal edge.
    mx,my,w=f['mouth']
    ids=np.flatnonzero((abs(v[:,0]-mx)<1.7*w)&(abs(v[:,1]-my)<16.)&(v[:,2]>f['nose'][2]-34))
    x,y,z=v[ids].T
    trace=np.asarray(f['curve'])
    t=y-np.interp(x,trace[:,0],trace[:,1])
    lower=split['jaw'][ids] if split else ramp(t,1.8,-2.7)
    lead=gauss(x-mx,w*.62)*gauss(t,5.6)*ramp(abs(t),15.,9.)*ramp(abs(x-mx)/w,1.62,1.06)
    front=gauss(x-mx,w*.72)*gauss(t-2.,5.3)*ramp(abs(t),15.,9.)*ramp(abs(x-mx)/w,1.62,1.06)
    dz=-1.71*lead*lower+.51*front*(1.-lower)
    dy=1.93*front*(1.-lower)-.21*t*lead*lower+.39*lead*lower
    add(fields,'lipBite',key,len(v),ids,np.column_stack((.039*(x-mx)*lead,dy,dz))@axes)
    if split is not None and 'incisors' in split:
        contact(fields,key,v,axes,split,ids,dental)

def posed(fields,key,v,axes,ids,token):
    from performance import PRESETS,composed
    q=v[ids].copy()
    inv=np.linalg.inv(axes)
    for name,w in composed(PRESETS[token]).items():
        d=fields.get(name,{}).get(key)
        if w and hasattr(d,'at'):q+=w*(d.at(ids)@inv)
    return q

def contact(fields,key,v,axes,split,ids,dental):
    """Anatomy-specific lower lip contact for labiodental consonants.

    Work on the separated lower rail. A regularized low-order profile avoids
    transferring the small spaces between teeth to the soft lip edge.
    """
    cx=split['cx'];width=split['width']
    teeth=split['incisors']
    central=teeth[np.abs(teeth[:,0]-cx)<max(5.1,.48*width)]
    if len(central)<6:return
    bottom=central[:,1].min()
    enamel=central[central[:,1]<bottom+.55]
    if len(enamel)<3:return
    lo=split['below']
    actual=posed(fields,key,v,axes,lo,'FV')
    u=actual[:,0]-cx
    active=abs(u)<width*.63
    if active.sum()<4:return
    aim=np.array([bottom-.10,np.percentile(enamel[:,2],92.)+.22])
    goal=np.tile(aim,(len(u),1))
    # In side view the outside of the arch recedes from the incisors.
    goal[:,1]-=u*u/(2.*max(17.,width*1.7))
    goal[:,0]+=np.clip(abs(u)/width-.25,0.,.46)*.44
    delta=goal-actual[:,1:]
    # Avoid an abrupt stationary section at the corners.
    X=np.array([np.ones_like(u),u/width,(u/width)**2]).T
    coeff=np.linalg.solve(X[active].T@X[active]+np.diag([.02,.087,.14]),X[active].T@delta[active])
    if split.get('preserve_surface'):
        # Retain the lower lip's actual resting curve when it wraps around
        # the enamel. Fit the central contact before the wider shoulders.
        inner=abs(u)<width*.31
        if inner.sum()>=3:
            residual=np.median(delta[inner]-X[inner]@coeff,axis=0)
            coeff[0]+=np.clip(residual+np.array([.14,.05]),-.6,.6)
    q=v[ids]
    x=q[:,0]-cx
    order=v[lo,0].argsort()
    y0=np.interp(q[:,0],v[lo[order],0],v[lo[order],1])
    z0=np.interp(q[:,0],v[lo[order],0],v[lo[order],2])
    profile=coeff[0]+np.outer(x/width,coeff[1])+np.outer((x/width)**2,coeff[2])
    profile=np.clip(profile,[-2.4,-4.8],[2.05,1.45])
    side=split['lip_side'][ids].astype(float)
    w=ramp(abs(x)/width,1.08,.31)*ramp(abs(q[:,1]-y0),12.,.23)*ramp(abs(q[:,2]-z0),8.,1.7)
    w*=ramp(side,.08,.93)
    offset=np.column_stack((x*0.,profile*w[:,None]))
    add(fields,'lipBite',key,len(v),ids,offset@axes,combine=True)
    soft=abs(u)<.31*width
    if dental is not None and soft.any():
        final=posed(fields,key,v,axes,lo,'FV')
        dental['contact']=dict(kind='Lower lip to central incisors',
            before=float(np.median(length(delta[soft]))),after=float(np.median(length(final[soft,1:]-goal[soft]))))

def seal(fields,key,v,axes,split):
    """Eliminate any residual rail separation in the composed MBP pose."""
    upper=split['up'];lower=split['below']
    difference=posed(fields,key,v,axes,upper,'MBP')-posed(fields,key,v,axes,lower,'MBP')
    before=float(np.max(length(difference)))
    movable=lower!=upper
    if 'mouthClose' in fields and before>1.e-7 and before<.36 and movable.any():
        rows,first=np.unique(lower[movable],return_index=True)
        correction=difference[movable][first]
        if split.get('preserve_surface'):
            correction*=.5
            top=upper[movable][first]
            order=np.argsort(top)
            add(fields,'mouthClose',key,len(v),top[order],-correction[order]@axes,combine=True)
        add(fields,'mouthClose',key,len(v),rows,correction@axes,combine=True)
    final=posed(fields,key,v,axes,upper,'MBP')-posed(fields,key,v,axes,lower,'MBP')
    return dict(before=before,after=float(np.max(length(final))))
