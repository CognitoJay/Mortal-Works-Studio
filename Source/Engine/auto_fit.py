"""Local drag-and-drop entry to the same worker used by Studio."""
import argparse
import ctypes
from ctypes import wintypes as win
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'Engine' / 'face'))

def choose_source(title="Mortal Works  /  Fit body, face and clothing"):
    # The portable CPython runtime does not ship Tk. Use the native file picker.
    class Dialog(ctypes.Structure):
        _fields_=[
            ('lStructSize',win.DWORD),('hwndOwner',win.HWND),('hInstance',win.HINSTANCE),
            ('lpstrFilter',win.LPCWSTR),('lpstrCustomFilter',win.LPWSTR),
            ('nMaxCustFilter',win.DWORD),('nFilterIndex',win.DWORD),
            ('lpstrFile',win.LPWSTR),('nMaxFile',win.DWORD),
            ('lpstrFileTitle',win.LPWSTR),('nMaxFileTitle',win.DWORD),
            ('lpstrInitialDir',win.LPCWSTR),('lpstrTitle',win.LPCWSTR),
            ('Flags',win.DWORD),('nFileOffset',win.WORD),('nFileExtension',win.WORD),
            ('lpstrDefExt',win.LPCWSTR),('lCustData',win.LPARAM),('lpfnHook',ctypes.c_void_p),
            ('lpTemplateName',win.LPCWSTR),('pvReserved',ctypes.c_void_p),
            ('dwReserved',win.DWORD),('FlagsEx',win.DWORD)]
    path=ctypes.create_unicode_buffer(32768)
    options=Dialog()
    options.lStructSize=ctypes.sizeof(options)
    options.lpstrFilter="Character (*.glb, *.fbx, *.blend)\0*.glb;*.fbx;*.blend\0\0"
    options.lpstrTitle=title
    options.lpstrFile=ctypes.cast(path,win.LPWSTR)
    options.nMaxFile=len(path)
    options.Flags=0x80000|0x1000|0x800|0x00800000|0x8
    if ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(options)):return Path(path.value)
    error=ctypes.windll.comdlg32.CommDlgExtendedError()
    if error:raise OSError(f'File dialog error {error}')
    return None

def fit(source,args):
    src=source.resolve(strict=True)
    if not src.is_file() or src.suffix.lower() not in ('.glb','.blend','.fbx'):
        raise ValueError('Choose a static GLB, FBX or Blender character.')
    stamp=datetime.now().strftime('%Y-%m-%d_%H-%M-%S_%f_')+str(os.getpid())
    job=(args.runs/stamp).resolve()
    job.mkdir(parents=True,exist_ok=False)
    request=dict(source=str(src),label=src.stem,mode='body' if args.body_only else 'both',creator=False,profile=args.profile,
                 keep=args.keep,blender=args.editable,clearance=not args.no_clearance and
                 os.environ.get('MW_GARMENT_CLEARANCE','1')=='1')
    (job/'request.json').write_text(json.dumps(request,indent=2),encoding='utf8')
    print(f'\nFitting {src.name}',flush=True)
    proc=subprocess.Popen([sys.executable,str(ROOT/'Engine/studio_worker.py'),str(job)],cwd=ROOT)
    last=None
    try:
        while proc.poll() is None:
            try:state=json.loads((job/'progress.json').read_text(encoding='utf8')).get('text')
            except (OSError,ValueError):state=None
            if state and state!=last:
                print('  '+state,flush=True)
                last=state
            time.sleep(.3)
    except KeyboardInterrupt:
        (job/'cancel.json').write_text('{}')
        proc.wait()
        raise
    if not (job/'response.json').is_file():raise RuntimeError(f'No response. See {job}')
    response=json.loads((job/'response.json').read_text(encoding='utf8'))
    if not response.get('ok') or response.get('mode')=='cancelled':
        raise ValueError(response.get('reason','Cancelled')+'\nSee '+str(job/'worker.log'))
    details='' if args.body_only else f", {len(response['controls'])} face controls"
    print(f"  {response.get('profile','human')}  /  {response['joints']} joints{details}, {len(response['clips'])} clips")
    for row in response.get('garments',{}).get('surfaces',[]):
        print('  '+row['name']+' - '+row.get('clearance',{}).get('status',row.get('reason',row['status'])))
    print('  '+response['status'])
    for note in [*response.get('notes',[]),*response.get('issues',{}).values(),*response.get('review',{}).values()]:
        print('  '+str(note))
    if response.get('blenderProblem'):print('  '+response['blenderProblem'])
    print('\nOpen in Studio for review\n  '+response['result'])
    if response.get('blender'):print('  '+response['blender'])
    return Path(response['result'])

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('sources',nargs='*',type=Path)
    ap.add_argument('--profile',choices=('auto','human','animal','robot','monster'),default='auto',help='override automatic anatomy selection')
    ap.add_argument('--body-only',action='store_true',help='fit body and clothes and create an editable scene when Blender is available')
    ap.add_argument('--keep',action='store_true',help='preserve topology and original garment positions')
    ap.add_argument('--no-clearance',action='store_true',help='transfer weights without adjusting clothing geometry')
    ap.add_argument('--editable',action='store_true',help='also prepare an editable Blender rig')
    ap.add_argument('--glb-only',dest='editable',action='store_false',help='skip the optional Blender scene')
    ap.set_defaults(editable=None)
    ap.add_argument('--runs',type=Path,default=ROOT/'Runs')
    args=ap.parse_args()
    if args.editable is None:
        args.editable=False
        if args.body_only:
            from intake04 import blender_path
            try:blender_path()
            except ValueError:pass
            else:args.editable=True
    if not args.sources:
        chosen=choose_source("Mortal Works  /  Fit body and clothing") if args.body_only else choose_source()
        if not chosen:return 0
        args.sources=[chosen]
    failed=0
    for src in args.sources:
        try:fit(src,args)
        except (OSError,ValueError,RuntimeError) as error:
            print(f'\nCould not fit {src.name}\n{error}',file=sys.stderr)
            failed+=1
    return int(failed>0)

if __name__=='__main__':sys.exit(main())
