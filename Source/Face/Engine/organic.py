"""Expression fields in face space. Control direction follows the actor, never the camera."""
import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree
from surface import length, gauss, smooth, ramp, unit, triangles
from solve import Field,add

SIDES=(('Left','L',1.),('Right','R',-1.))

def hinge(xyz,pivot,angle):
    c,s=np.cos(angle),np.sin(angle)
    q=xyz-pivot
    return np.column_stack((q[:,0]*0.,q[:,1]*(c-1.)-q[:,2]*s,q[:,1]*s+q[:,2]*(c-1.)))

def rigid_tusks(q,s,f,split):
    """Recover fused tusks by their free overhang on both sides of a muzzle."""
    mx,my,half=f['mouth']
    x,y,z=q.T
    weight=np.zeros(len(q))
    if not split or f['profile']!='monster':return weight
    u,v=np.meshgrid(np.linspace(.92,1.92,65)*half,np.linspace(6.,17.,27))
    found=[]
    for sign in (-1.,1.):
        def at(off):return s.sample(mx+sign*(u+off),my+v)
        centre=at(0.)
        prominence=np.minimum(centre-at(-half*.37),centre-at(half*.34))
        ok=(prominence>4.)&(centre>f['nose'][2]-12.)&(prominence<42.)
        if np.count_nonzero(ok)<19 or np.ptp(v[ok])<4.:continue
        peak=float(np.median(u[ok]))
        height=float(np.median(centre[ok]))
        area=ramp(sign*(x-mx),peak-.48*half,peak-.21*half)*ramp(sign*(x-mx),peak+.63*half,peak+.32*half)
        dz=ramp(z-height,-13.,-5.)
        factor=area*dz*ramp(y-my,-8.,2.4)*ramp(y-my,26.,19.)
        found.append((factor,peak,height))
    if len(found)==2:
        f.setdefault('evidence',{})['tusk_centres']=[[round(k[1],2),round(k[2],2)] for k in found]
        weight=np.maximum(found[0][0],found[1][0])
    return weight

def generate(fields,key,v,axes,s,f,split=None,skip=()):
    """The neutral surface stays fixed. Only writable local displacements are produced."""
    mx,my,half=f['mouth']
    nx,ny,nz=f['nose']
    fx=np.clip(half/14.2,.78,1.35)
    monster=f['profile']=='monster'
    ids=np.flatnonzero((abs(v[:,0]-mx)<max(53.,half*2.7))&(v[:,1]>my-53.)&(v[:,1]<40)&(v[:,2]>nz-67))
    if len(ids)<12:raise ValueError('Too few vertices around the fitted face.')
    q=v[ids];x,y,z=q.T
    rigid=rigid_tusks(q,s,f,split)
    outer=gaussian_filter(np.maximum(s.depth,-110.),1.18)
    gap=s.sample(x,y,outer)-z
    near=ramp(gap,17.,4.)*ramp(z-nz,-58.,-29.)
    support=near*ramp(abs(x-mx),max(51.,half*2.6),max(38.,half*1.7))*ramp(y-my,-49.,-35.)*ramp(y,39.,29.)
    u=x-mx
    curve=np.asarray(f['curve'])
    t=y-np.interp(x,curve[:,0],curve[:,1])
    zero=np.zeros(len(x))
    def put(name,dx=0.,dy=0.,dz=0.,delta=None):
        if name in skip:return
        if delta is None:delta=np.column_stack((zero+dx,zero+dy,zero+dz))
        if monster and not name.startswith('jaw'):
            delta=delta*(1.-rigid)[:,None]
        if length(delta).max()>22.:raise ValueError('Unstable expression on '+name)
        delta[length(delta)<.0015]=0.
        add(fields,name,key,len(v),ids,delta@axes)
    edge=gauss((abs(u)-half*.94)/fx,6.5)*gauss(t,7.3)*support
    lip=gauss(u,half*.92)*gauss(t,7.1)*support
    inner=gauss(u,half*.64)*gauss(t,5.6)*support
    mid=gauss(u,half*.90)*gauss(t,10.2)*support
    cheek=gauss(abs(u)-23.*fx,10.6)*gauss(t-12.,11.7)*ramp(y,0.,-11.)*support
    pivot=np.array([0.,-12.,np.clip(nz-57.,-51.,-23.)])
    if split:
        jaw=split['jaw'][ids].astype(float)
        jaw*=ramp(z-nz,-57.,-38.)
        if monster:jaw=jaw+(1.-jaw)*rigid*.78
    else:
        jaw=ramp(t,3.7,-7.7)*support*gauss(u,24.*fx)
    jaw_open=hinge(q,pivot,.175 if split else .087)
    # Condyle translation offsets part of the hinge retraction as the jaw opens.
    jaw_open[:,2]+=2.9 if split else 1.2
    jaw_open*=jaw[:,None]
    if split and 'jaw_motion' in split:jaw_open=split['jaw_motion'][ids].copy()
    cleanup=None
    if split and not monster and not split.get('authored'):
        # A sculpted upper lip can tuck into a deep central notch. The open
        # lower lip should form an arc instead of retaining a second copy of
        # that notch. Estimate local curvature on the paired, resting rim.
        from scipy.ndimage import gaussian_filter1d
        cx=split['cx'];width=split['width']
        contour=v[split['below']]
        order=contour[:,0].argsort()
        stations=np.linspace(cx-width,cx+width,129)
        arc=np.interp(stations,contour[order,0],contour[order,1])
        lowpass=gaussian_filter1d(arc,15.,mode='nearest')
        bend=lowpass-gaussian_filter1d(arc,2.65,mode='nearest')
        taper=ramp(abs(x-cx)/width,.86,.42)*gauss(y-np.interp(x,stations,lowpass),4.5)*ramp(gap,12.,4.)
        cleanup=np.clip(np.interp(x,stations,bend),-.82,.82)*taper
        jaw_open[:,1]+=cleanup*split['lip_side'][ids]*.97
    if split and 'incisors' in split and not split.get('authored'):
        # A legacy inner lip can fold back up into the mouth from below.
        # Move only the deep, mandibular wall with the floor of the mouth.
        rail=v[split['below']]
        order=rail[:,0].argsort()
        height=y-np.interp(x,rail[order,0],rail[order,1])
        behind=np.interp(x,rail[order,0],rail[order,2])-z
        inward=ramp(behind,1.2,4.6)*ramp(gap,4.,6.1)
        wall=inward*ramp(jaw,.53,.84)*ramp(height,-1.8,.55)*ramp(height,9.,5.)
        wall*=ramp(abs(x-split['cx'])/split['width'],.90,.51)
        jaw_open[:,1]-=wall*np.maximum(0.,height+2.36)
        jaw_open[:,2]-=wall*2.1
    # Lip seals must close against the moving lower jaw. The independent
    # close coefficient is a gentle press when driven without jaw opening.
    put('jawOpen',delta=jaw_open)
    jaw_region=np.maximum(jaw,.46*mid)
    put('jawForward',dz=3.65*jaw_region,dy=-.48*jaw_region)
    put('mouthClose',dx=-.029*u*lip,dy=-.27*t*lip,dz=1.28*lip)
    lifted=gauss(u,.52*half)*gauss(t,5.2)*support
    taper=gauss(u,half*1.18)*gauss(t,9.8)*support
    put('mouthFunnel',dx=-.36*u*taper,dy=.83*lifted-.09*t*inner,dz=4.03*lip+1.17*edge)
    put('mouthPucker',dx=-.32*u*taper,dy=-.07*t*lip,dz=4.52*gauss(u,half*.88)*gauss(t,7.8)*support)
    if split:
        # Round the actual opening about its own midline. Merely pinching a
        # smile from both sides gives a triangular aperture in profile.
        cx=split['cx'];width=split['width']
        rail=v[split['up']]
        order=rail[:,0].argsort()
        # A traced lip is a polyline on the skin and can double back
        # under a fold. Use its low-frequency arc to guide the tissue.
        # Interpolating individual edges can imprint a crease on the chin.
        from scipy.ndimage import gaussian_filter1d
        stations=np.linspace(cx-width,cx+width,129)
        arc=np.interp(stations,rail[order,0],rail[order,1])
        seam=np.interp(x,stations,gaussian_filter1d(arc,6.5,mode='nearest'))
        yc=np.median(rail[:,1])
        station=abs(x-cx)/width
        lower=split['lip_side'][ids]
        influence=ramp(station,2.20,.85)*gauss(y-seam,8.35)*ramp(gap,20.,6.)
        for name,compress,aperture,shift,dose,extension,span in [
            ('lipsRound',.358,9.31,-3.84,.81,4.14,.86),('lipsWhistle',.408,5.83,-3.41,.51,4.72,.66)]:
            if monster:
                compress*=.81
                aperture*=.91
                extension*=.81
                shift-=.91
                influence=ramp(station,1.71,.78)*gauss(y-seam,5.35)*ramp(gap,20.,6.)
            if not monster:
                # The narrow /u/ closes a larger portion of the lip line.
                # Keep more volume on the outer roll than the inner seal.
                if name=='lipsWhistle':
                    span=.59
                    compress=.456
                    if 'incisors' not in split:shift-=.41
                else:
                    span=.839
                    compress=.369
            # Leave a real closed corner beyond the aperture. The stop
            # smooths the vertical derivative where the two rails meet.
            cap=np.clip(1.-(stations-cx)**2/(span*width)**2,0.,1.)**.56
            radial=np.interp(station,abs(stations[64:]-cx)/width,gaussian_filter1d(cap,4.7)[64:])
            radial*=ramp(station,1.,.81)
            if not monster:
                bell=gaussian_filter1d(cap,19.)
                broad=np.interp(station,abs(stations[64:]-cx)/width,bell[64:]/bell[64])
                outer=smooth(abs(y-seam)/3.75)
                radial+=(broad-radial)*outer*.88
                compress=compress*(1.-.26*outer)+.033*gauss(station,.58)
            center=(yc-seam)*.59+shift
            rise=center+(.5-lower)*aperture*radial
            delta=jaw_open*dose
            dx=-compress*(x-cx)*influence
            dy=(rise-delta[:,1])*influence
            if cleanup is not None:
                dy+=.57*cleanup
                if name=='lipsWhistle' and 'incisors' in split:
                    # Estimate actual incisal exposure on a projecting upper
                    # row. The /u/ opening clears the teeth lower than /o/.
                    teeth=split['incisors']
                    front=teeth[abs(teeth[:,0]-cx)<width*.29]
                    if len(front):
                        depth=np.clip(yc-front[:,1].min()-.33,0.,1.5)
                        dy-=depth*influence*gauss(station,.78)
            dz=(extension*(.55+.45*gauss(station,.58))-.59*delta[:,2])*influence
            put(name,dx=dx,dy=dy,dz=dz)
    put('cheekPuff',dx=np.tanh(u/7.)*3.56*cheek,dy=.47*cheek,dz=4.95*cheek)
    high=gauss(t-3.1,3.8)*gauss(u,half*.88)*support
    low=gauss(t+3.6,4.2)*gauss(u,half*.90)*support
    put('mouthRollUpper',dy=-.18*t*high,dz=-2.63*high)
    put('mouthRollLower',dy=-.22*t*low,dz=-2.69*low)
    put('mouthShrugUpper',dy=2.25*high+.66*lip,dz=1.95*high)
    put('mouthShrugLower',dy=2.83*low+.91*lip,dz=1.91*low)
    brow_inner=gauss(x-nx,10.3)*gauss(y-11.,7.3)*ramp(y,2.,9.)*support
    put('browInnerUp',dx=-.53*np.tanh((x-nx)/6.)*brow_inner,dy=4.96*brow_inner,dz=.45*brow_inner)
    for side,short,sign in SIDES:
        portion=ramp(sign*u,-1.18,6.7)
        side_lip=ramp(sign*u,-4.,7.)
        ex,ey,w,h,slope=f['eyes'][short]
        bx=x-ex;by=y-ey-slope*bx
        lift=edge*portion
        swell=cheek*portion
        pull=fx*lift
        put('jaw'+side,dx=sign*3.29*jaw_region,dy=-.61*jaw_region,dz=.39*np.tanh(sign*u/19.)*jaw_region)
        put('mouth'+side,dx=sign*(4.16*mid+.74*edge),dy=.66*np.tanh(sign*u/12.)*lip,dz=-.67*lip)
        arc=gauss((u-sign*half*1.03)/fx,8.35)*gauss(t-1.,9.4)*support
        upper_arc=gauss(u,half*.86)*gauss(t-3.,4.9)*side_lip*support
        put('mouthSmile'+side,dx=sign*(2.3*fx*arc+.61*swell),dy=4.43*arc+1.86*swell+.69*upper_arc,dz=-1.51*arc+1.87*swell)
        put('mouthFrown'+side,dx=sign*.62*pull,dy=-3.86*arc-.64*swell,dz=.53*arc)
        dimple=gauss(sign*u-half*1.18,4.84)*gauss(t-1.,4.85)*support*portion
        put('mouthDimple'+side,dx=sign*1.12*lift,dy=.67*lift,dz=-2.36*dimple)
        stretch=gauss(sign*u-half*.87,8.4)*gauss(t,6.43)*support*portion
        put('mouthStretch'+side,dx=sign*4.12*stretch,dy=.19*stretch,dz=-.87*stretch)
        press=lip*side_lip
        put('mouthPress'+side,dx=sign*.39*press,dy=-.29*t*press,dz=-1.62*press)
        # Use a common boundary constraint when the lips are actually connected.
        opened=np.clip(jaw+smooth(-t/4.9),0.,1.)
        lower=low*side_lip*(.39+.61*opened)
        upper=high*side_lip*(1.-.71*opened)
        put('mouthLowerDown'+side,dy=-3.59*lower,dz=.89*lower)
        put('mouthUpperUp'+side,dy=3.46*upper,dz=1.34*upper)
        wrink=gauss(sign*(x-nx)-7.2,5.8)*gauss(y-ny+.8,6.76)*support*side_lip
        sneer=gauss(sign*u-8.4,6.27)*gauss(t-6.,6.21)*support*side_lip
        put('noseSneer'+side,dx=.95*sign*wrink,dy=2.18*wrink+2.37*sneer,dz=1.09*wrink+.91*sneer)
        orbital=ramp(sign*(x-nx),-.9,6.)*support
        brow=gauss(bx-4.*sign,10.5)*gauss(by-11.3,6.7)*ramp(by,2.1,8.5)*orbital
        crease=gauss(bx+6.3*sign,9.4)*gauss(by-10.6,6.6)*ramp(by,2.9,8.4)*orbital
        put('browOuterUp'+side,dx=.81*sign*brow,dy=4.28*brow,dz=.62*brow)
        put('browDown'+side,dx=-1.36*sign*crease,dy=-3.46*crease,dz=1.28*crease)
        bag=gauss(bx,9.4)*gauss(by+5.3,4.24)*ramp(by,1.4,-3.)*orbital
        put('eyeSquint'+side,dy=2.14*bag,dz=.97*bag)
        cheek_lift=gauss(bx-3.4*sign,11.87)*gauss(by+11.1,6.58)*ramp(by,-1.,-8.)*orbital
        put('cheekSquint'+side,dx=.58*sign*cheek_lift,dy=2.92*cheek_lift,dz=1.65*cheek_lift)
        opened=gauss(bx,8.4)*gauss(by-3.15,5.46)*ramp(by,-1.1,2.6)*orbital
        put('eyeWide'+side,dy=1.85*opened-.58*bag,dz=.60*opened-.24*bag)
    return pivot
