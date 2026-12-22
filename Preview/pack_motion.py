"""Build a portable 30 Hz body-motion bank from verified SOMA77 output, without a generation runtime."""
import hashlib, io, json, struct, sys, zipfile
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation

# Parent-first body channels, using global samples so omitted spine and neck joints are folded in.
INDEX = [0,1,3,4,6,11,12,13,14,67,68,69,70,39,40,41,42,72,73,74,75]
PARENT = [-1,0,1,2,3,2,5,6,7,0,9,10,11,2,13,14,15,0,17,18,19]
def digest(b):
    return hashlib.sha256(b).hexdigest()

def pack(archive, dest):
    bank = bytearray()
    entries = []
    with zipfile.ZipFile(archive) as z:
        meta = json.loads(z.read("catalog-manifest.json"))
        assert len(meta["motions"]) == 120 and z.testzip() is None
        for row in meta["motions"]:
            for locked in (False,True):
                member = row["in_place" if locked else "original_root"]
                if not member:
                    continue
                raw = z.read(member)
                assert digest(raw) == row["in_place_sha256" if locked else "sha256"]
                with np.load(io.BytesIO(raw),allow_pickle=False) as x:
                    n = row["frames"]
                    assert x["soma_global_rots"].shape == (n,77,3,3) and float(x["fps"]) == 30
                    g = x["soma_global_rots"][:,INDEX].astype(np.float64)
                    r = x["soma_root_pos"].copy()
                    h = float(x["soma_hip_y"])
                assert .65<h<1.5 and r.shape==(n,3) and np.isfinite(r).all() and np.isfinite(g).all()
                assert np.max(np.abs(np.linalg.det(g)-1))<.002 and np.ptp(g,axis=0).max()>.01
                r[:,[0,2]] -= r[0,[0,2]]
                if locked:
                    assert not r[:,[0,2]].any() and np.array_equal(base[:,1],r[:,1]) and np.array_equal(rot,g)
                else:
                    base,rot=r.copy(),g.copy()
                r[:,1] -= h
                local = g.copy()
                local[:,1:] = g[:,PARENT[1:]].transpose(0,1,3,2) @ g[:,1:]
                q = Rotation.from_matrix(local.reshape(-1,3,3)).as_quat().reshape(n,21,4)
                # Hemisphere continuity across frames prevents long rotation arcs.
                flips = np.sum(q[1:]*q[:-1],axis=2)<0
                q[1:] *= np.cumprod(np.where(flips,-1,1),axis=0)[:,:,None]
                entries.append(dict(name=row["name"]+("_InPlace" if locked else ""),
                                    group="In place" if locked else row["category"].replace("Fantasy_Action","Fantasy"),
                                    frames=n,offset=len(bank)))
                bank.extend((r/h).astype("<f4").tobytes())
                bank.extend(np.rint(q*32767).astype("<i2").tobytes())
    assert len(set(x["name"] for x in entries)) == len(entries) == 137
    header = json.dumps(entries,separators=(',',':')).encode()
    header += b' '*(-len(header)%4)
    data = b'MWM1'+struct.pack('<I',len(header))+header+bank
    dest.write_bytes(data)
    print(len(entries),'clips,',sum(x["frames"] for x in entries),'frames,',len(data),'bytes',digest(data))

if __name__ == "__main__":
    pack(Path(sys.argv[1]),Path(sys.argv[2]))
