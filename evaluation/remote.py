"""Only source in inference/, an unscored warm-up and image bytes go to Modal."""
import modal,time,sys,uuid
from pathlib import Path
root=Path(__file__).resolve().parent
app=modal.App('patram-final-221')
image=(modal.Image.debian_slim(python_version='3.11')
       .apt_install('tesseract-ocr','tesseract-ocr-eng')
       .pip_install('torch==2.10.0','torchvision==0.25.0','transformers==4.57.6',
                    'accelerate','einops','pillow>=11','huggingface_hub>=0.34,<1','sentencepiece')
       .add_local_file(root/'inference'/'gst_reader.py','/root/patram/gst_reader.py')
       .add_local_file(root/'inference'/'predict.py','/root/patram/predict.py')
       .add_local_file(root/'warm.img','/root/patram/warm.img'))

@app.cls(image=image,gpu='A100-40GB',max_containers=1,min_containers=0,scaledown_window=120,
         timeout=1200,secrets=[modal.Secret.from_name('patram-hf',required_keys=['HF_TOKEN'])])
class Reader:
    @modal.enter()
    def init(self):
        self.start=time.monotonic()
        sys.path.insert(0,'/root/patram')
        import torch,PIL,transformers
        from predict import load,HEADER
        self.ask=load()
        now=time.monotonic()
        self.ask(Path('/root/patram/warm.img').read_bytes(),HEADER)
        self.info=dict(worker=uuid.uuid4().hex,gpu=torch.cuda.get_device_name(0),load_s=now-self.start,
                       warm_s=time.monotonic()-now,torch=str(torch.__version__),transformers=transformers.__version__,
                       pillow=PIL.__version__,python=sys.version.split()[0])
        print('Patram ready. Warm-up excluded.',flush=True)
    @modal.method()
    def read(self,blobs,targets):
        import torch
        from predict import TARGET,HEADER,header,question,MODES,crop
        result=[]
        for blob in blobs:
            start=time.monotonic()
            if targets:r=self.ask(blob,TARGET)
            else:
                r={'header':self.ask(blob,HEADER)}
                mode=header(r['header']['raw'])
                if mode in MODES:
                    r['full']=self.ask(blob,question(mode,'full'))
                    r['crop']=self.ask(crop(blob),question(mode,'crop'))
            result.append(dict(read=r,seconds=time.monotonic()-start,elapsed=time.monotonic()-self.start,
                               peak_gib=torch.cuda.max_memory_allocated()/2**30,**self.info))
        return result
