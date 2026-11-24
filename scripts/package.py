"""Package the B-only release. Comparison records are historical evidence."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def main():
    result=json.loads((ROOT/'results'/'b_only_integrity.json').read_text())
    protocol=json.loads((ROOT/'results'/'b_only_protocol.json').read_text())
    if result['errors'] or not result['reference_checksums_agree']: raise RuntimeError('B verification failed')
    if hashlib.sha256((ROOT/'bin'/'sosd.exe').read_bytes()).hexdigest()!=protocol['binary_sha256']:
        raise RuntimeError('Verified B executable changed')
    files=[]
    for file in ROOT.rglob('*'):
        if not file.is_file(): continue
        rel=file.relative_to(ROOT)
        if rel.name=='FILE_SHA256.json' or any(p in ('__pycache__','data','.git','experiments','.venv','venv','build','dist') for p in rel.parts): continue
        if rel.parts[0]=='bin' and file.name!='sosd.exe': continue
        files.append(file)
    hashes={str(f.relative_to(ROOT)).replace('\\','/'):hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    manifest=ROOT/'FILE_SHA256.json'; manifest.write_text(json.dumps(hashes,ensure_ascii=False,indent=2),encoding='utf-8')
    archive=ROOT.parent/'sosd-search-project.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for file in files+[manifest]: z.write(file,Path('sosd-search')/file.relative_to(ROOT))
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None: raise RuntimeError('ZIP CRC failed')
        executables=[n for n in z.namelist() if n.endswith('.exe')]
        assert executables==['sosd-search/bin/sosd.exe']
    print(json.dumps(dict(archive=str(archive),bytes=archive.stat().st_size,files=len(files)+1,executables=executables)))


if __name__=='__main__': main()
