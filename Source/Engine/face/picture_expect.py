"""Read selected frames directly from authored picture channels for headless viewer QA."""
import json
from pathlib import Path
import struct
import numpy as np


def reference_frames(path):
    # This reader is independent of the picture worker and Godot import code.
    references={}
    with Path(path).open('rb') as f:
        header=f.read(20)
        size=struct.unpack_from('<I',header,12)[0]
        doc=json.loads(f.read(size))
        binary=f.tell()+8

        def column(index,width,count):
            a=doc['accessors'][index]
            v=doc['bufferViews'][a['bufferView']]
            start=a.get('byteOffset',0)
            if (a['componentType']!=5126 or a['count']!=count or
                a['type']!={1:'SCALAR',3:'VEC3',4:'VEC4'}[width] or
                v.get('byteStride',width*4)!=width*4 or v.get('buffer',0)!=0 or
                start<0 or start+count*width*4>v['byteLength'] or v.get('byteOffset',0)<0):
                raise ValueError('Unexpected picture channel layout')
            f.seek(binary+v.get('byteOffset',0)+start)
            return np.fromfile(f,dtype='<f4',count=count*width).reshape(count,width)

        for clip in doc.get('animations',[]):
            meta=clip.get('extras',{}).get('mortalWorksPictures')
            if not meta:
                continue
            n=meta['samples']
            if type(n) is not int or not 1<n<=54001:
                raise ValueError('Unexpected picture sample count')
            selected=set(np.linspace(0,n-1,min(31,n),dtype=int).tolist())
            if len(meta['times'])<=100:
                selected.update(round(t*30) for t in meta['times'])
            selected=sorted(selected)
            names=set()
            tracks=[]
            time=None
            for c in clip['channels']:
                target=c['target']
                prop=target['path']
                width={'rotation':4,'translation':3,'weights':1}[prop]
                sampler=clip['samplers'][c['sampler']]
                t=column(sampler['input'],1,n)[:,0]
                if time is None:
                    time=t
                    if not np.isfinite(t).all() or not np.all(np.diff(t)>0) or t[0]!=0:
                        raise ValueError('Invalid animation times')
                elif not np.array_equal(time,t):
                    raise ValueError('Picture tracks use different times')
                node=doc['nodes'][target['node']]
                row=column(sampler['output'],width,n)
                if not np.isfinite(row).all():
                    raise ValueError('Invalid picture values')
                name=node['name']
                if (name,prop) in names:
                    raise ValueError('Duplicate channel')
                names.add((name,prop))
                track=dict(name=name,kind=prop,values=row[selected].tolist())
                if prop=='weights':
                    shapes=doc['meshes'][node['mesh']]['extras']['targetNames']
                    if len(shapes)!=1:
                        raise ValueError('Expected a single garment correction')
                    track['shape']=shapes[0]
                tracks.append(track)
            references[clip['name']]=dict(times=time[selected].tolist(),tracks=tracks)
    return references
