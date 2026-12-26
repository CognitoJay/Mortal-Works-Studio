"""Local frontal RGB-D landmark measurement for an upright, single humanoid.
Locator units are thousandths of stature: x screen-right, y up, z facing the viewer.
"""
import numpy as np
from pathlib import Path
from scipy.ndimage import gaussian_filter,gaussian_filter1d,maximum_filter,minimum_filter
from scipy.signal import find_peaks
from PIL import Image,ImageDraw
from raster import extract,bounds,render
from face_sdk import write_json
from motion import BASIS
SCALE=4; TOP=1010; W=720;H=800

def project(a):
    parts=extract(a)
    lo,hi=bounds(parts)
    h=hi[2]-lo[2]
    if h<1e-7 or hi[0]-lo[0]>1.4*h:raise ValueError('Expected one upright full-height character.')
    anchor=np.array([.5*(hi[0]+lo[0]),0.,lo[2]])
    u=h/1000
    center=anchor+np.array([0.,0.,TOP-H/(2*SCALE)])*u
    rgb,z=render(parts,center,H/SCALE*u,(W,H),depth=True)
    z=z/SCALE
    return dict(rgb=rgb,depth=z,anchor=anchor,unit=u)

def pixel(x,y):return (np.asarray(x)*SCALE+.5*W,(TOP-np.asarray(y))*SCALE)
def world(u,v):return ((np.asarray(u)-.5*W)/SCALE,TOP-np.asarray(v)/SCALE)

def rows(d):
    rgb=d['rgb'].astype('f4')/255.
    y=.28*rgb[:,:,0]+.58*rgb[:,:,1]+.14*rgb[:,:,2]
    z=d['depth'].copy()
    q=z<-1.e4
    z[q]=-400.
    X,Y=world(*np.meshgrid(np.arange(W),np.arange(H)))
    return X,Y,y,z,rgb,q

def nose(d):
    X,Y,y,z,rgb,q=rows(d)
    mid=np.abs(X)<13
    band=(Y>875)&(Y<932)
    # Front of the nose projects beyond the cheek on each side.
    a=gaussian_filter(z,2.8)
    protrude=a-.5*(np.roll(a,55,1)+np.roll(a,-55,1))
    score=a+.4*np.clip(protrude,0,15)-.035*X**2-.011*(Y-908)**2
    score[~(mid&band&(~q))]=-1.e8
    iv,iu=np.unravel_index(score.argmax(),score.shape)
    # A hat brim or fringe can lie in front of the face. Compared with a brim,
    # a real tip has relief on BOTH sides and usually above and below as well.
    patch=slice(310,411)
    small=a[:,patch];sx=X[:,patch];sy=Y[:,patch]
    prominence=small-np.maximum(a[:,268:369],a[:,352:453])
    vertical=small-np.maximum(np.roll(small,24,0),np.roll(small,-24,0))
    avg=small-.5*(np.roll(small,25,0)+np.roll(small,-25,0))
    score2=(1.3*np.clip(prominence,-3,16)+np.clip(vertical,-3,4.5)
        +.25*np.clip(avg,-3,9)-.062*sx**2-.0023*(sy-907)**2)
    score2[(sy<852)|(sy>932)|(abs(sx)>11.5)]=-1.e8
    j,k=np.unravel_index(score2.argmax(),score2.shape)
    qx=max(0,min(100,iu-310))
    if (j>iv+46 and prominence[j,k]>9. and vertical[j,k]>.4 and
            (prominence[iv,qx]<6.5 or (vertical[iv,qx]<-.6 and small[j,k]>small[iv,qx]+2.))):
        iv,iu=j,k+310
    return np.array([X[iv,iu],Y[iv,iu],z[iv,iu]])

def extrema(d):
    X,Y,y,z,rgb,q=rows(d)
    n=nose(d)
    x=X-n[0];h=Y-n[1]
    hair=(np.abs(x)<31)&(h>-47)&(h<55)&(~q)
    spread=max(.08,np.quantile(y[hair],.92)-np.quantile(y[hair],.08))
    mean=gaussian_filter(y,(11.,6.))
    dark=(mean-y)/spread
    # A narrow dark crease sits between two raised and often redder surfaces.
    light=gaussian_filter(y,2.1)
    depth=gaussian_filter(z,2.3)
    def crease(a,dist):
        return np.minimum(np.roll(a,dist,0),np.roll(a,-dist,0))-a
    mouth=gaussian_filter(np.clip(crease(light,10)/spread,-.3,.52)+.15*np.clip(crease(depth,11),-1.,2.6),(1.,3.6))
    reddish=gaussian_filter((rgb[:,:,0]-rgb[:,:,1])-gaussian_filter(rgb[:,:,0]-rgb[:,:,1],29),6)
    score=mouth+.72*reddish-.00083*(h+14.6)**2
    e=(np.abs(x)<9)&(h<-7)&(h>-31)&(z>n[2]-32)
    lip=np.sum(np.where(e,score,0.),axis=1)/np.maximum(e.sum(1),1)
    lip[e.sum(1)<40]=-1.e8
    # Resolve sclera / iris texture over a pair of similarly positioned openings.
    var=gaussian_filter((light-gaussian_filter(light,7.5))**2,(3.1,4.2))**.5/spread
    dx=np.abs(np.gradient(light,axis=1))*3.5/spread
    contrast=(maximum_filter(light,size=(14,21))-minimum_filter(light,size=(14,21)))/spread
    eye=gaussian_filter(.56*contrast+.86*var+.76*dx,(4.4,4.2))
    eye+=.18*np.clip(dark,-.07,.23)
    signal=np.zeros(H)
    for sign in [1,-1]:
        w=np.exp(-.5*((sign*x-18)/6.)**2)*(sign*x>9)*(sign*x<32)*(z>n[2]-30)
        signal+=np.sum(w*eye,axis=1)/np.maximum(w.sum(1),1.e-6)
    signal*=.5
    er=Y[:,0]-n[1]
    signal-=.00185*(er-19.)**2
    signal[(er<8)|(er>31)]=-1.e8
    return n,lip,signal,eye,score


def relief_guides(depth,n):
    """Find a recessed pair of sockets and a groove between two raised lips.

    All distances are thousandths of the measured height. The bilateral checks
    matter for untextured heads where a single cast shadow is unreliable.
    """
    xn,yn,zn=n
    if not np.isfinite(n).all():return
    z=gaussian_filter(np.maximum(depth,-400.),1.15)
    def sample(x,y):
        col,row=pixel(xn+np.asarray(x),yn+np.asarray(y))
        return z[np.rint(row).astype(int),np.rint(col).astype(int)]
    sides={}
    nose=sample(0,0)
    if nose-sample(0,-7.)<2. or nose-sample(0,10.)<1.8:return
    for side,sign in (('L',1),('R',-1)):
        cheek=sample(sign*np.arange(11.,15.,.25),0)
        if not 4.5<nose-np.median(cheek)<30.:return
        x=sign*np.arange(10.,25.,.25)
        y=np.arange(12.,27.,.25)[:,None]
        c=sample(x,y)
        up=sample(x,y+10.)-c
        low=sample(x,y-10.)-c
        pocket=np.minimum(up,low)
        valid=(c>zn-36.)&(up>1.4)&(low>1.1)&(pocket<12.)
        score=np.mean(np.where(valid,np.minimum(pocket,6.),0.),axis=1)
        if score.max()<1.1:return
        # Place the guide at the center of the hollow, not the brow shadow.
        weights=np.where(score[:,None]>.60*score.max(),valid*np.clip(pocket,0.,5.),0.)
        weights*=np.exp(-.5*((y-19.)/5.)**2)
        ex=float((x*weights).sum()/weights.sum())
        ey=float((y*weights).sum()/weights.sum())
        if not 12.<ex*sign<23.:return

        # Search each half independently for two local peaks separated by a
        # shallow trough. Reject a chin fold with relief on only one side.
        x=sign*np.arange(.25,6.,.25)
        y=-np.arange(11.,23.,.25)[:,None]
        c=sample(x,y)
        up=np.maximum.reduce([sample(x,y+i) for i in (3.,3.5,4.,4.5,5.)])-c
        low=np.maximum.reduce([sample(x,y-i) for i in (3.,3.5,4.,4.5,5.)])-c
        crease=np.minimum(up,low)
        peak=np.median(crease,axis=1)
        idx=int(np.argmax(peak))
        if (idx in (0,len(peak)-1) or peak[idx]<.16 or
                np.mean(crease[idx]>.10)<.69 or np.min(c[idx])<zn-25.):return
        sides[side]=dict(x=xn+ex,y=yn+ey,mouth=float(yn+y[idx,0]),
                         socket=float(score.max()),groove=float(peak[idx]))
    left,right=sides.values()
    if abs(left['mouth']-right['mouth'])>1.25 or abs(left['y']-right['y'])>2.5:return
    if abs(left['x']+right['x']-2*xn)>4.:return
    return sides

def measure(d,manual=None):
    """Estimate paired eyes and the mouth from expression-neutral relief and local contrast."""
    X,Y,y,z,rgb,empty=rows(d)
    n,lip,eye_row,eye_map,lip_map=extrema(d)
    x0,yn,zn=n
    ym=float(world(0,np.argmax(lip))[1])
    ye=float(world(0,np.argmax(eye_row))[1])
    m=manual or {}
    warnings=[]
    relief=relief_guides(z,n) if lip.max()<.125 or eye_row.max()<.27 else None
    if relief:
        ym=.5*(relief['L']['mouth']+relief['R']['mouth'])
        ye=.5*(relief['L']['y']+relief['R']['y'])
    else:
        if lip.max()<.079:warnings.append('Mouth crease is obscured or indistinct')
        if eye_row.max()<.27:warnings.append('Weak paired eye texture')
    if not (23<ye-ym<62):warnings.append('Unusual eye to mouth spacing')
    if 'nose' in m:x0,yn=m['nose'][:2]
    if 'mouth' in m:x0,ym=m['mouth'][:2]
    if 'eyeL' in m and 'eyeR' in m:ye=.5*(m['eyeL'][1]+m['eyeR'][1])
    if 'nose' in m:
        col,row=pixel(x0,yn)
        if not (0<=row<H and 0<=col<W):raise ValueError('Nose marker is outside the face view')
        zn=z[int(row),int(col)]
    shape=float(np.clip((ye-ym)/36.8,.81,1.26))
    if ym<855 or ye>972 or abs(x0)>22:warnings.append('Frontal alignment uncertain')
    eyes={}
    for label,sign in [('L',1),('R',-1)]:
        xr=sign*(X-x0)
        inside=(xr>7)&(xr<33)&(abs(Y-ye)<6)&(z>zn-35)
        key='eye'+label
        if key in m and len(m[key])==5:
            eyes[label]=[float(value) for value in m[key]];continue
        if relief:
            socket=relief[label]
            guide=[socket['x'],socket['y'],10.2*shape,3.9*shape,0.]
            eyes[label]=list(m.get(key,[]))+guide[len(m.get(key,[])):]
            continue
        if not inside.any():
            warnings.append('No visible eye surface '+label)
            continue
        # Restrict each feature to the paired eye level so a higher contrast brow
        # cannot replace the iris on just one side.
        attention=np.maximum(eye_map-.16,0.)**1.32*np.exp(-.5*((xr-18.6)/7.5)**2-.5*((Y-ye)/2.9)**2)*inside
        mass=attention.sum()
        if mass<=1.e-6:
            warnings.append('Low contrast at '+label+' eye')
            attention=inside.astype(float);mass=attention.sum()
        cx=np.sum(attention*X)/mass
        cy=np.sum(attention*Y)/mass
        x2=np.sqrt(np.sum(attention*(X-cx)**2)/mass)
        y2=np.sqrt(np.sum(attention*(Y-cy)**2)/mass)
        slope=np.clip(np.sum(attention*(X-cx)*(Y-cy))/mass/np.maximum(x2*x2,1.e-6)*1.3,-.17,.17)
        width=np.clip(2.56*x2+1.3,8.0,11.7)
        height=np.clip(1.83*y2+.45,2.65,4.65)
        key='eye'+label
        if key in m:
            cx,cy,width,height,slope=(list(m[key])+[cx,cy,width,height,slope][len(m[key]):])[:5]
        eyes[label]=[float(cx),float(cy),float(width),float(height),float(slope)]
    if len(eyes)==2:
        if abs(eyes['L'][1]-eyes['R'][1])>3.75:warnings.append('Eye levels differ. Review the overlay.')
        if not 24<eyes['L'][0]-eyes['R'][0]<51:warnings.append('Check distance between eyes.')
        eye_span=eyes['L'][0]-eyes['R'][0]
    else:eye_span=36
    # Score the visible lip envelope. Prefer the shorter route inside both corners.
    half=np.clip(.402*eye_span+.75*(shape-1),11.9,16.8)
    if 'mouth' in m and len(m['mouth'])>2:half=m['mouth'][2]
    if not 7<=half<=27 or not np.isfinite([x0,ym,ye,half,yn]).all():raise ValueError('Invalid mouth landmarks')
    for values in eyes.values():
        if not np.isfinite(values).all() or not(4.<values[2]<20. and 1.2<values[3]<10. and abs(values[4])<.6):
            raise ValueError('Invalid eye landmarks')
    result=dict(nose=list(map(float,(x0,yn,zn))),mouth=list(map(float,(x0,ym,half))),eyes=eyes,scale=float(shape),confidence=dict(lip=float(lip.max()),eyes=float(eye_row.max())),warnings=warnings,
                manual=list(m))
    if relief:
        result['relief']=relief
    return result

def annotate(d,result,path):
    im=Image.fromarray(d['rgb'])
    draw=ImageDraw.Draw(im)
    def pin(x,y,c):
        u,v=pixel(x,y)
        draw.ellipse((u-4,v-4,u+4,v+4),fill=c,outline='#10283a',width=1)
    x,y,_=result['nose']
    pin(x,y,'#fff2b6')
    x,y,w=result['mouth'];pin(x,y,'#ff9c91')
    draw.line([pixel(x-w,y),pixel(x+w,y)],'#ff9c91',width=2)
    for name,(cx,cy,w,h,m) in result['eyes'].items():
        p=np.linspace(0,np.pi*2,90)
        pts=[pixel(cx+w*np.cos(t),cy+h*np.sin(t)+w*np.cos(t)*m) for t in p]
        draw.line(pts,'#65f0df',width=2)
        pin(cx,cy,'#65f0df')
    im.save(path)
def inspect(a,out,manual=None):
    d=project(a)
    result=measure(d,manual)
    write_json(out/'features.json',result)
    annotate(d,result,out/'face-guides.png')
    Image.fromarray(d['rgb']).save(out/'face-reference.png')
    write_json(out/'face-markers.json',dict(source_sha256=a.source_sha,nose=result['nose'][:2],mouth=result['mouth'],**{'eye'+k:v for k,v in result['eyes'].items()}))
    return d,result

