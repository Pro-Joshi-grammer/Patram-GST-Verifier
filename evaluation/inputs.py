from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import io,hashlib,json,sys,time,os
from PIL import Image
from rebuild import swap
ROOT=Path(__file__).resolve().parent
IM=ROOT/'images'
def sha(blob):return hashlib.sha256(blob).hexdigest()
def read(path):return json.loads(Path(path).read_bytes())
def write(path,obj):
    path=Path(path);tmp=path.with_suffix('.part')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=1,default=str))
    tmp.replace(path)
def check():
    spec=read(ROOT/'LOCK.json')
    for name,h in spec['files'].items():
        if sha((ROOT/name).read_bytes())!=h:raise ValueError('Frozen input changed: '+name)
    m=read(ROOT/'manifest.json')
    a=[x for x in m if not x['altered']];b=[x for x in m if x['altered']]
    if not (len(a)==len({x['source_id'] for x in a})==197 and len(b)==24 and len({x['id']for x in m})==221
        and {x['source_id']for x in b}==set(read(ROOT/'edits.json')) and all(x['source_split']=='test' for x in m)):
        raise ValueError('Invalid manifest')
    return m
def pixels(blob):
    im=Image.open(io.BytesIO(blob)).convert('RGB')
    return sha(str(im.size).encode()+im.tobytes())
def path(x):return IM/(x['id']+'.img')
def prepare(m,fetch):
    IM.mkdir(exist_ok=True)
    spec=read(ROOT/'LOCK.json')
    originals={x['source_id']:x for x in m if not x['altered']}
    edits=read(ROOT/'edits.json')
    dirs=[]
    # Look only for prior benchmark image folders in this non-Drive Colab workspace.
    if fetch and ROOT.parent==Path('/content'):
        for pattern in ['images','*/images','*/*/images','*/*/*/images']:
            dirs.extend(q for q in ROOT.parent.glob(pattern) if q!=IM and 'drive' not in q.parts and not q.is_symlink())
    def one(x):
        f=path(x)
        for file in [f]+[d/f.name for d in dirs]:
            if file.is_file() and sha(file.read_bytes())==x['sha256']:
                if f!=file:f.write_bytes(file.read_bytes())
                return 0
        if not fetch:raise ValueError('Run preparation first. Missing '+x['id'])
        import requests
        url='https://huggingface.co/datasets/Divya52/indian-gst-invoices/resolve/'+spec['revision']+'/synthetic/'+x['file_name']
        for i in range(5):
            try:
                res=requests.get(url,timeout=45)
                if res.ok and sha(res.content)==x['sha256']:
                    f.write_bytes(res.content)
                    return 1
            except requests.RequestException:pass
            time.sleep(2**i)
        raise RuntimeError('Public image could not be verified: '+x['source_id']+'. Rerun preparation to resume. No GPU started.')
    count=0
    with ThreadPoolExecutor(3) as pool:
        for j,num in enumerate(pool.map(one,originals.values()),1):
            count+=num
            if fetch and (j%20==0 or j in (1,197)):print(f'Originals verified {j}/197 | downloaded {count}',flush=True)
    for x in m:
        if not x['altered']:continue
        f=path(x)
        if not f.is_file() or pixels(f.read_bytes())!=spec['edited_pixels'][x['id']]:
            if not fetch:raise ValueError('Re-run preparation to rebuild edits.')
            original=originals[x['source_id']]
            if original['sha256']!=x['source_sha']:raise ValueError('Wrong source')
            blob=swap(path(original).read_bytes(),edits[x['source_id']])
            if pixels(blob)!=spec['edited_pixels'][x['id']]:raise ValueError('Edited pixels changed: '+x['id'])
            f.write_bytes(blob)
    print('All 197 originals and 24 altered copies verified.',flush=True)
