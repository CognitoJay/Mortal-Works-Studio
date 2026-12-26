"""Blacksite dispatch for R12 plus the separate, checked Face installation.
The native worker owns the job lifecycle, body fitting and GLB preview schema.
Only the new facial solver runs in a second interpreter.
"""
from pathlib import Path
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import time

STUDIO = Path(sys.executable).resolve().parents[1]
FACE = STUDIO/'Face'
MANIFEST = 'e7c72fcd1cce53bc5174723998f7ba0e2bfd995e2a04f3a00df1298b5ee4e24e'
spec = importlib.util.spec_from_file_location('native_studio', STUDIO/'Engine'/'studio_worker.py')
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)
original = native.work


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def document(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def runtime():
    index = FACE/'Checksums.sha256'
    if not index.is_file() or digest(index) != MANIFEST:
        raise ValueError('This version of Mortal Works Face is missing or changed. Verify the Studio installation.')
    sums = {line[66:]: line[:64] for line in index.read_text(encoding='utf-8-sig').splitlines()}
    for name in ['Runtime/python.exe', 'Runtime/python313._pth', 'Engine/cli.py', 'Engine/jobs.py',
                 'Engine/builder.py', 'Engine/studio_format.py', 'Engine/performance.py']:
        if digest(FACE/name) != sums[name]:
            raise ValueError('Face needs repair. Run Verify Studio in the Studio folder.')
    return FACE/'Runtime'/'python.exe'


def run_face(job, args):
    command = [runtime(), '-B', '-X', 'utf8', FACE/'Engine'/'cli.py', *args]
    log = job/'face.log'
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', MW_STUDIO_ROOT=str(STUDIO))
    with log.open('xb') as stream:
        with subprocess.Popen(command, env=env, cwd=job, stdin=subprocess.DEVNULL, stdout=stream,
                              stderr=subprocess.STDOUT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as process:
            try:
                deadline = time.monotonic()+1800
                last = ''
                while process.poll() is None:
                    native.checkpoint(job)
                    if time.monotonic() > deadline:
                        raise TimeoutError('Face timed out. Check face.log in the job folder.')
                    time.sleep(.15)
                    lines = log.read_text(encoding='utf-8', errors='replace').splitlines()
                    stage = next((s.strip() for s in reversed(lines) if s.partition('%')[0].strip().isdigit() and '%' in s), '')
                    if stage and stage != last:
                        print('Face  '+stage, flush=True)
                        last = stage
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait()
    if process.returncode:
        lines = log.read_text(encoding='utf-8', errors='replace').splitlines()
        reason = next((s for s in reversed(lines) if 'Error:' in s or s.startswith('Failed')), 'See face.log for details.')
        raise ValueError('Face could not finish. '+reason[:380])
    native.checkpoint(job)


def tag(config, glb, meta=None):
    from launch_preview import metadata
    extras = (meta or metadata(glb)).get('extras', {})
    build = extras.get('mortalWorksFaceBuild')
    if not isinstance(build, dict) or build.get('schema') != 1:
        return config
    facial = extras['mortalWorksFace']
    config.update(face_solver='Mortal Works Face', face_version=build.get('version', ''),
                  face_channels=facial.get('channels', []), face_profile=build.get('profile', 'auto'))
    # Supply the exact fit frame to the camera. Older previews estimate the
    # head at 92.5 percent of a standing human's height, even for quadrupeds.
    try:
        import numpy as np
        f = build['frame']
        q = build['features']
        origin, axes = np.array(f['origin'],float), np.array(f['axes'],float)
        unit = float(f['scale'])
        height = float(config['frame']['height'])
        if (origin.shape==(3,) and axes.shape==(3,3) and np.isfinite(origin).all()
                and np.allclose(axes.T@axes, np.eye(3), atol=.0001) and np.linalg.det(axes)>.99
                and .000015 < unit/height < .15):
            animal = build.get('profile')=='animal'
            nose, chin, lip = [np.array(q[k],float) for k in ['nose','chin','mouth']]
            span = max(147., float(nose[2])*1.6) if animal else max(147.,64.-float(chin[1])+17.)
            focus = [0.,float(lip[1])*.035,float(nose[2])*.18] if animal else [0.,min(4.,max(-13.,(float(chin[1])+55.)*.5)),-3.]
            pivot = origin+unit*(axes@np.array(focus))
            if np.isfinite(pivot).all() and .0 < span <= 300. and np.linalg.norm(pivot-config['frame']['center']) < 3*height:
                config['portrait'] = dict(pivot=pivot.tolist(),axes=axes.tolist(),unit=unit,span=span,
                                         origin=origin.tolist(),chin=chin.tolist(),nose=nose.tolist(),lip=lip.tolist(),animal=animal)
    except (KeyError, TypeError, ValueError, IndexError, OverflowError, ZeroDivisionError):
        pass
    adjacent = glb.with_suffix('.mwface')
    if adjacent.is_file() and adjacent.stat().st_size <= 128*1024*1024:
        try:
            link = document(adjacent)
            if link.get('rig_sha256') == config['sha256'] and link.get('rig') == glb.name:
                config['face_project'] = str(adjacent)
                clip = link.get('selected')
                if link.get('timing') == 'Timing.json' and clip in config['clips']:
                    config['voice_clip'] = clip
                    if link.get('audio') == 'Preview.wav':
                        wav = glb.parent/'Preview.wav'
                        if wav.is_file() and wav.resolve().parent == glb.resolve().parent and digest(wav) == link.get('audio_sha256'):
                            config.update(voice_wav=str(wav), voice_sha256=link['audio_sha256'])
                        else:
                            config['voice_warning'] = 'Recording missing or changed. Playing the motion silently.'
                details = adjacent.parent/'Report.json'
                if details.is_file() and details.stat().st_size < 4*1024*1024:
                    report = document(details)
                    if report.get('output_sha256') == config['sha256']:
                        config['speech_check'] = report.get('speech_check', {})
        except (OSError, ValueError, AttributeError):
            pass
    return config


def bound(doc):
    return any('skin' in node and 'mesh' in node and doc['skins'][node['skin']].get('joints')
               for node in doc.get('nodes', []))


def checked_model(job, src, req):
    """Inspect the rest source before a body worker can convert a skinned FBX."""
    from launch_preview import metadata
    import intake04
    if src.suffix.lower() in ('.glb', '.vrm'):
        doc = metadata(src)
        return src, doc
    print('Checking existing skeletons before fitting')
    protected = job/'Existing.glb'
    intake04.run_blender((FACE/'Engine/convert.py').resolve(), [src, protected, '--bound-only'], job)
    info = document(protected.with_suffix('.intake.json'))
    if not info.get('armatures'):
        return src, {}
    doc = metadata(protected)
    if not bound(doc):
        raise ValueError('An armature was detected but did not survive conversion. Import a skinned GLB instead.')
    return protected, doc


def save_editable(job, report, model):
    import intake04
    print('Making an editable Blender copy')
    try:
        path = job/'Result'/'Editable.blend'
        path.parent.mkdir(exist_ok=True)
        intake04.run_blender('edit_blend.py', [model, path], path.parent)
        report['editable'] = str(path)
    except Exception as exc:
        report['blenderProblem'] = str(exc)


def keep_body(job, req, glb):
    summary = {'body':str(glb), 'status':'Kept the existing skeleton and skin weights.'}
    if req.get('blender'):
        save_editable(job, summary, glb)
    data = native.describe(job, glb, summary, req)
    data['preserved_body'] = True
    return data


def garment_pass(job, req, model, preserve):
    import sys
    import importlib.util
    source = req.get('garment_source', '')
    # An assembled outfit still uses the protected original path. Attaching
    # a second, separate garment creates a new GLB after that path finishes.
    if preserve:
        body = model
        data = keep_body(job, req if not source else dict(req, blender=False), model)
    else:
        data = original(job, req if not source else dict(req, blender=False))
        body = Path(data['result'])
    if not source:
        if preserve:
            data['status'] = 'Existing skin preserved. Choose Add garment GLB to attach a new layer.'
        elif not data.get('garments', {}).get('surfaces'):
            data['status'] = 'Body fitted. No separate clothing detected. Fused surfaces share the skin.'
        data['clothing_only'] = True
        return data
    spec = importlib.util.spec_from_file_location('clothing', Path(__file__).with_name('clothing.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    print('Projecting the garment onto the existing skin')
    result = job/'Result'/'Dressed.glb'
    rows = module.attach(body, source, result)
    summary = {'body':str(body), 'status':'New garment bound. Review the fit during motion.'}
    if req.get('blender'):save_editable(job, summary, result)
    config = tag(native.describe(job, result, summary, req), result)
    config.update(clothing_only=True, attached=rows, preserved_body=preserve)
    return config


def route(job, req):
    mode = req['mode']
    if mode == 'inspect':
        data = original(job, req)
        return tag(data, Path(data['result']))
    if mode not in ('both', 'face', 'body'):
        return original(job, req)
    import rig, intake04
    from launch_preview import metadata
    src = Path(req['source']).resolve()
    if src.suffix.lower() not in ('.glb', '.fbx', '.blend') or not src.is_file():
        raise ValueError('Choose the original GLB, FBX or Blender model.')
    signature = digest(src)
    if req.get('expected') and signature != req['expected']:
        raise ValueError('The model changed. Reopen the current source before fitting.')
    req['source_signature'] = signature
    model, doc = checked_model(job, src, req)
    # Only the application-generated, 24-joint Creator snapshot takes the
    # original R12 extension path. Never infer creator status from a filename.
    native_input = req.get('creator') and doc.get('asset', {}).get('generator') == 'Mortal Works Genesis' and not doc.get('extras', {}).get('mortalWorksBody')
    preserve = not native_input and bound(doc)
    if not preserve and doc.get('skins') and not native_input:
        raise ValueError('An unassigned skeleton was found. Check the skin and open a bound GLB.')
    if mode == 'body':
        if req.get('clothing_only'):return garment_pass(job, req, model, preserve)
        if preserve:
            return keep_body(job, req, model)
        return original(job, req)
    body = None
    base = None
    if mode == 'both':
        request = dict(req, mode='body', blender=False, pictures=None)
        if req.get('garment_source'):
            base = garment_pass(job, request, model, preserve)
            base['clothing_only'] = False
            req['source'] = request['source']
        elif preserve:
            print('Keeping the existing body, clothing and motion')
            base = keep_body(job, request, model)
        else:
            base = original(job, request)
            req['source'] = request['source']
        body = Path(base['result'])
        model = body
        doc = metadata(body)
    elif preserve:
        body = model
    native.checkpoint(job)
    try:
        final = add_face(job, req, src, signature, model, doc, body)
        if base and 'attached' in base:
            final.update(attached=base['attached'], preserved_body=preserve, clothing_only=False)
            final['fit_source']['garment_source'] = req['garment_source']
        return final
    except native.Cancelled:
        raise
    except Exception as error:
        # Failed facial fitting never invalidates a completed body pass.
        if not base or digest(src) != signature or digest(body) != base['sha256']:
            raise
        import traceback
        traceback.print_exc()
        message = str(error)[:550] or type(error).__name__
        base.update(face_error=message, status='Body saved. Face needs review.', body_path=str(body))
        base['notes'] = [message] + list(base.get('notes', []))
        if req.get('blender'):
            edit = {}
            save_editable(job, edit, body)
            base['blender'] = edit.get('editable', '')
            if edit.get('blenderProblem'):
                base['blenderProblem'] = edit['blenderProblem']
        return base


def add_face(job, req, src, signature, model, doc, body):
    from launch_preview import metadata
    out = job/'Result'/'Performance'
    profile = req.get('profile', 'auto')
    if profile == 'auto':
        profile = doc.get('extras', {}).get('mortalWorksBody', {}).get('profile', 'auto')
    args = [model, '--out', out, '--profile', profile]
    if req.get('keep') or (req.get('marks') or {}).get('preserve_topology'):
        args.append('--keep')
    print('Starting Mortal Works Face')
    run_face(job, args)
    final = out/'Face.glb'
    report = document(out/'Report.json')
    if digest(src) != signature or digest(final) != report['output_sha256']:
        raise ValueError('The source or fitted GLB changed during the job. Reopen the source.')
    face_doc = metadata(final)
    if bound(doc):
        if [s['joints'] for s in doc['skins']] != [s['joints'] for s in face_doc.get('skins', [])]:
            raise ValueError('Face changed the body rig. The original is still available.')
        prior = [a.get('name') for a in doc.get('animations', [])]
        if prior != [a.get('name') for a in face_doc.get('animations', [])][:len(prior)]:
            raise ValueError('The original actions could not be preserved.')
    summary = {'status':report['status'], 'face':report}
    if body:
        summary['body'] = str(body)
    if req.get('pictures'):
        from picture_job import animate
        return animate(job, req, final, native.describe, native.publish, summary)
    if req.get('blender'):
        save_editable(job, summary, final)
    print('Indexing the facial controls and body motion')
    data = tag(native.describe(job, final, summary, req), final, face_doc)
    if not data.get('face_project') or not data.get('controls'):
        raise ValueError('The fit did not return a compatible Face project. Review the fit report.')
    data['preserved_body'] = bool(body and (body == src or body == job/'Existing.glb'))
    return data


if __name__ == '__main__':
    native.work = route
    sys.exit(native.execute(Path(sys.argv[1])))
