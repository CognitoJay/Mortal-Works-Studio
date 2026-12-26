"""Estimate a world floor for motion playback without editing the fitted mesh.

Store rows of the exported linear skinning map only at support points. The
vertical envelope follows the actual shoe, hand and other surface points.
The result is a root translation, shared by all parts of the character.
"""
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.sparse import coo_matrix
from motion import BASIS

def _anchors(points,bones):
    # Use extrema in many directions per rigid or blended patch. Also include
    # the low points of a XY grid for detail along the soles and hems.
    height=max(np.ptp(points[:,2]),1.e-5)
    low=np.flatnonzero(points[:,2] < points[:,2].min()+height*.15)
    cells=np.floor((points[low,:2]-points[low,:2].min(0))/(height*.008)).astype('i4')
    ix=np.argsort(points[low,2],kind='stable')
    _,hit=np.unique(cells[ix],axis=0,return_index=True)
    out=[low[ix[hit]]]
    i=np.arange(112,dtype=float)
    z=(i+.5)/56.-1.
    r=np.sqrt(1.-z*z)
    theta=i*np.pi*(3.-np.sqrt(5.))
    dirs=np.column_stack((r*np.cos(theta),r*np.sin(theta),z))
    for k in np.unique(bones):
        ids=np.flatnonzero(bones==k)
        if len(ids)>150:
            values=(points[ids]/height).astype('f4')
            start=np.full(len(dirs),-np.inf)
            found=np.zeros(len(dirs),int)
            for a in range(0,len(ids),12000):
                projection=dirs.astype('f4')@values[a:a+12000].T
                pick=np.argmax(projection,axis=1)
                best=projection[np.arange(len(pick)),pick]
                chosen=best>start
                found[chosen]=a+pick[chosen]
                start=np.maximum(best,start)
            ids=ids[found]
        out.append(ids)
    return np.unique(np.concatenate(out))

class Floor:
    def __init__(self,actor,fit):
        self.points=fit['world_cm'].astype('f8')
        self.parent=fit['parent']
        arrays=[]
        for mesh in actor.doc['meshes']:
            for prim in mesh['primitives']:
                fields=prim['attributes']
                if not {'POSITION','JOINTS_0','WEIGHTS_0'}<=fields.keys():continue
                p=(actor.array(fields['POSITION'])@BASIS)*100.
                j=actor.array(fields['JOINTS_0']).astype('i4')
                w=actor.array(fields['WEIGHTS_0']).astype('f8')
                w/=np.maximum(w.sum(1,keepdims=True),1.e-12)
                keep=_anchors(p,j[np.arange(len(p)),np.argmax(w,axis=1)])
                arrays.append((p[keep],j[keep],w[keep]))
        if not arrays:raise ValueError('Playback needs a skinned surface.')
        p,j,w=[np.vstack(x) for x in zip(*arrays)]
        self.ground=p[:,2].min()
        self.h=np.ptp(p[:,2])
        col=(4*j[:,:,None]+np.arange(4)).ravel()
        row=np.repeat(np.arange(len(p)),16)
        values=w[:,:,None]*np.column_stack((p,np.ones(len(p))))[:,None,:]
        self.map=coo_matrix((values.ravel(),(row,col)),shape=(len(p),4*len(self.points))).tocsr()
        self.map.eliminate_zeros()

    def height(self,local,delta):
        # Compose just the vertical row of each world affine transform.
        n=len(local)
        terms=np.zeros((n,len(self.points),4))
        for i,k in enumerate(self.parent):
            axis=terms[:,k,:3] if k>=0 else np.array([0.,0.,1.])
            terms[:,i,:3]=np.einsum('...i,...ij->...j',axis,local[:,i])
            terms[:,i,3]=(terms[:,k,3] if k>=0 else delta[:,2])+(axis-terms[:,i,:3])@self.points[i]
        flat=terms.reshape(n,-1)
        return np.concatenate([(self.map@flat[a:a+160].T).min(0) for a in range(0,n,160)])-self.ground

    def adjust(self,local,delta):
        deck=self.height(local,delta)
        # Correct floor penetration, preserving jumps, steps and travel. Fade
        # the fractional landing adjustment rather than snapping to ground.
        level=deck/self.h
        soft=np.clip(1.-level/.013,0.,1.)
        shift=-deck*soft*soft*(3.-2.*soft)
        shift=np.maximum(-deck,gaussian_filter1d(shift,.72,mode='nearest'))
        delta=delta.copy()
        delta[:,2]+=shift
        return delta,dict(floor_min_before_mm=round(float(deck.min()*10),4),
                          max_adjustment_mm=round(float(abs(shift).max()*10),4),
                          samples_below=int((deck<-.01).sum()))
