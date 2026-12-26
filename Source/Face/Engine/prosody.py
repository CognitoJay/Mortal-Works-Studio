"""Estimate the local contour of voiced speech. Store only relative expression data."""
import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter

RATE=25

def periods(signal):
    """Periodicity at the centre of each 40 ms energy cell, at a 16 kHz input rate.

    Normalize by the energy on each side of every overlap. Reduce the signal to
    8 kHz before computing the correlations using a 48 ms window. Choose a
    strong, early peak to reject simple multiples and ambiguous breath noise.
    """
    from scipy.signal import resample_poly
    from scipy.fft import rfft, irfft
    x=np.asarray(signal,dtype='f4')
    x=resample_poly(x,1,2)
    frame=384
    hop=8000//RATE
    tail=(-len(x))%hop
    margin=(frame-hop)//2
    view=np.lib.stride_tricks.sliding_window_view(np.pad(x,(margin,margin+tail)),frame)[::hop]
    periods=[];confidence=[]
    for start in range(0,len(view),512):
        section=view[start:start+512]
        s=section-section.mean(1,keepdims=True)
        fft=rfft(s,n=frame*2,axis=-1)
        corr=irfft(fft*fft.conj(),axis=-1)[:,:140]
        energy=np.pad(np.cumsum(s*s,axis=1),((0,0),(1,0)))
        lag=np.arange(corr.shape[1])
        norm=np.maximum(energy[:,frame-lag]*(energy[:,-1:]-energy[:,lag]),0.)
        quality=corr/np.maximum(np.sqrt(norm),1.e-6)
        z=quality[:,1:-1]
        peak=(z>quality[:,:-2])&(z>=quality[:,2:])&(lag[1:-1]>=16)
        best=np.max(np.where(peak,z,0.),axis=1,keepdims=True)
        good=peak&(z>=.89*best)&(z>=.53)
        i=np.argmax(good,axis=1)+1
        k=np.arange(len(i))
        left,center,right=quality[k,i-1],quality[k,i],quality[k,i+1]
        fine=np.clip(.5*(right-left)/np.maximum(2*center-left-right,1.e-6),-.5,.5)
        periods.append(i+fine)
        confidence.append(np.where(good.any(1),np.minimum(1.,center),0.))
    return np.concatenate(periods),np.concatenate(confidence)

def contours(samples,energy):
    """Turn voiced segments into signed pitch excursions, with soft ends.

    Normalization is per recording. Pitched noise with too little range
    yields no additional acting. Short unvoiced gaps retain context, long
    ones decay to rest instead of extrapolating pitch across a silence.
    """
    period,conf=periods(samples)
    n=min(len(period),len(energy))
    if n<6:return []
    level=np.asarray(energy[:n])
    voiced=np.flatnonzero((level>.11)&(conf[:n]>.54))
    if len(voiced)<5:return []
    note=np.log2(8000./period[voiced])*12.
    local=median_filter(note,3,mode='nearest')
    # Be conservative with octave jumps when pitch tracking is ambiguous.
    note=np.where(abs(note-local)>4.75,local,note)
    median=np.median(note)
    note=note-median
    good=abs(note)<11.
    if good.sum()<5:return []
    note=note[good];voiced=voiced[good]
    span=float(np.quantile(abs(note),.88))
    if span<.53:return []
    factor=np.clip((conf[voiced]-.47)*3.,.16,1.)
    index=np.arange(n)
    values=np.interp(index,voiced,np.clip(note/max(3.1,span),-1.,1.))
    mask=np.zeros(n)
    mask[voiced]=factor
    weight=np.clip(gaussian_filter1d(mask,2.3,mode='constant')*1.95,0.,1.)
    enhanced=gaussian_filter1d(values*weight,1.68)
    return np.round(np.clip(enhanced,-1.,1.),4).tolist()

def expressiveness(timing):
    """Smooth anticipation of pitch lifts and lower, held stresses.

    Keep pauses and unvoiced regions quiet. Return native Python values so
    the same contour can be evaluated by the draft and offline renderers.
    """
    data=timing.get('intonation')
    if not data or not isinstance(data,list):return []
    y=np.array(data,dtype=float)
    if y.ndim!=1 or not np.isfinite(y).all() or np.max(abs(y),initial=0.)>1.:
        raise ValueError('Invalid intonation data. Add the original recording again.')
    tone=gaussian_filter1d(y,2.6,mode='constant')
    slope=gaussian_filter1d(y,2.65,order=1,mode='constant')*3.7
    return np.clip(tone+.28*slope,-1.,1.).tolist()
