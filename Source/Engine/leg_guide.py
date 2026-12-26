"""Guard against a partial contour being mistaken for a whole leg."""
import numpy as np

def section(g,sign,levels,limit,minimum,maximum):
    centers=[]
    sizes=[]
    for h in levels:
        cloud=g.band(h,.007)
        cloud=cloud[(cloud[:,0]*sign>0.)&(cloud[:,0]*sign<limit)]
        if len(cloud)<16:continue
        lo,hi=np.quantile(cloud,[.018,.982],axis=0)
        span=hi-lo
        # A hem touching the centre or filling the full view is not a
        # reliable leg section. Let the occluded-limb prior handle it.
        if min(abs(lo[0]),abs(hi[0]))<.008 or max(abs(lo[0]),abs(hi[0]))>limit-.005:continue
        if not minimum<span[0]<maximum or not .025<span[1]<maximum*1.26:continue
        centers.append((lo+hi)*.5)
        sizes.append(span[:2])
    if len(centers)<3:return None
    if np.ptp(centers,axis=0)[:2].max()>.029:return None
    return np.median(centers,axis=0)[:2],np.median(sizes,axis=0)

def steer(g,sign,ankle,knee,hip):
    # Each pivot is validated independently. Do not mirror intentional
    # right/left asymmetry or infer a knee from the outline of a dress.
    shaft=section(g,sign,(.082,.091,.10,.109),.215,.019,.118)
    cap=section(g,sign,(.264,.27,.276,.282,.288),.204,.035,.152)
    if shaft is not None:
        center,span=shaft
        desired=center+[0.,.003]
        if np.any(abs(ankle[:2]-desired)>np.maximum(.008,span*.20)):
            ankle[:2]=desired
    if cap is None:return
    center,span=cap
    # Use the central transverse band consistently for knee bend. A narrow
    # fragment at the seam can otherwise win the contour nearest the prior.
    shifted=abs(knee[:2]-center)>np.maximum(.004,span*.064)
    if not np.any(shifted):return
    knee[:2]=center
    high=section(g,sign,(.343,.354,.366,.377),.188,.039,.141)
    if high is None:return
    target=high[0].copy()
    target[0]=sign*np.clip(sign*target[0]*.85,.039,.073)
    target[1]=.58*g.normalized('pelvis')[1]+.42*target[1]
    if np.linalg.norm(hip[:2]-target)>.014:hip[:2]=target
