"""Mortal Works Face. Run the same jobs as the desktop without a visible editor."""
import argparse,sys,json,traceback
from pathlib import Path
from jobs import fit,load_project,read,speech_take,reuse_take,save,refit,board,import_pose
from vision import Locator

def print_stage(at,message):
    print(f'  {at:3}%  {message}',flush=True)

def main():
    ap=argparse.ArgumentParser(prog='Auto Face',description='Fit expressive faces and speech to a copy of your model.')
    ap.add_argument('source',type=Path,nargs='*',help='Character files or one Face.mwface project')
    ap.add_argument('--profile',choices=['auto','human','monster','robot','animal'],default='auto')
    ap.add_argument('--forward',default='auto',help='auto, +X, -X, +Y, -Y, +Z or -Z')
    ap.add_argument('--up',default='auto')
    ap.add_argument('--keep',action='store_true',help='Preserve the original vertices and indices.')
    ap.add_argument('--eye-finish',choices=['auto','source','fit'],help='Automatic irises for unpainted sockets, original appearance, or fitted irises for fused eyes.')
    ap.add_argument('--iris',choices=['auto','slate','umber','gold','hazel','blue'],help='Color for new irises.')
    ap.add_argument('--studio-body',action='store_true',help='Fit a new body and clothes via the local Studio app first. Retains an existing skin.')
    ap.add_argument('--studio',action='store_true',help='Open the resulting take with synchronized preview audio in local Studio R12.')
    ap.add_argument('--blacksite',action='store_true',help='Link to the local R12 installation with its verified Blacksite interface. Implies --studio.')
    ap.add_argument('--blend',action='store_true',help='Also build a Blender scene with a 3D control board and speech handles.')
    ap.add_argument('--scene',default='',help='Optional .blend scene name or number, starting at one.')
    ap.add_argument('--guides',type=Path,help='An edited Guides.json for this mesh')
    ap.add_argument('--out',type=Path,help='Empty folder for one new fit')
    ap.add_argument('--wav','--audio',type=Path,help='Local recording for offline speech timing')
    ap.add_argument('--speech-run',type=Path,help='Use the recording and sample timings in a Mortal Works Speech run folder.')
    ap.add_argument('--text',help='English dialogue or a verbatim transcript of the WAV')
    ap.add_argument('--transcript',type=Path,help='UTF-8 text file')
    ap.add_argument('--list-voices',action='store_true',help='List installed English desktop voices and exit.')
    ap.add_argument('--voice',help='Render the text locally with an installed Windows voice. Use default or a full name from --list-voices.')
    ap.add_argument('--voice-rate',type=int,default=0,help='Windows voice speed from -10 to 10. Zero is normal.')
    ap.add_argument('--cues',type=Path,help='JSON, CSV, TSV, TextGrid, SRT or VTT. Can be paired with --audio.')
    ap.add_argument('--take',type=Path,help='Perform the sound and edited timing from another saved Dialogue.mwface.')
    ap.add_argument('--delivery',choices=['natural','mouth','warm','intent','pose'],help='Defaults to natural, or pose when importing an expression.')
    action=ap.add_mutually_exclusive_group()
    action.add_argument('--motion',help='Play the transform tracks of a named body action during speech.')
    action.add_argument('--gestures',dest='motion',action='store_const',const='@speech',help='Generate head nods and turns from speech timing on compatible rigs.')
    ap.add_argument('--motion-mode',choices=['fit','cycle'],help='Stretch the action once, or repeat a seamless loop.')
    ap.add_argument('--fps',type=int,help='Dialogue keys per second, plus exact contact samples')
    ap.add_argument('--flow',type=float,help='Coarticulation smoothing from 0 to 2')
    ap.add_argument('--speed',type=float,default=1.)
    ap.add_argument('--strength',type=float)
    ap.add_argument('--pose',type=Path,help='Pose.json or a JSON weight dictionary to export')
    args=ap.parse_args()
    if args.list_voices:
        import local_voice
        try:
            for v in local_voice.voices():print(v['name'],v['culture'])
        except (ValueError,OSError) as error:
            print(error,file=sys.stderr)
            return 1
        return 0
    if not args.source:ap.error('Choose a model or a Face project.')
    if args.speech_run:
        if args.wav or args.cues:ap.error('--speech-run includes both the audio and timing file.')
        from cue_sheet import speech_run
        try:args.wav,args.cues=speech_run(args.speech_run)
        except (ValueError,OSError) as error:ap.error(str(error))
    if args.voice and (args.wav or args.cues or not (args.text or args.transcript)):ap.error('--voice needs text or a transcript without a recording or timing sheet.')
    if not -10<=args.voice_rate<=10 or (args.voice_rate and not args.voice):ap.error('Choose an installed voice and a rate from -10 to 10.')
    if args.speed!=1. and args.voice:ap.error('Use --voice-rate with an installed voice.')
    if len(args.source)>1 and (args.out or args.guides):ap.error('Choose one source with --out or --guides.')
    if args.blacksite:args.studio=True
    if len(args.source)>1 and args.studio:ap.error('Open one Studio session at a time with --studio.')
    if args.forward not in ['auto','+X','-X','+Y','-Y','+Z','-Z'] or args.up not in ['auto','+X','-X','+Y','-Y','+Z','-Z']:
        ap.error('Invalid orientation. For a negative direction use --forward=-Z.')
    if args.text and args.transcript:ap.error('Use --text or --transcript once.')
    if args.cues and (args.transcript or args.text):ap.error('Use explicit cues separately from automatic timing.')
    if args.wav and not args.wav.is_file():ap.error('The recording could not be found.')
    if args.take and (args.wav or args.text or args.transcript or args.cues or args.voice or args.speed!=1.):
        ap.error('--take uses the saved sound and its timing. Remove the other speech inputs.')
    if args.take and not args.take.is_file():ap.error('Choose a saved Dialogue.mwface with --take.')
    if args.motion and not (args.wav or args.text or args.transcript or args.cues or args.take):ap.error('--motion or --gestures requires speech or a timed cue sheet.')
    failed=0
    detector=None
    try:
        for source in args.source:
            try:
                print(source,flush=True)
                if source.suffix.lower()=='.mwface':
                    path,p,rig=load_project(source)
                    result=dict(project=str(path),file=str(rig),message='Opened project')
                    if args.guides or args.eye_finish or args.iris:
                        edit=read(args.guides)['features'] if args.guides else {}
                        if args.eye_finish:edit['eye_finish']=args.eye_finish
                        if args.iris:edit['iris']=args.iris
                        result=refit(path,edit,print_stage)
                else:
                    if detector is None:detector=Locator()
                    result=fit(source,args.profile,args.keep,args.forward,args.up,
                               read(args.guides) if args.guides else None,args.out,print_stage,detector,scene=args.scene,studio_body=args.studio_body,
                               eye_finish=args.eye_finish,iris=args.iris)
                print(result['message'],'\n ',result['file'])
                # Validate against the matching input, before adding a speech
                # track changes the GLB's digest. Keep the expression editable.
                pose=import_pose(result['project'],args.pose) if args.pose else None
                if args.wav or args.text or args.transcript or args.cues or args.take:
                    options=dict(wav=str(args.wav) if args.wav else '',cues=str(args.cues) if args.cues else None,
                                 style=args.delivery or ('pose' if pose else None),fps=args.fps,flow=args.flow,
                                 motion=args.motion,motion_mode=args.motion_mode,
                                 text=args.transcript.read_text(encoding='utf-8-sig') if args.transcript else (args.text or ''),
                                 speed=args.speed,strength=args.strength,voice=args.voice,voice_rate=args.voice_rate)
                    options={k:v for k,v in options.items() if v is not None}
                    if pose:
                        options.update(base=pose['values'],editable_values=pose['values'],editable_mixed=pose['mixed_pose'],
                                       studio_values=pose['studio_values'])
                    if args.take:result=reuse_take(result['project'],args.take,options,print_stage)
                    else:result=speech_take(result['project'],options,print_stage)
                    print(result['message'],'\n ',result['file'])
                if pose:
                    result=save(result['project'],pose['values'],composed=pose['mixed_pose'],studio=pose['studio_values'])
                    print(result['message'],'\n ',result['file'])
                if args.studio:
                    from studio_player import launch
                    request=dict(project=result['project'],blacksite=args.blacksite)
                    if pose and not (args.wav or args.text or args.transcript or args.cues or args.take):
                        request.update(as_pose=True,values=pose['values'],composed=pose['mixed_pose'],studio_values=pose['studio_values'])
                    link=launch(request,print_stage)
                    print('  Studio session',link['studio'])
                if args.blend:
                    result=board(result['project'],progress=print_stage)
                    print(result['message'],'\n ',result['file'])
                print('  Project',result['project'],flush=True)
            except Exception as error:
                failed+=1
                print('  Failed',str(error),file=sys.stderr,flush=True)
    finally:
        if detector:detector.__exit__(None,None,None)
    return 1 if failed else 0
if __name__=='__main__':sys.exit(main())
