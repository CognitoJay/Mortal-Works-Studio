"""One-pass local facial rig construction on a GLB copy."""
import copy, json, os, time
from collections import defaultdict
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from face_sdk import Asset,write_json,sha
from surface import extract,Frame,triangles,length,smooth
from landmarks import locate,annotate
from anatomy import classify
from vision import Locator
from raster import render
from solve import find_face,Field,add
from mouth import plan_opening,install as open_mouth,carry_lining
from eyes import discs,fused
from eyelid import build_lids
from organic import generate,hinge
from speech_anatomy import teeth_and_tongue,labiodental
from dentition import isolate
from aperture import known_lining,restore,recess,cavity_rows,authored,original_interior
from export_face import install,trim,target_names,add_clip
from topology import refine
from partition import separate_head
import performance
import inheritance

VERSION='1.0.0-dev'
SCHEMA=1
NATIVE={'blink.l':'eyeBlinkLeft','blink.r':'eyeBlinkRight','blinkl':'eyeBlinkLeft','blinkr':'eyeBlinkRight',
        'jaw open':'jawOpen','jawah':'jawOpen','jawopen':'jawOpen',
        'dimple smile':'smile','smile':'smile'}

def existing(a):
    mapping=defaultdict(dict)
    for mi,m in enumerate(a.doc['meshes']):
        for i,label in enumerate(target_names(m)):
            k=NATIVE.get(label.lower(),label)
            for pi,prim in enumerate(m['primitives']):
                target=prim['targets'][i]
                if 'POSITION' in target:
                    mapping[k][mi,pi]=dict(target)
    return mapping

def follow_parts(fields,parts,main,key,v,axes,s,f,pivot,split):
    notes=[]
    hair={(r['mesh'],r['primitive']) for r in f['evidence'].get('screens',[]) if r['role']=='facial hair'}
    owned={piece.part.key for rows in (split or {}).get('supply',{}).values() for piece in rows}
    for part in parts:
        if part is main or part.key in owned:continue
        label=part.label
        kind='hair' if part.key in hair else None
        if any(k in label for k in ('brow','eyebrow')):kind='brows'
        elif any(k in label for k in ('tongue','tooth','teeth','dental','fang','tusk','gums')):kind='oral'
        elif any(k in label for k in ('beard','mustache','moustache','stubble','goatee')):kind='hair'
        if not kind:continue
        q=s.frame.local(part.xyz)
        mx,my,half=f['mouth']
        x,y,z=q.T
        mask=(abs(x-mx)<54)&(y>my-49)&(y<35)&(z>f['nose'][2]-59.)
        ids=np.flatnonzero(mask)
        if not len(ids):continue
        to=part.local_axes(s.frame)
        if kind=='oral':
            if 'upper' in label:continue
            tongue='tongue' in label
            moving=np.ones(len(ids)) if 'lower' in label or tongue or np.max(y[ids])<my+1. else (y[ids]<my).astype(float)
            opening=hinge(q[ids],pivot,.157 if split else .087)*moving[:,None]
            add(fields,'jawOpen',part.key,len(q),ids,opening@to)
            for name,d in [('jawForward',[0,-.48,3.65]),('jawLeft',[3.29,-.61,0]),('jawRight',[-3.29,-.61,0])]:
                add(fields,name,part.key,len(q),ids,(moving[:,None]*d)@to)
            if tongue:
                tip=z[ids];scale=(tip-tip.min())/max(.5,np.ptp(tip))
                add(fields,'tongueOut',part.key,len(q),ids,(smooth(scale)[:,None]*[0.,-1.56,8.4])@to)
        else:
            isbrow=kind=='brows'
            near=np.flatnonzero((abs(v[:,0])<53)&(v[:,1]>my-50)&(v[:,1]<39)&(v[:,2]>f['nose'][2]-63))
            if len(near)<3:continue
            d,idx=cKDTree(v[near]).query(q[ids],k=3)
            mass=1./np.maximum(d,.06)**2
            mass/=mass.sum(1,keepdims=True)
            keep=smooth((21.-d[:,0])/14.)
            for name,refs in fields.items():
                if key not in refs or isbrow!=name.startswith('brow') or name.startswith('eye'):continue
                if not isinstance(refs[key],Field):continue
                sample=refs[key].at(near[idx.ravel()]).reshape(-1,3,3)
                values=(mass[:,:,None]*sample).sum(1)*keep[:,None]
                add(fields,name,part.key,len(q),ids,values@np.linalg.inv(axes)@to)
        notes.append(dict(mesh=part.mi,primitive=part.pi,kind=kind))
    return notes

def human(a,parts,s,f,out,keep,report,scene_parts=None):
    main=parts[f['globes']['owner']] if 'globes' in f else find_face(parts,s,f)
    primitive=a.primitive(*main.key)
    native=existing(a)
    v=s.frame.local(main.xyz)
    axes=main.local_axes(s.frame)
    use=inheritance.live_on_face(a,native,main.key,axes)
    opening_keys=inheritance.aperture_keys(a,main,axes,v,f)
    if 'jawOpen' in use and not opening_keys:use.discard('jawOpen')
    ni,mi,pi,v,partition=separate_head(a,main.ni,main.mi,main.pi,v,f,out,keep or 'globes' in f)
    key=mi,pi
    p=a.primitive(*key)
    tri=triangles(a,p)
    source=dict(mesh=int(mi),primitive=int(pi),rows=len(v),node=int(ni))
    report.update(source_face=source,partition=partition,original_keys=target_names(a.doc['meshes'][mi]))
    fields=defaultdict(dict)
    blinks=inheritance.blink_support(a,native,key,v,tri,axes,f)
    if blinks:report['blink_check']=blinks
    renew=[k for k,r in blinks.items() if r['invalid']]
    if renew:
        use.difference_update(renew)
        report['notes'].append('Source blink needs review. Its shape and original clips are preserved. New speech uses refitted eyelids.')
    if f['quality'].get('inferred'):
        report['notes'].append('Independent eyes found without a lip crease. Check the inferred mouth position before animating.')
    split=None
    manual=bool(f.get('manual',False))
    # Identity and expression keys are interpolated with every new corner.
    # Preserve an existing jaw or an authored mouth opening as-is.
    active_morph=bool(opening_keys)
    known=None
    if not keep and active_morph:
        known=known_lining(a,main,parts,s.frame,native,native.get('jawOpen',{}).get(main.key))
        if known is not None or ('JawAh' in report['original_keys'] and 'jawOpen' not in report['original_keys']):
            active_morph=False
            use.discard('jawOpen')
    edit=not keep and not active_morph
    teeth=None
    if edit:
        teeth=isolate(a,key,v,tri,f)
        if teeth:
            tri=teeth['triangles']
            report['existing_teeth']=dict(count=teeth['count'],mesh=mi,primitive=teeth['primitive'])
        from charts import close
        v,repair=close(a,key,v,tri,f)
        if repair:
            report['texture_edges']=repair
            report['notes'].append('Aligned tiny splits at matching texture edges on the face copy. Original UVs and skin weights are retained.')
    if edit:
        try:
            split=restore(v,tri,f,known) if known is not None else plan_opening(v,tri,s,f)
        except ValueError as error:
            # Refine only as needed. No broad remesh or smoothing of the source.
            try:
                if known is not None:
                    use.add('jawOpen')
                    raise error
                if f['quality']['strength']<.105 and 'paired_depth' not in f['quality'] and not manual:raise error
                v,tri,count=refine(a,key,v,tri,f)
                report['refinement_rows']=count
                split=plan_opening(v,tri,s,f)
            except ValueError as final:
                report['notes'].append(str(final))
        if split is not None and known is None and split['meta'].get('route')=='Interpolated surface crease' and len(split['up'])<26:
            # Sample a sparse lip curve more densely without changing the
            # silhouette, its source texture, or the rest of a low-poly head.
            # Retain the first usable route if the tighter pass cannot trace it.
            before=copy.deepcopy(p)
            accept=False
            try:
                from mouth import split_crossings,jaw_support
                refined,faces,count=refine(a,key,v,tri,f,step=1.64,passes=3,lips_only=True)
                if count:
                    cut=split_crossings(refined,faces,s,f)
                    candidate=jaw_support(cut['v'],cut['tri'],f,cut)
                    if len(candidate['up'])>len(split['up']) and candidate['width']>split['width']*.77:
                        split=candidate
                        report['refinement_rows']=report.get('refinement_rows',0)+count
                        accept=True
            except ValueError:
                pass
            finally:
                if not accept:
                    p.clear()
                    p.update(before)
        if split is not None:
            if 'rest_delta' in split and not teeth:
                recovered=original_interior(a,parts,main,s.frame,split['lip_guide'],split,fields)
                if recovered:report['existing_teeth']=recovered
            from oral_parts import inspect,inventory
            supply=inspect(parts,main,s.frame,split,split['v'])
            if supply:
                split['supply']=supply
                report['oral_parts']=inventory(supply)
            split['meta']['lining_depth']=13.35
            split['generate_interior']=True
            split['recovered_arch']=bool(teeth or 'incisors' in split)
            open_mouth(a,key,split,axes)
            v,tri=split['v'],split['tri']
            if 'rest_delta' in split:
                f=split['lip_guide']
                v=v+split['rest_delta']
                report['notes'].append('The input jaw is open. Speech uses a fitted resting position. Neutral restores the original opening.')
            report['mouth']=split['meta']
    if not split:
        report['mouth']=dict(route='Authored jaw' if 'jawOpen' in use else 'Closed surface')
        if 'jawOpen' not in use:report['notes'].append('The original lips stay connected. Jaw motion follows the surface.')
    oral=split
    if not keep and not split and known is None and active_morph:
        for entry in opening_keys:
            ref=entry['ref']
            oral=authored(v,tri,f,a.array(ref['POSITION'])@np.linalg.inv(axes))
            if oral:
                oral['meta']['key']=entry['label']
                break
        if oral:
            use.discard('jawOpen')
            report['mouth']=oral['meta']
            recovered=original_interior(a,parts,main,s.frame,f,oral,fields)
            if recovered:report['existing_teeth']=recovered
            from oral_parts import inspect,inventory
            supply=inspect(parts,main,s.frame,oral,v)
            if supply:
                oral['supply']=supply
                report['oral_parts']=inventory(supply)
            oral['generate_interior']=True
    if teeth and oral:oral['incisors']=v[teeth['rows']]
    pivot=generate(fields,key,v,axes,s,f,oral,skip=use)
    if oral and oral.get('generate_interior'):
        report['anatomy']=teeth_and_tongue(a,fields,key,v,axes,oral,f,pivot,has_upper='incisors' in oral)
    labiodental(fields,key,v,axes,oral,f,report.get('anatomy'))
    if teeth and split:
        cavity=cavity_rows(v,tri,f)
        if len(cavity):
            recess(fields,key,v,axes,cavity)
            report['existing_teeth']['cavity_rows']=len(cavity)
    if f['evidence'].get('eyeless'):
        eyes={side:dict(mode='No visible socket') for side in ('L','R')}
        for name in list(fields):
            if name.startswith(('eye','brow')):del fields[name]
        report['notes'].append('No orbital detail on the smooth mask. The mouth and cheek controls remain available.')
    elif 'globes' in f:
        from globes import animate
        eyes=animate(a,fields,parts,key,v,axes,s,f,keep,report)
    else:eyes=discs(fields,parts,key,v,tri,axes,s,f)
    if eyes and not keep:
        for name in ('eyeBlinkLeft','eyeBlinkRight'):
            if name not in report['original_keys'] and key in fields.get(name,{}):use.discard(name)
    if not eyes:
        eyes=fused(fields,key,v,axes,s,f,skip=use)
        for short,side in (('L','Left'),('R','Right')):
            if 'eyeBlink'+side in use:eyes[short]=dict(mode='Authored blink')
        if edit or (renew and not keep):build_lids(a,fields,parts,key,v,axes,s,f,eyes)
        if any(x.get('eye_paint') for x in eyes.values()):
            report['notes'].append('Low detail in the painted eyes. Fitted a movable pair over the original surface. Choose Original under Eye appearance to retain the paint.')
        if any('painted' in x['mode'] for x in eyes.values()):
            report['notes'].append('Fitted lids cover painted eyes. Gaze shifts the painted detail within each socket.')
        if any('Fused' in x['mode'] for x in eyes.values()):
            report['notes'].append('Fused eye detail moves with the surface. Review closure and gaze in profile.')
    for short,side in (('L','Left'),('R','Right')):
        if 'eyeBlink'+side in use:eyes.setdefault(short,{})['mode']='Authored blink'
    report['eyes']=eyes
    from stability import stabilize
    if split is not None and split.get('preserve_surface'):
        # Artist-supplied contacts can differ slightly at rest. Anchor the
        # corrected lip pairs before constraining the surrounding one-ring.
        from speech_anatomy import seal
        report['seal']=seal(fields,key,v,axes,split)
    if split and 'rest_delta' in split:
        from parted import rebase
        rebase(fields,key,split,axes)
        v=split['source_view']
    report['stability']=stabilize(fields,key,v,tri,axes,split)
    if split is not None:
        from speech_anatomy import seal
        result=seal(fields,key,v,axes,split)
        if 'seal' in report:report['seal']['after']=result['after']
        else:report['seal']=result
    elif oral:
        np.savez_compressed(out/'Contact.npz',mesh=mi,primitive=pi,upper=oral['up'],lower=oral['below'])
    report['followers']=follow_parts(fields,scene_parts or parts,main,key,v,axes,s,f,pivot,oral)
    if split is not None:
        carry_lining(fields,key,split)
        np.savez_compressed(out/'Lips.npz',mesh=mi,primitive=pi,upper=split['up'],lower=split['below'],
                            lining=split['lining'][1],lining_rows=split['rail_indices'],source_a=split['source_a'],
                            source_b=split['source_b'],ratio=split['ratio'])
    bridges=inheritance.follow_jaws(a,key,v,axes,oral,opening_keys,fields,report.get('anatomy'))
    if bridges:report['legacy_jaws']=bridges
    inherited=[]
    for k,refs in existing(a).items():
        if k not in use:continue
        if k!='jawOpen' and inheritance.is_opening(k):continue
        if k in fields or k.startswith(('eyeBlink','jawOpen','mouth','brow','eyeLook','noseSneer','cheek','tongueOut')):
            for key2,ref in refs.items():fields[k][key2]=ref
            inherited.append(k)
    report['reused']=inherited
    return fields

def measure(parts,profile,forward,up,detector):
    from profile_view import animal_guides,animal_first
    from orientation import carriers,working_view,restore,FLIP
    def search(surfaces,vertical):
        initial=profile=='animal' or (profile=='auto' and animal_first(surfaces,forward,vertical))
        if initial:
            measured=animal_guides(surfaces,forward,vertical,profile=='animal')
            if measured or profile=='animal':return measured
        if detector is None:
            with Locator() as local:found=locate(surfaces,local,forward,vertical)
        else:found=locate(surfaces,detector,forward,vertical)
        if found:return classify(surfaces,found,profile)
        if profile=='auto' and not initial:return animal_guides(surfaces,forward,vertical,False)
    from assembly import find as hardware,inspect
    from globes import find as spheres
    # A material slot may contain the whole cast of separate islands,
    # including a cranium, sockets, lenses and an independent jaw.
    inspectable=any(35<len(p.xyz)<=165000 for p in parts)
    pieces=inspect(parts,profile=='robot') if (inspectable or profile=='robot') and profile!='animal' else []
    assembly=hardware(parts,forward,up,profile=='robot',pieces) if profile in ('auto','robot') else None
    if not assembly and pieces and profile in ('auto','monster','human'):
        assembly=spheres(parts,pieces,forward,up,profile)
    result=assembly
    if not result and forward==up=='auto':
        from portrait_scan import search as portrait
        if detector is None:
            with Locator() as local:result=portrait(parts,local,profile)
        else:result=portrait(parts,detector,profile)
    if not result and forward==up=='auto':
        for basis,reason,score in carriers(parts):
            try:
                aligned=working_view(parts,basis)
                if reason=='fin plane' and profile in ('animal','auto'):
                    proposal=animal_guides(aligned,'+Z','+Y')
                else:proposal=search(aligned,'+Y')
            except ValueError:proposal=None
            if proposal:
                result=restore(parts,*proposal,basis,reason,score)
                break
    if not result:result=search(parts,up)
    if not result and forward==up=='auto' and profile!='animal':
        # Lighting on the opposite cheek can reveal a brow or lower
        # tusk on a baked mirror copy with no negative node scale.
        reflected=search(working_view(parts,FLIP),up)
        if reflected:result=restore(parts,*reflected,FLIP,'opposite lighting',0.)
    if not result:raise ValueError('No stable face was detected. Check orientation or use a profile override.')
    return result

def rig(src,out,keep=False,profile='auto',guide=None,forward='auto',up='auto',progress=None,detector=None,
        eye_finish=None,iris=None):
    start=time.perf_counter()
    out=Path(out);out.mkdir(exist_ok=True,parents=True)
    if (out/'Face.glb').exists():raise ValueError("Choose a fresh output directory.")
    def stage(at,label):
        if progress:progress(at,label)
    stage(9,'Reading surfaces and existing controls')
    a=Asset(src)
    if a.doc.get('extras',{}).get('mortalWorksFaceBuild'):
        raise ValueError('This file is already fitted. Reopen its Face.mwface project or refit the original.')
    from accessories import isolate,refine as layers
    scene_parts=extract(a)
    parts,screens=isolate(scene_parts,guide)
    stage(22,'Finding the head and aligning the face')
    if guide:
        if a.source_sha!=guide['source_sha256']:raise ValueError('Guides refer to a different source.')
        frame=Frame.load(guide['frame']);f=copy.deepcopy(guide['features'])
        f['manual']=True
        survey=render(parts,frame)
        from corrections import geometry,reproject
        geometry(f)
        reproject(survey,f)
    else:
        try:result=measure(parts,profile,forward,up,detector)
        except ValueError:
            if not screens:raise
            parts,screens=scene_parts,[]
            result=measure(parts,profile,forward,up,detector)
        survey,f=result
        if profile=='auto' and f['profile']=='animal':
            from oral_parts import outer_surface
            skin=outer_surface(parts)
            if skin:
                try:prior=measure(skin,profile,forward,up,detector)
                except ValueError:prior=None
                if prior and prior[1]['profile']=='human' and 'globes' not in prior[1]:
                    view,f=prior
                    survey=render(parts,view.frame)
                    f['evidence']['behind_mouth']=True
        extras=layers(a,parts,survey,f)
        if extras:
            blocked={(r['mesh'],r['primitive']) for r in extras}
            under=[p for p in parts if p.key not in blocked]
            if under:
                try:clean=measure(under,profile,forward,up,detector)
                except ValueError:clean=None
                if clean and clean[1]['profile']==f['profile']:
                    survey,f=clean
                    parts=under
                    screens=screens+extras
        if screens:f['evidence']['screens']=screens
        frame=survey.frame
    if f['evidence'].get('additional_faces'):raise ValueError('Multiple faces detected. Isolate one character before fitting.')
    if not guide and f['profile'] in ('human','monster') and 'globes' not in f:
        from eyes import has_orbital_detail
        if not has_orbital_detail(survey,f) and not any(k.startswith('eye') for k in existing(a)):
            f['evidence']['eyeless']=True
    if eye_finish is not None:f['eye_finish']=eye_finish
    if iris is not None:f['iris']=iris
    if f.get('eye_finish','auto') not in ('auto','source','fit'):raise ValueError('Unknown eye finish.')
    if f.get('iris','auto') not in ('auto','slate','umber','gold','hazel','blue'):raise ValueError('Unknown iris color.')
    from corrections import geometry
    geometry(f)
    stage(43,'Tracing lip and eyelid boundaries')
    annotate(survey,f,out/'Guides.png')
    Image.fromarray(survey.rgb).save(out/'Reference.png')
    record=dict(source_sha256=a.source_sha,frame=frame.record(),features=f)
    write_json(out/'Guides.json',record)
    report=dict(version=VERSION,source_sha256=a.source_sha,profile=f['profile'],notes=[],keep_topology=keep,
                detection=f['method'],confidence=f['confidence'],quality=f['quality'])
    if screens:
        report['screens']=screens
        report['notes'].append('Measured behind separate accessories. Review the fit with your original layers visible.')
    if f['profile']=='robot' and 'assembly' in f:
        from assembly import assemble
        fields=assemble(a,parts,survey,f,out,keep,report)
    elif f['profile']=='robot':
        from mechanism import mechanical
        fields=mechanical(a,parts,survey,f,out,keep,report)
    elif f['profile']=='animal':
        from muzzle import animal
        fields=animal(a,parts,survey,f,out,keep,report)
    else:
        fields=human(a,parts,survey,f,out,keep,report,scene_parts)
    if any(isinstance(eye,dict) and eye.get('iris') and not eye.get('eye_paint') for eye in report['eyes'].values()):
        report['notes'].append('Fitted moving irises over the sculpted sockets. Choose Original in eye options to keep their original appearance.')
    fields={k:r for k,r in fields.items() if r}
    if not fields:raise ValueError('No reliable facial movement was found.')
    stage(71,'Writing expressions and shading normals')
    from interchange import complete
    report['interchange']=complete(a)
    if report['interchange']['generated_uv_sets']:
        report['notes'].append('A material lacked UV coordinates. The copy uses a projected texture mapping for those slots.')
    bindings=inheritance.allocate(a,fields)
    report['bindings']=bindings
    active,normals=install(a,fields,bindings)
    controls=sorted(fields)
    report.update(controls=controls,normal_rows=normals)
    import studio_format
    compact=studio_format.compact(a,active,controls,bindings)
    report['studio']=compact
    stage(85,'Adding motion tests and checking the export')
    sequences={}
    for name,values in performance.clips(controls).items():
        actual=add_clip(a,active,name,values)
        if actual:sequences[actual]=values
    clips=list(sequences)
    report['clips']=clips
    report['status']='Review guided fit' if guide else 'Review automatic fit'
    extras=a.doc.setdefault('extras',{})
    actor=extras.get('mortalWorksBody',{}).get('actor') or extras.get('mortalWorksFace',{}).get('actor') or Path(src).stem
    meta=dict(schema=4,actor=actor,source=a.source_sha,controls=compact['controls'],channels=controls,clipNames=clips,
              landmarks=studio_format.markers(a,scene_parts,survey,f),composition='Normalize vowels, then apply closure. Opposing gaze cancels.',
              source_face=report['source_face'],status=report['status'],eyes=report['eyes'],bindings=bindings)
    if 'mortalWorksFace' in extras:extras['originalMortalWorksFace']=extras['mortalWorksFace']
    extras.update(mortalWorksFace=meta,mortalWorksFaceBuild=dict(schema=SCHEMA,version=VERSION,frame=frame.record(),profile=f['profile']))
    extras['mortalWorksFaceBuild']['frame']=dict(origin=frame.origin.tolist(),axes=frame.axes.tolist(),scale=float(frame.scale))
    # Keep enough geometry to reopen a detached GLB without storing a path,
    # recording or transcript. Re-fitting still requires the original mesh.
    extras['mortalWorksFaceBuild']['features']=json.loads(json.dumps(f,default=lambda v:v.tolist(),allow_nan=False))
    extras['mortalWorksFaceBuild']['keep_topology']=bool(keep)
    trim(a)
    if not keep and not a.doc.get('skins'):
        from bust import apply as support_bust
        support=support_bust(a,frame,f,report['source_face'])
        if support:
            report['bust']=support
            report['notes'].append('Added a weighted head and stationary base to the unskinned bust. Choose Follow speech to animate the head.')
            extras['mortalWorksFaceBuild']['bust']=support
    from head_motion import identify
    gesture=identify(a,frame,f,report['source_face'],scene_parts)
    if gesture:report['gesture']={k:gesture[k] for k in ('kind','nodes','name','support','wear') if k in gesture}
    temp=out/'Face.glb.partial'
    a.save(temp)
    check=Asset(temp,readonly=True)
    saved=check.doc['extras']['mortalWorksFace']
    if saved['channels']!=controls or saved['controls']!=compact['controls']:raise RuntimeError('Saved controls failed readback.')
    report['output_sha256']=check.source_sha
    from speech_check import evaluate
    stage(97,'Checking the saved speech shapes')
    report['speech_check']=evaluate(check,frame,out,report)
    del check
    if sha(src)!=a.source_sha:raise RuntimeError('The input changed during fitting.')
    os.replace(temp,out/'Face.glb')
    report['seconds']=round(time.perf_counter()-start,3)
    write_json(out/'Report.json',report)
    from acting_motion import catalog
    project=dict(version=SCHEMA,actor=actor,rig='Face.glb',rig_sha256=report['output_sha256'],source=str(Path(src).resolve()),actions=catalog(a),
                 controls=controls,values={k:0. for k in controls},presets=performance.library(controls),
                 guides=record,sequences=sequences,profile=f['profile'],keep_topology=keep,report='Report.json',bindings=bindings,
                 studio={k:compact[k] for k in ('controls','recipes')})
    if gesture:project['gesture']=gesture
    from corrections import validate
    validate(project,a)
    write_json(out/'Face.mwface',project)
    stage(100,'Ready to review')
    return report
