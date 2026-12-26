"""Width-aware knee arcs and continuous load transfer for an attached skirt."""
import numpy as np
from anatomy04 import smooth,unit

def profile(q,t,occluded):
    x,y,z=q.T
    band=(z>.157)&(z<.349)
    if band.sum()<10:return None
    central=(abs(x)<.011)&(z>.06)&(z<.435)
    hem=np.min(z[central]) if central.any() else .41
    radius=np.quantile(abs(x[band]),.985)
    depth=.5*np.ptp(np.quantile(y[band],[.015,.985]))
    common=occluded and hem<.362 and depth>.079
    return (hem,radius,depth,common)

def arc(a):
    return np.clip(a,0,1)

def factor(q,knee,axis,depth,span=.09,scale=1.5,limit=.19,skirt=False):
    path=(q-knee)@axis
    width=max(span,min(limit,depth*scale))
    if skirt:
        return arc(.5+.5*path/width)
    # The five support knots have two half-width end cells.
    # Keep the angular gradient constant across the kneecap.
    return arc(.5+.4*path/width)

def joint_mix(u,shared):
    if shared:
        t=np.minimum(2*u,2.-2*u)
        return [np.maximum(0.,1.-2*u),None,t,None,np.maximum(0.,2*u-1.)]
    x=u*5-.5
    out=[]
    for k in range(5):
        dist=abs(x-k)
        w=np.where(dist<.5,.75-dist**2,.5*np.maximum(0.,1.5-dist)**2)
        if k==0:w+=.5*np.maximum(.5-x,0.)**2
        if k==4:w+=.5*np.maximum(x-3.5,0.)**2
        out.append(w)
    return out

def ramp(x,a,b):
    return smooth((x-a)/(b-a))

def folds(v,t,hem,wide):
    from anatomy04 import graph_mesh
    from scipy.sparse.csgraph import dijkstra
    x,y,z=v.T
    cells=np.flatnonzero(z<.51)
    idx=np.full(len(v),-1,'i4')
    idx[cells]=np.arange(len(cells))
    graph=graph_mesh(v[cells],idx[t[(z[t]<.51).all(1)]])
    seed=(z<.058)&(np.abs(x)>.018)&(np.abs(y)<.098)
    dist=[]
    for sign in (1,-1):
        base=idx[seed&(sign*x>0.)]
        if not len(base):return None
        d=np.ones(len(v),'f4')
        d[cells]=np.minimum(dijkstra(graph,indices=base,min_only=True,directed=True,limit=.99),1.)
        dist.append(d)
    nearest=np.minimum(*dist)
    residual=nearest-np.maximum(z-.056,0.)
    # A long detour to either sole distinguishes a hanging panel from
    # the shin directly underneath it. Avoid any discontinuity at the hem.
    shell=ramp(residual,.16,.315)*ramp(z,.504,.43)
    width=np.clip(wide*1.38,.145,.28)
    # On welded low hems the horizontal axis is insufficient to distinguish
    # the shoes from the front of the cloth. Keep anchored legs independent.
    lateral=np.clip(x/width,-1.,1.)
    broad=.5+lateral*(.81-.31*lateral**2)
    heel=ramp(dist[1]-dist[0],-.163,.163)
    direct=ramp(x,-.012,.012)
    heel=direct*(1.-ramp(nearest,.012,.07))+heel*ramp(nearest,.012,.07)
    clear=ramp(nearest,.008,.160)
    bulk=clear*ramp(z,hem-.108,hem+.069)
    bulk=np.maximum(bulk,shell)
    mix=heel*(1.-bulk)+broad*bulk
    mix=mix*(1.-ramp(z,.446,.497))+broad*ramp(z,.446,.497)
    touch=ramp(np.abs(x),.016,.0)*ramp(z,hem-.05,hem+.008)
    mix=mix*(1.-touch)+broad*touch
    # Fade the division at the centre of a panel, maintaining lateral anchor
    # on the side seams. Set the transition from measured skirt width.
    support=np.clip(wide*.722,.103,.134)
    side=np.clip(x/support,-1.,1.)
    swing=.5+side*(.69-.19*side**2)
    regain=ramp(z,hem-.16,hem+.013)*ramp(nearest,.018,.119)
    mix+=regain*(swing-mix)
    return mix,shell,nearest

def solve_lower(q,t,legs,occluded,rest,names,cols,pooled=False,core=0.):
    x,y,z=q.T
    data=profile(q,t,occluded)
    hem,wide,depth,shared=data if data is not None else (.40,.11,.05,False)
    drape=folds(q,t,hem,wide) if shared else None
    if drape is None:
        transition=ramp(z,min(.355,hem-.061),.446)
        width=.001+(.047+.047*ramp(hem,.435,.339))*transition
        positive=ramp(x,-width,width)
        shell=0.
    else:
        positive,shell,nearest=drape
        # Short skirts can be nearly as wide as an ankle-length robe.
        # Only grant the ankle an extra share if the front is low and
        # connected to the boots along the surface.
        front=(abs(x)<.086)&(abs(hem-z)<.03)&(y<core-.032)
        free=float(np.median(shell[front])) if front.any() else 0.
        low=ramp(hem,.128,.109)
        welded=low*(1.-free)
    hip=ramp(z,.556,.367 if drape is None else .392)
    # The inner seam must open with the legs. Locate the first bridge before
    # spreading influence between thighs, then ease into the waistband.
    band=(abs(x)<.009)&(z>.28)&(z<.57)
    bridge=float(np.min(z[band])) if np.any(band) else .44
    channel=.075
    width=.001+(channel-.001)*ramp(z,bridge-.058,bridge+.036)
    if shared:width=channel
    level=ramp(z,.355,.427)*ramp(z,.635,.538)
    positive+=level*.8*(ramp(x,-width,width)-positive)
    inner=ramp(abs(x),.127,.012)
    # Soften the seat into the waistband without letting opposite sides
    # pull together across the open portion of the inner thigh.
    line=z+.019*inner
    top=.613
    u=arc((top-line)/(top-.374))
    u=(.8*u+.2*smooth(u))*(1.-.23*inner**2)
    hip+=level*(u-hip)
    if pooled:hip*=ramp(y-core,.120,.056)
    total=rest*hip
    for name,amount in [('L',positive),('R',1.-positive)]:
        tag='.'+name
        thigh,knee,heel,ball=legs[name]
        mass=total*amount
        foot=ramp(z-heel[2],.049,-.016)
        toe=ramp((q-ball)@unit(ball-heel),-.021,.027)
        if drape is not None:
            foot=foot*ramp(z,.101,.058)*(1.-shell)*ramp(nearest,.084,.025)
        axis=unit(unit(knee-thigh)+unit(heel-knee))
        if drape is None:
            u=factor(q,knee,axis,depth,.085,1.57,.121)
            fields=joint_mix(u,False)
        else:
            # Limit each side to two angular supports where both legs share a
            # surface. Ends meet at a single knot, leaving room for foot or hip.
            def arc_at(upper,lower):
                t=np.clip((upper-z)/(upper-lower),0.,1.)
                return .86*t+.14*smooth(t)
            end=.063+.053*ramp(hem,.135,.22)+.046*welded
            u=.5*arc_at(.39,.222)+.5*arc_at(.222,end)
            # Under-layer legs pull the back of a free hem toward the heel.
            # The front panel drapes slack instead of entering the knee.
            fall=arc_at(.39,end)
            front_lag=.385-.092*low
            follow=front_lag+(.94-front_lag)*ramp(y-core,-.084,.106)
            draped=fall*(follow+.12*(1.-fall))
            u=u*(1.-shell)+shell*draped
            # Keep the front of a sealed hem over the shoe during a lunge.
            # Change support continuously from the mid bend through the shin
            # to the foot. The narrow leg needs less lift than a shared panel.
            toe*=ramp(nearest,.082,.024)
            foot*=1.-(.36-.225*welded)*ramp(z,.032,.057)
            tension=ramp(heel[1]-y,.018,.097)*ramp(z,.334,.052)*(.363*welded)
            ankle=(foot+(1.-foot)*tension)*(1.-shell)*ramp(z,.288,.220)
            ankle+=ramp(z,.043,.03)*(foot-ankle)
            phase=ankle-2.*(1.-u)*(1.-ankle)
            foot=np.maximum(phase,0.)
            u=arc(1.+.5*phase)
            fields=joint_mix(u,True)
        cols[names.index('toe'+tag)]=mass*toe*foot
        cols[names.index('foot'+tag)]=mass*(1.-toe)*foot
        for role,part in zip(('thigh','kneeQuarterSupport','kneeSupport','kneeThreeQuarterSupport','shin'),fields):
            if part is not None:cols[names.index(role+tag)]=mass*(1.-foot)*part
    return rest-total

def torso(z):
    # Turning should shear gradually up the ribs, with no horizontal
    # discontinuity through the middle of the back or front of the shirt.
    return ramp(z,.493,.649),ramp(z,.558,.737)
