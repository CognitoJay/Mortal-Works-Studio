"""Surface ownership, sparse fields and profile-independent checks."""
from collections import defaultdict
from dataclasses import dataclass
import numpy as np
from scipy.spatial import cKDTree
from surface import length, smooth, gauss, ramp, triangles, unit, area_vectors

def find_face(parts,survey,f):
    mx,my,width=f['mouth']
    x,y=survey.local(np.arange(survey.depth.shape[1])[None,:],np.arange(survey.depth.shape[0])[:,None])
    mid=(abs(x-mx)<width*1.4)&(abs(y-my)<max(width*.8,10.))
    whole=(abs(x)<33)&(y<20)&(y>my-21)
    scores=[]
    for i,p in enumerate(parts):
        own=survey.owners==i
        score=(whole&own).sum()+4*(mid&own).sum()
        if any(q in p.label for q in ('lash','teeth','moustache','groom','hair ','browfib','tongue')):score*=.05
        scores.append(float(score))
    if not scores or max(scores)<2300:raise ValueError('The guides miss the visible face surface.')
    return parts[int(np.argmax(scores))]

@dataclass
class Field:
    n:int
    rows:np.ndarray
    values:np.ndarray
    normal_override:np.ndarray|None=None
    def __post_init__(self):
        self.rows=np.asarray(self.rows,'i4')
        self.values=np.asarray(self.values,'f4')
        if self.values.shape!=(len(self.rows),3) or not np.isfinite(self.values).all():
            raise ValueError('The face solver produced invalid offsets.')
        keep=np.any(self.values!=0.,axis=1)
        self.rows=self.rows[keep]
        self.values=self.values[keep]
        if len(self.rows) and (self.rows[0]<0 or self.rows[-1]>=self.n or np.any(np.diff(self.rows)<=0)):
            raise ValueError('Expression vertices must be unique, sorted and in range.')
    def at(self,ids):
        ids=np.asarray(ids)
        ret=np.zeros((len(ids),3),'f4')
        if len(self.rows):
            idx=np.minimum(len(self.rows)-1,np.searchsorted(self.rows,ids))
            match=self.rows[idx]==ids
            ret[match]=self.values[idx[match]]
        return ret
    def bounding(self):
        return float(length(self.values).max(initial=0.))
    def plus(self,other):
        ids=np.union1d(self.rows,other.rows)
        return Field(self.n,ids,self.at(ids)+other.at(ids))

def add(fields,k,key,count,rows,offsets,combine=False):
    item=Field(count,rows,offsets)
    if not len(item.rows):return
    if combine and key in fields[k]:item=fields[k][key].plus(item)
    fields[k][key]=item
