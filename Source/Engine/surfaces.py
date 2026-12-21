"""Fit an original R02 body rig, evaluate a bounded shoulder repair and bind a neutral GLB."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "Body-Fitter-R02"

from fit import run as fit_surface
from motion import BASIS, drive_supports, fk, skin
from score import contacts, shape
from user_input import load_glb, accessor

def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")

def read_neutral(path):
    doc, blob = load_glb(path)
    if doc.get("skins") or doc.get("animations"):
        raise ValueError("Supply the neutral GLB with skin and animation removed")
    parts = []
    def visit(index, parent):
        node = doc["nodes"][index]
        if "matrix" in node:
            local = np.array(node["matrix"]).reshape(4,4).T
        else:
            local = np.eye(4)
            local[:3,:3] = Rotation.from_quat(node.get("rotation",[0,0,0,1])).as_matrix() @ np.diag(node.get("scale",[1,1,1]))
            local[:3,3] = node.get("translation",[0,0,0])
        world = parent @ local
        if "mesh" in node:
            mesh = doc["meshes"][node["mesh"]]
            for k, primitive in enumerate(mesh["primitives"]):
                attr = primitive["attributes"]
                if any(a.startswith(("JOINTS_","WEIGHTS_")) for a in attr):
                    raise ValueError("Rig or expression attribute reached neutral intake")
                if primitive.get("mode",4) != 4:
                    raise ValueError("Body fitting requires triangle surfaces")
                original = accessor(doc,blob,attr["POSITION"]).astype(float)
                pos = (original @ world[:3,:3].T + world[:3,3]) @ BASIS
                indices = accessor(doc,blob,primitive["indices"]).ravel() if "indices" in primitive else np.arange(len(pos))
                tris = indices.reshape(-1,3).astype(np.int32)
                if np.linalg.det(world[:3,:3]) < 0: tris = tris[:,::-1]
                name = node.get("name",mesh.get("name","Surface"))
                if len(mesh["primitives"]) > 1: name += f"__p{k}"
                material = primitive.get("material")
                part = dict(name=name, node=index, mesh=node["mesh"], primitive=k,
                            material=doc["materials"][material].get("name",f"Material_{material}") if material is not None else None,
                            position=pos, triangles=tris)
                if "NORMAL" in attr:
                    normal = accessor(doc,blob,attr["NORMAL"]) @ np.linalg.inv(world[:3,:3]) @ BASIS
                    part["normal"] = normal / np.maximum(np.linalg.norm(normal,axis=1,keepdims=True),1e-12)
                if "TANGENT" in attr:
                    tangent = accessor(doc,blob,attr["TANGENT"]).astype(float)
                    xyz = tangent[:,:3] @ world[:3,:3].T @ BASIS
                    tangent[:,:3]=xyz/np.maximum(np.linalg.norm(xyz,axis=1,keepdims=True),1e-12)
                    tangent[:,3]*=np.sign(np.linalg.det(world[:3,:3]))
                    part["TANGENT"] = tangent.astype("f4")
                for key, ref in attr.items():
                    if key.startswith(("TEXCOORD_","COLOR_")):
                        values=accessor(doc,blob,ref)
                        if doc["accessors"][ref].get("normalized"):
                            values=values.astype("f4")/np.iinfo(values.dtype).max
                        if key.startswith("COLOR_") and values.shape[1]==3:
                            values=np.column_stack((values,np.ones(len(values))))
                        part[key] = values.astype("f4")
                parts.append(part)
        for child in node.get("children",[]): visit(child,world)
    for root in doc["scenes"][doc.get("scene",0)]["nodes"]: visit(root,np.eye(4))
    if len({(p["mesh"],p["primitive"]) for p in parts}) != len(parts): raise ValueError("Apply mesh instances before fitting")
    return parts

def external_skin(part):
    name = part["name"].lower()
    return not any(s in name for s in ("_globe","_socket","_lower","_upper","linen","garment","cloth","brief","bandeau","eye","teeth","gum","tongue","lash","liner","rim","hair","iris","cornea"))

def geometry_from_parts(parts, output):
    # Weld only the surface used to locate landmarks. Original render rows are retained.
    selected = [p for p in parts if external_skin(p)]
    if not selected: raise ValueError("No exposed body surface for landmark detection")
    vertices, triangles, offset = [], [], 0
    for p in selected:
        vertices.append(p["position"]*100)
        triangles.append(p["triangles"]+offset)
        offset += len(vertices[-1])
    vertices = np.concatenate(vertices)
    all_tris = np.vstack(triangles)
    used, inverse = np.unique(np.round(vertices,5),axis=0,return_inverse=True)
    tri = inverse[all_tris]
    valid = (tri[:,0]!=tri[:,1]) & (tri[:,1]!=tri[:,2]) & (tri[:,2]!=tri[:,0])
    tri = tri[valid]
    # Tiny disconnected render slivers lack a surface path to a limb. Do not
    # use them as independent rig-fitting islands; they remain in the render
    # stream and receive their local surface bind at the final transfer.
    edges = tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2)
    graph = coo_matrix((np.ones(len(edges)),edges.T),shape=(len(used),len(used)))
    _,labels = connected_components(graph,directed=False)
    keep = np.bincount(labels)[labels]>=16
    remap = np.cumsum(keep)-1
    np.savez_compressed(output,vertices_cm=used[keep],triangles=remap[tri[keep[tri].all(1)]])
    return [p["name"] for p in selected]

def shoulder_trial(pos, tri, rig, factor):
    names = rig["roles"].tolist()
    scale = np.ptp(pos[:,2])
    dense = np.zeros((len(pos),len(names)))
    np.add.at(dense,(np.arange(len(pos))[:,None],rig["joints"]),rig["weights"])
    edges = np.unique(np.sort(tri[:,[[0,1],[1,2],[0,2]]].reshape(-1,2),axis=1),axis=0)
    edges = np.vstack((edges,edges[:,::-1]))
    inverse = 1/np.maximum(scale*.001,np.linalg.norm(pos[edges[:,0]]-pos[edges[:,1]],axis=1))
    graph = coo_matrix((inverse,edges.T),shape=(len(pos),len(pos))).tocsr()
    graph = graph.multiply(1/np.maximum(np.asarray(graph.sum(1)),1e-12)).tocsr()
    eligible = np.zeros(len(pos),dtype=bool)
    new = dense.copy()
    for side in ("L","R"):
        center = rig["world_cm"][names.index("upperarm."+side)]
        radius = np.linalg.norm(pos-center,axis=1)/scale
        taper = np.clip((.090-radius)/.023,0,1)
        cols = [names.index(x) for x in ("clavicle."+side,"upperarm."+side,"shoulderSupport."+side,"chest")]
        mass = dense[:,cols].sum(1)
        mask = (taper>0)&(mass>.25)
        eligible |= mask
        share = np.divide(dense[:,cols],mass[:,None],where=mass[:,None]>0,out=np.zeros((len(pos),len(cols))))
        if factor>0:
            for _ in range(12):
                smooth = graph[mask] @ share
                blend = (taper[mask]*factor)[:,None]
                share[mask] = (1-blend)*share[mask]+blend*smooth
        else:
            # Offload part of the outer deltoid from the full arm rotation
            # onto its current half-angle driver; retain the same 4-weight limit.
            transfer = share[:,1] * taper * (-factor)
            share[:,1] -= transfer
            share[:,2] += transfer
        share /= np.maximum(share.sum(1,keepdims=True),1e-12)
        new[np.ix_(mask,cols)] = mass[mask,None]*share[mask]
    rows = np.flatnonzero(eligible)
    j = rig["joints"].copy()
    w = rig["weights"].copy()
    for_rows = np.argsort(-new[rows],axis=1,kind="stable")[:,:4]
    values = np.take_along_axis(new[rows],for_rows,axis=1)
    j[rows] = for_rows
    w[rows] = values/values.sum(1,keepdims=True)
    return dict(rig,joints=j,weights=w)

def evaluate(pos, tri, rig, masks):
    names = rig["roles"].tolist()
    metrics = []
    for side,sign in [("L",-1),("R",1)]:
        idx = names.index("upperarm."+side)
        local = np.tile(np.eye(3),(len(names),1,1))
        local[idx] = Rotation.from_rotvec([0,sign*np.deg2rad(125),0]).as_matrix()
        rot,moved = fk(rig["world_cm"],rig["parent"],drive_supports(local,names))
        posed = skin(pos,rig["world_cm"],rig["joints"],rig["weights"],rot,moved)
        region,neutral = masks[side]
        form = shape(pos,posed,region)
        metrics.append(dict(side=side,crossings=len(contacts(posed,region)-neutral),severe_triangles=form["severe_triangles"],
                            area_p05=form["area_ratio_p05"],region_triangles=len(region)))
    return metrics

def correct(geometry, initial, output):
    with np.load(geometry) as data: pos,tri = data["vertices_cm"],data["triangles"]
    with np.load(initial/"skin.npz") as data: rig = {k:data[k] for k in data}
    masks = {}
    h = np.ptp(pos[:,2])
    for side in ("L","R"):
        idx = rig["roles"].tolist().index("upperarm."+side)
        patch = tri[np.linalg.norm(pos[tri].mean(1)-rig["world_cm"][idx],axis=1)<.05*h]
        masks[side] = (patch,contacts(pos,patch))
    baseline = evaluate(pos,tri,rig,masks)
    accepted = rig
    best = baseline
    attempts = []
    for factor in (.32,-.22,-.45):
        candidate = shoulder_trial(pos,tri,rig,factor)
        trial = evaluate(pos,tri,candidate,masks)
        # Each shoulder has to be at least as safe as its original at this pose.
        safe = all(a["crossings"]<=b["crossings"] and a["severe_triangles"]<=b["severe_triangles"]
                   for a,b in zip(trial,baseline))
        score = lambda rows: (sum(x["crossings"] for x in rows),sum(x["severe_triangles"] for x in rows))
        if safe and score(trial)<score(best): accepted,best = candidate,trial
        attempts.append(dict(factor=factor,metrics=trial,passed=safe))
    np.savez_compressed(output/"skin.npz",**accepted)
    changed = np.any(accepted["joints"]!=rig["joints"],axis=1)|np.any(accepted["weights"]!=rig["weights"],axis=1)
    for n in ["landmarks.json","digit-owners.json"]: shutil.copyfile(initial/n, output/n)
    write(output/"correction.json",dict(test="isolated 125 degree side raise, original detached fit, local strict intersections and <0.5 neutral area",baseline=baseline,
         trials=attempts,selected=best,changed_rows=int(changed.sum()),accepted=bool(changed.any()),rollback=not bool(changed.any()),
         pivot_change_mm=0,protected_scope="all rows outside the bounded shoulder region retain their exact archived weights and joint IDs"))

def bindings(parts,geometry,rigpath,folder):
    with np.load(geometry) as g: verts = g["vertices_cm"]
    with np.load(rigpath) as r: joints, weights, roles = r["joints"], r["weights"], r["roles"].tolist()
    tree = cKDTree(verts)
    payload, records = {}, []
    for i,part in enumerate(parts):
        tag = f"p{i:02d}_"
        pos = part["position"]
        distance, idx = tree.query(pos*100,k=min(4,len(verts)))
        rigid = any(x in part["name"].lower() for x in ("upper_teeth","lower_teeth","upper_gums","lower_gums","eye_","eyeball","tongue","cornea","_globe"))
        if rigid:
            bones = np.zeros((len(pos),4),dtype=np.uint16)
            coeff = np.zeros((len(pos),4),dtype=np.float32)
            bones[:,0], coeff[:,0] = roles.index("head"), 1.
        else:
            # Exact seam rows retain their fitted ownership. Accessories and small
            # neutral surface repairs use normalized local inverse-distance weights.
            bones,coeff = joints[idx[:,0]].copy(), weights[idx[:,0]].copy()
            off = np.flatnonzero(distance[:,0]>.002)
            if len(off):
                frac = 1/np.maximum(distance[off],.002)**2
                frac /= frac.sum(axis=1,keepdims=True)
                local = np.zeros((len(off),len(roles)))
                for k in range(idx.shape[1]):
                    np.add.at(local,(np.arange(len(off))[:,None],joints[idx[off,k]]),weights[idx[off,k]]*frac[:,k,None])
                keep = np.argsort(-local,axis=1,kind="stable")[:,:4]
                values = np.take_along_axis(local,keep,axis=1)
                bones[off] = keep
                coeff[off] = values/values.sum(axis=1,keepdims=True)
        payload[tag+"joints"],payload[tag+"weights"] = bones,coeff
        for key,val in part.items():
            if isinstance(val,np.ndarray): payload[tag+key]=val
        record = {k:part[k] for k in ("name","node","mesh","primitive","material")}
        record.update(key=tag,vertices=len(pos),fit_nearest_p50_mm=float(np.median(distance[:,0])*10),
                      fit_nearest_p99_mm=float(np.quantile(distance[:,0],.99)*10),
                      fit_nearest_max_mm=float(distance[:,0].max()*10),rigid_head=rigid)
        records.append(record)
    np.savez_compressed(folder/"bindings.npz",**payload)
    write(folder/"parts.json",records)

