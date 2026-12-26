"""Non-destructive source preflight, background Blender bridge, and exporter hygiene."""
from pathlib import Path
import os,sys,subprocess,json,copy
import numpy as np
from scipy.spatial import cKDTree
from face_sdk import Asset,sha,write_json

ROOT=Path(__file__).resolve().parent
def working_environment(run):
    env=os.environ.copy()
    for name in ('TEMP','TMP','APPDATA','LOCALAPPDATA','BLENDER_USER_CONFIG','BLENDER_USER_RESOURCES','BLENDER_USER_EXTENSIONS','NUMBA_CACHE_DIR','USERPROFILE','HOME'):
        d=Path(run)/'scratch'/name
        d.mkdir(exist_ok=True,parents=True)
        env[name]=str(d.resolve())
    env['PYTHONNOUSERSITE']='1'
    (Path(env['USERPROFILE'])/'.thumbnails'/'large').mkdir(exist_ok=True,parents=True)
    env['PYTHONDONTWRITEBYTECODE']='1'
    return env

def blender_path():
    import shutil
    candidate=os.environ.get('MW_BLENDER') or shutil.which('blender.exe')
    if not candidate:
        root=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Blender Foundation'
        choices=sorted(root.glob('Blender */blender.exe'),reverse=True)
        if choices:candidate=str(choices[0])
    if not candidate:raise ValueError('Blender is needed for .blend and .fbx files. Choose GLB or set MW_BLENDER.')
    exe=Path(candidate)
    if not exe.is_file():raise ValueError('Set MW_BLENDER to the installed Blender executable.')
    return exe

def run_blender(worker,args,folder):
    exe=blender_path()
    cmd=[str(exe),'--background','--factory-startup','--disable-autoexec','--offline-mode','--python-exit-code','19',
         '--python',str(ROOT/worker),'--',*map(str,args)]
    log=folder/(Path(worker).stem+'.log')
    env=working_environment(folder)
    for attempt in range(2):
        actual=cmd[:1]+['--threads','2' if attempt else '6']+cmd[1:]
        with log.open('a' if attempt else 'w',encoding='utf-8') as stream:
            if attempt:print('Native worker exited early. Reopening offline with two threads.',file=stream,flush=True)
            p=subprocess.run(actual,cwd=folder,env=env,stdout=stream,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            print('Exit',p.returncode,file=stream,flush=True)
        # Input validation exceptions use the configured exit code and are never retried.
        if p.returncode in (0,19) or Path(worker).name not in ('blend_input.py','edit_blend.py') or Path(args[1]).exists():break
    if p.returncode:
        msg=log.read_text(encoding='utf-8',errors='replace').splitlines()
        detail=next((s for s in reversed(msg) if 'Error:' in s and not s.startswith('Error: script failed') or 'Exception:' in s),'See '+str(log))
        raise ValueError('Blender worker failed ('+str(p.returncode)+'). '+detail)

def read_source(path,out):
    sig=sha(path)
    src=path
    if path.suffix.lower() in ('.blend','.fbx'):
        print('Opening static mesh in offline Blender with script execution disabled',flush=True)
        folder=out/'intake'
        folder.mkdir(exist_ok=False)
        src=folder/'Neutral.glb'
        run_blender('blend_input.py',[path,src],folder)
        if not src.is_file():raise RuntimeError('No neutral GLB produced by Blender')
    if src.suffix.lower()!='.glb':raise ValueError('Choose a GLB or an unrigged Blender character')
    a=Asset(src)
    return src,a,sig

def preflight(a,mode):
    doc=a.doc
    if any('uri' in x and not x['uri'].startswith('data:') for x in doc.get('images',[])):raise ValueError('Embed all textures in your GLB')
    if doc.get('extensionsRequired') and any(x in ['KHR_draco_mesh_compression','EXT_meshopt_compression','KHR_texture_basisu'] for x in doc['extensionsRequired']):
        raise ValueError('Use an uncompressed GLB with embedded PNG or JPEG textures.')
    if mode!='face':
        if doc.get('skins') or any('skin' in n for n in doc.get('nodes',[])):
            raise ValueError('An existing skeleton was detected. Supply the unrigged original or choose Face only.')
        if doc.get('animations'):raise ValueError('Body fitting needs a neutral mesh with no animation tracks.')
        if any(k.startswith(('JOINTS_','WEIGHTS_')) for m in doc['meshes'] for p in m['primitives'] for k in p['attributes']):
            raise ValueError('Joint indices or weights are present. Supply the unrigged original.')
    if mode!='body' and doc.get('extras',{}).get('mortalWorksFace'):
        raise ValueError('This character already has fitted face controls. Refit from the neutral source or Body.glb.')
    if not doc.get('meshes'):raise ValueError('The file contains no meshes')
    for m in doc['meshes']:
        for p in m['primitives']:
            if p.get('mode',4)!=4:raise ValueError('This fitter requires triangles')
            if 'POSITION' not in p.get('attributes',{}):raise ValueError('Missing point data')
            xyz=a.array(p['attributes']['POSITION'])
            if not len(xyz) or not np.isfinite(xyz).all():raise ValueError('Empty or nonfinite point data')
            if 'indices' in p:
                ids=a.array(p['indices'])
                if len(ids)%3 or ids.max()>=len(xyz):raise ValueError('Invalid triangle index')
            elif len(xyz)%3:raise ValueError('Incomplete triangle data')

def heal_normals(a):
    """Repair only invalid vectors. Prefer face area, then coincident or nearby healthy normals."""
    repairs=0
    for mesh in a.doc.get('meshes',[]):
        for p in mesh['primitives']:
            attr=p['attributes']
            if 'NORMAL' not in attr:continue
            n=a.array(attr['NORMAL']).astype('f4')
            r=np.linalg.norm(n,axis=1)
            bad=(abs(r-1.)>8.e-5)|(~np.isfinite(r))
            if not np.any(bad):continue
            v=a.array(attr['POSITION'])
            tri=(a.array(p['indices']) if 'indices' in p else np.arange(len(v))).reshape(-1,3)
            hit=tri[bad[tri].any(1)]
            area=np.cross(v[hit[:,1]]-v[hit[:,0]],v[hit[:,2]]-v[hit[:,0]])
            n[bad]=0.
            for col in hit.T:
                ok=bad[col];np.add.at(n,col[ok],area[ok])
            r=np.linalg.norm(n,axis=1)
            missing=(r<1.e-12)|~np.isfinite(r)
            n[~missing]/=r[~missing,None]
            if missing.any():
                if missing.all():raise ValueError('Mesh has no useful normals')
                valid=np.flatnonzero(~missing)
                _,nearest=cKDTree(v[valid]).query(v[missing])
                n[missing]=n[valid[nearest]]
            attr['NORMAL']=a.add_array(n,'VEC3')
            repairs+=int(bad.sum())
    return repairs

def trim(a):
    """Collect stale attributes left by world-space baking and lip separation.
    Skip assets with unfamiliar buffer references. Image payloads are copied byte for byte.
    """
    doc=a.doc
    ex=set(doc.get('extensionsUsed',[]))
    permitted=('KHR_materials_','KHR_texture_transform','KHR_lights_punctual','KHR_mesh_quantization',
               'EXT_texture_webp','KHR_texture_basisu','KHR_animation_pointer','KHR_mesh_primitive_restart')
    if any(not name.startswith(permitted) for name in ex):return
    refs=[];views=[]
    def take(obj,key,dest=refs):
        if key in obj:dest.append((obj,key))
    for m in doc.get('meshes',[]):
        for p in m['primitives']:
            take(p,'indices')
            for attrs in [p['attributes'],*p.get('targets',[])]:
                for k in attrs:take(attrs,k)
    for anim in doc.get('animations',[]):
        for s in anim['samplers']:take(s,'input');take(s,'output')
    for s in doc.get('skins',[]):take(s,'inverseBindMatrices')
    def packed(name,refs):
        keep=sorted(set(row[k] for row,k in refs))
        remap={x:i for i,x in enumerate(keep)}
        entries=[doc[name][i] for i in keep]
        for row,key in refs:row[key]=remap[row[key]]
        doc[name]=entries
        return entries
    accessors=packed('accessors',refs)
    for x in accessors:
        take(x,'bufferView',views)
        if 'sparse' in x:
            for k in ['indices','values']:take(x['sparse'][k],'bufferView',views)
    for img in doc.get('images',[]):take(img,'bufferView',views)
    selected=packed('bufferViews',views)
    blob=bytearray()
    for view in selected:
        pos=view.get('byteOffset',0)
        blob.extend(b'\0'*(-len(blob)%4))
        view['byteOffset']=len(blob)
        blob.extend(memoryview(a.blob)[pos:pos+view['byteLength']])
    a.blob=blob


def complete_tangent_frames(a):
    """Supply missing tangent frames only on normal-mapped indexed surfaces.

    Keep UV seams and existing tangents. Use corner angles as weights and
    project the result onto each normal's tangent plane. Mirrored charts use
    opposite signs. No changes to the original images or vertex indices.
    """
    doc=a.doc
    added=0
    def unit(rows):
        return rows/np.maximum(1.e-25,np.linalg.norm(rows,axis=1))[:,None]
    def dot(x,y):return np.einsum('ij,ij->i',x,y)
    for m in doc.get('meshes',[]):
        for p in m['primitives']:
            attrs=p['attributes']
            if 'TANGENT' in attrs or 'NORMAL' not in attrs or 'material' not in p:continue
            normal_map=doc['materials'][p['material']].get('normalTexture')
            if not normal_map:continue
            transform=normal_map.get('extensions',{}).get('KHR_texture_transform',{})
            name='TEXCOORD_'+str(transform.get('texCoord',normal_map.get('texCoord',0)))
            if name not in attrs:continue
            v=a.array(attrs['POSITION']).astype(np.float64)
            uv=a.array(attrs[name]).astype(np.float64)
            n=unit(a.array(attrs['NORMAL']).astype(np.float64))
            if not np.all(np.isfinite(uv)):raise ValueError('Invalid UV coordinates in normal map')
            tri=(a.array(p['indices']) if 'indices' in p else np.arange(len(v))).reshape(-1,3)
            tangents=np.zeros_like(v)
            bitangents=np.zeros_like(v)
            for first in range(0,len(tri),64000):
                ids=tri[first:first+64000]
                p0,p1,p2=(v[k] for k in ids.T)
                u0,u1,u2=(uv[k] for k in ids.T)
                d1=p1-p0
                d2=p2-p0
                a1,b1=(u1-u0).T
                a2,b2=(u2-u0).T
                det=a1*b2-a2*b1
                sign=np.where(abs(det)>1.e-16,np.sign(det),0.)[:,None]
                u=unit(d1*b2[:,None]-d2*b1[:,None])*sign
                b=unit(d2*a1[:,None]-d1*a2[:,None])*sign
                e0,e1,e2=unit(d1),unit(p2-p1),unit(-d2)
                for key,prev,nxt in zip(ids.T,(e2,e0,e1),(e0,e1,e2)):
                    weight=np.arccos(np.clip(-dot(prev,nxt),-1.,1.))[:,None]
                    np.add.at(tangents,key,weight*u)
                    np.add.at(bitangents,key,weight*b)
            tangents-=n*dot(n,tangents)[:,None]
            bad=dot(tangents,tangents)<1.e-15
            if np.any(bad):
                fallback=np.eye(3)[np.argmin(np.abs(n[bad]),axis=1)]
                tangents[bad]=np.cross(fallback,n[bad])
            t=unit(tangents)
            handedness=np.where(dot(np.cross(n,t),bitangents)<0.,-1.,1.)
            frame=np.column_stack((t,handedness)).astype('f4')
            if not np.isfinite(frame).all() or np.any(abs(dot(n,t))>1.e-5) or np.any(abs(dot(t,t)-1.)>1.e-5):
                raise ValueError('Tangent frame was degenerate')
            attrs['TANGENT']=a.add_array(frame,'VEC4')
            added+=len(v)
    return added
