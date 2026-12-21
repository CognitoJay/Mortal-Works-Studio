"""Stream large 8-bit PNG color maps to a temporary file instead of creating multiple RAM-sized copies."""
from pathlib import Path
import io,sys,tempfile,struct,zlib,os
import numpy as np
from PIL import Image
from numba import njit

@njit(cache=True)
def restore(scan,out,first,channels):
    for i in range(scan.shape[0]):
        kind=scan[i,0]
        y=first+i
        if kind>4:raise ValueError("Unsupported PNG row")
        row=out[y].reshape(-1)
        if kind==0:
            row[:]=scan[i,1:]
            continue
        for j in range(len(row)):
            x=int(scan[i,j+1])
            left=0
            up=0
            diag=0
            if j>=channels:left=np.int64(row[j-channels])
            if y>0:up=np.int64(out[y-1,j//channels,j%channels])
            if kind==1:x+=left
            elif kind==2:x+=up
            elif kind==3:x+=(left+up)//2
            else:
                if y>0 and j>=channels:diag=np.int64(out[y-1,(j-channels)//channels,j%channels])
                p=left+up-diag
                a=abs(p-left);b=abs(p-up);c=abs(p-diag)
                x+=left if a<=b and a<=c else (up if b<=c else diag)
            row[j]=x&255

def stream(data,loc=None):
    w,h,depth,kind,comp,filt,inter=struct.unpack_from('>IIBBBBB',data,16)
    if not (0<w<=16384 and 0<h<=16384):raise ValueError('Texture size exceeds the preview range')
    channels=3 if kind==2 else 4
    stride=1+w*channels
    decomp=zlib.decompressobj()
    row=0;block=b'';pos=8
    with tempfile.TemporaryFile(dir=loc) as tmp:
        out=np.memmap(tmp,dtype='u1',shape=(h,w,channels),mode='w+')
        while pos+12<=len(data):
            n,name=struct.unpack_from('>I4s',data,pos)
            if pos+12+n>len(data):raise ValueError("Incomplete PNG chunk")
            if name==b'IDAT':
                if zlib.crc32(data[pos+4:pos+8+n])!=struct.unpack_from('>I',data,pos+8+n)[0]:
                    raise ValueError("Invalid PNG texture checksum")
                for k in range(pos+8,pos+8+n,65536):
                    piece=data[k:min(k+65536,pos+8+n)]
                    while len(piece):
                        block+=decomp.decompress(piece,1024*1024)
                        piece=decomp.unconsumed_tail
                        count=len(block)//stride
                        if count:
                            if row+count>h:raise ValueError('PNG exceeds the declared height')
                            rows=np.frombuffer(block,dtype='u1',count=count*stride).reshape(count,stride)
                            restore(rows,out,row,channels)
                            row+=count;block=block[count*stride:]
            pos+=12+n
            if name==b'IEND':break
        if row!=h or block or not decomp.eof:raise ValueError("Truncated PNG pixels")
    return out[:,:,:3]

def decode(data,loc=None):
    if (len(data)>32 and data[:8]==b'\x89PNG\r\n\x1a\n' and data[24]==8 and data[25] in (2,6)
            and data[26:29]==b'\x00\x00\x00' and max(struct.unpack_from('>II',data,16))>=3072):
        return stream(data,loc)
    with Image.open(io.BytesIO(data)) as img:
        return np.asarray(img.convert('RGB'))

