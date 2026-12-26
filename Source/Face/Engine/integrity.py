"""Installation check. Never index projects, logs, temporary files or the private QA corpus."""
from pathlib import Path
import hashlib
from concurrent.futures import ThreadPoolExecutor

ROOT=Path(__file__).resolve().parents[1]
MANIFEST='Checksums.sha256'
FILES=['CREDITS.md']
FOLDERS=['Engine','Runtime','Vision','Models','Example','Licenses','Desk']

def product(root=ROOT):
    for item in FILES:
        if (root/item).is_file():yield root/item
    for folder in FOLDERS:
        for path in (root/folder).rglob('*'):
            if any(p in ('.godot','__pycache__','.git') for p in path.parts) or path.suffix.lower() in ('.pyc','.tmp','.log','.bak'):continue
            if path.is_file():yield path

def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def build_index(root=ROOT):
    inputs=sorted(set(product(root)))
    if not len(inputs)>2000:raise ValueError('This is not the complete product directory.')
    names=[p.relative_to(root).as_posix() for p in inputs]
    with ThreadPoolExecutor(max_workers=4) as pool:
        sums=list(pool.map(digest,inputs))
    (root/MANIFEST).write_text(''.join(f'{code}  {name}\n' for name,code in zip(names,sums)),encoding='utf8',newline='\n')
    return dict(files=len(names),bytes=sum(p.stat().st_size for p in inputs),manifest=digest(root/MANIFEST))

def verify(progress=lambda n,text:None,root=ROOT):
    manifest=root/MANIFEST
    if not manifest.is_file():raise ValueError('This installation is missing the release checklist. Run the verification after packaging.')
    rows={}
    for line in manifest.read_text('utf-8-sig').splitlines():
        code,sep,name=line.partition('  ')
        if (len(code)!=64 or not sep or name in rows or ':' in name or chr(92) in name
            or name.startswith('/') or '..' in name.split('/')):raise ValueError("The installation checklist is damaged.")
        rows[name]=code
    allowed={p.relative_to(root).as_posix() for p in product(root)}
    missing=set(rows)-allowed
    extra=allowed-set(rows)
    if not rows:raise ValueError('The checklist is empty.')
    def check(name):
        if name in missing:return False
        file=root/name
        return file.resolve().is_relative_to(root.resolve()) and digest(file)==rows[name]
    bad=[]
    progress(3,'Checking the local installation')
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i,(name,ok) in enumerate(zip(rows.keys(),pool.map(check,rows.keys()))):
            if not ok:bad.append(name)
            if i%180==0:progress(5+int(91*i/len(rows)),f'Checked {i:,} of {len(rows):,} files')
    if bad or extra:
        diff=bad+sorted(extra)
        raise ValueError(f'{len(diff)} files differ from the recorded build. Check '+', '.join(diff[:6]))
    return dict(message=f'All {len(rows):,} installed files match the build checklist.',files=len(rows),manifest=digest(manifest))

if __name__=='__main__':
    try:print(verify()['message'])
    except Exception as ex:raise SystemExit(str(ex))
