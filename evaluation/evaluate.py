"""Frozen benchmark. No training, threshold selection or manual crops."""
import os,sys,time,json,uuid,zipfile,subprocess,shutil,concurrent.futures as cf
from pathlib import Path
from inputs import ROOT,sha,check,prepare,read,write,path
sys.path.insert(0,str(ROOT/'inference'))
import gst_reader as g
from report import compute
from engine import disputed
from gst_row_reader import cpu
os.chdir(ROOT)
run=Path('checkpoints')
run.mkdir(exist_ok=True)
out=ROOT/'GST221_Final_Results.zip'
fingerprint=sha(Path('LOCK.json').read_bytes())
def log(*v):
    msg=' '.join(map(str,v))
    print(msg,flush=True)
    with open(run/'events.txt','a') as f:f.write(time.strftime('%Y-%m-%dT%H:%M:%SZ ',time.gmtime())+msg+'\n')

def save(k,stage,item):
    write(run/(k+'_'+stage+'.json'),dict(lock=fingerprint,id=k,stage=stage,value=item))

def get(k,stage):
    file=run/(k+'_'+stage+'.json')
    if not file.exists():return None
    a=read(file)
    if (a['lock'],a['id'],a['stage'])!=(fingerprint,k,stage):raise ValueError('Wrong checkpoint')
    return a['value']

def environment():
    import PIL,cv2,numpy
    if not shutil.which('tesseract'):raise RuntimeError('Install tesseract-ocr and tesseract-ocr-eng first')
    return dict(python=sys.version,pillow=PIL.__version__,opencv=cv2.__version__,numpy=numpy.__version__,
                tesseract=subprocess.check_output(['tesseract','--version'],text=True).splitlines()[0])
def preflight(m):
    started=time.monotonic()
    env=environment()
    prepare(m,True)
    def one(x):
        k=x['id']
        if get(k,'cpu'):return
        st=time.monotonic()
        result=cpu(path(x).read_bytes())
        if 'OCR_ERROR' in result['attempts']:raise RuntimeError('OCR failed on '+k+'. Rerun preparation before starting the GPU.')
        save(k,'cpu',dict(result=result,seconds=time.monotonic()-st))
    with cf.ThreadPoolExecutor(2) as pool:
        for n,_ in enumerate(pool.map(one,m),1):
            if n in (1,221) or n%10==0:log(f'CPU checks {n}/221 | {time.monotonic()-started:.0f}s elapsed')
    info=run/'prep.json'
    if not info.exists():write(info,dict(environment=env,first_complete_preparation_s=time.monotonic()-started,lock=fingerprint))
    log('Ready for the final run. No GPU requested during preparation.')

def cropwork(x):
    from locate import locate
    k=x['id']
    previous=get(k,'targets')
    if previous is not None:return
    rec=get(k,'page')['read'];c=get(k,'cpu')['result']
    evidence={};secs=0
    if disputed(rec,c):
        evidence,chips,secs=locate(path(x).read_bytes(),rec,c)
        for name,blob in chips.items():
            (run/(evidence[name]['digest']+'.png')).write_bytes(blob)
    save(k,'targets',dict(evidence=evidence,seconds=secs))

def run_gpu(m,reader):
    todo=[x for x in m if get(x['id'],'page') is None]
    prior=len(m)-len(todo)
    log(f'{prior} page checkpoints | {len(todo)} fresh pages needed | one A100 maximum')
    futures=[]
    with cf.ThreadPoolExecutor(1) as pool:
        for x in m:
            if get(x['id'],'page'):futures.append(pool.submit(cropwork,x))
        st=time.monotonic()
        for i in range(0,len(todo),4):
            batch=todo[i:i+4]
            replies=reader.read.remote([path(x).read_bytes() for x in batch],False)
            if len(replies)!=len(batch):raise ValueError('Truncated page batch')
            for x,r in zip(batch,replies):
                save(x['id'],'page',r)
                futures.append(pool.submit(cropwork,x))
            n=i+len(batch);done=prior+n
            elapsed=time.monotonic()-st
            eta=sum(get(x['id'],'page')['seconds'] for x in todo[:n])/n*(len(todo)-n)/60
            log(f'Pages {done}/221 ({100*done/221:.1f}%) | {elapsed/60:.1f} min | remaining page compute ~{eta:.1f} min')
            for f in futures:
                if f.done():f.result()
        log('Page reads complete. Finishing local crop checks.')
        for f in futures:f.result()
    queue=[]
    for x in m:
        k=x['id']
        for field,e in get(k,'targets')['evidence'].items():
            if 'digest' not in e:continue
            key=k+'_'+field
            if get(key,'chip'):continue
            blob=(run/(e['digest']+'.png')).read_bytes()
            if sha(blob)!=e['digest']:raise ValueError('Invalid close-up')
            queue.append((key,blob,e['digest']))
    for i in range(0,len(queue),8):
        batch=queue[i:i+8]
        replies=reader.read.remote([q[1] for q in batch],True)
        if len(replies)!=len(batch):raise ValueError('Truncated crop batch')
        for (key,_,digest),r in zip(batch,replies):save(key,'chip',dict(r,digest=digest))
        log('Targeted Patram reads',i+len(batch),'/',len(queue))

def collect(m):
    records={}
    for x in m:
        k=x['id'];info=get(k,'targets');ev=info['evidence'];extra={}
        for f,e in ev.items():
            if 'digest' not in e:continue
            r=get(k+'_'+f,'chip')
            if r['digest']!=e['digest']:raise ValueError('Crop mismatch')
            extra[f]=r;e['patram']=r['read']
        records[k]=dict(page=get(k,'page'),cpu=get(k,'cpu'),evidence=ev,crop_cpu_s=info['seconds'],extra=extra)
    return records

def replay(m,source):
    with zipfile.ZipFile(source) as z:
        if sha(z.read('LOCK.json'))!=fingerprint:raise ValueError('Different code or input lock')
        contents=json.loads(z.read('RESULT_LOCK.json'))
        if set(contents)!=(set(z.namelist())-{'RESULT_LOCK.json'}):raise ValueError('Incomplete archive')
        for name,h in contents.items():
            if sha(z.read(name))!=h:raise ValueError('Result integrity error: '+name)
        records=json.loads(z.read('records.json'))
        files=compute(m,records)
        for name,value in files.items():
            if z.read(name)!=value.encode():raise ValueError('Replay mismatch: '+name)
        print(files['summary.txt'],end='')
        log('Verified complete archive and reproduced all decisions from saved reads. GPU not requested for replay.')

def seal(m):
    records=collect(m)
    files={k:v.encode() for k,v in compute(m,records).items()}
    files['records.json']=json.dumps(records,ensure_ascii=False).encode()
    for name in list(read('LOCK.json')['files'])+['LOCK.json']:files[name]=Path(name).read_bytes()
    for name in ['events.txt','prep.json','attempts.json']:files[name]=(run/name).read_bytes()
    for dig in {e['digest'] for a in records.values() for e in a['evidence'].values() if 'digest' in e}:
        blob=(run/(dig+'.png')).read_bytes()
        if sha(blob)!=dig:raise ValueError('Invalid saved crop')
        files['crops/'+dig+'.png']=blob
    files['RESULT_LOCK.json']=json.dumps({k:sha(v) for k,v in files.items()},indent=2).encode()
    tmp=out.with_suffix('.part')
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
        for name,data in files.items():z.writestr(name,data)
    replay(m,tmp)
    tmp.replace(out)
    log('Sealed',out.name,'| archive SHA-256',sha(out.read_bytes()))

def run_all(m):
    if out.exists():return replay(m,out)
    import modal
    from remote import app,Reader
    if not (run/'prep.json').exists():preflight(m)
    if read(run/'prep.json')['lock']!=fingerprint:raise RuntimeError('Wrong preparation lock')
    if read(run/'prep.json')['environment']!=environment():raise RuntimeError('Local OCR environment changed. Use the same runtime.')
    prepare(m,False)
    if any(not get(x['id'],'cpu') for x in m):raise RuntimeError('Run preparation first')
    runs=run/'attempts.json'
    a=read(runs) if runs.exists() else []
    item=dict(start=time.time(),modal=modal.__version__,lock=fingerprint,completed=False)
    a.append(item);write(runs,a)
    try:
        complete=all(get(x['id'],'targets') is not None for x in m)
        if complete:
            try:collect(m)
            except (TypeError,KeyError):complete=False
        if not complete:
            log('Requesting Modal worker. Startup and model loading can take several minutes.')
            with modal.enable_output(),app.run():
                run_gpu(m,Reader())
        item['completed']=True
    finally:
        item['wall_s']=time.time()-item['start']
        write(runs,a)
    seal(m)

if __name__=='__main__':
    m=check()
    log('Lock',fingerprint)
    args=sys.argv[1:]
    if args==['--prepare']:preflight(m)
    elif args==['--run']:run_all(m)
    elif args and args[0]=='--replay':replay(m,args[1] if len(args)>1 else out)
    else:raise SystemExit('Use --prepare, --run or --replay [archive.zip]')
