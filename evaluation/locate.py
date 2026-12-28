"""Local OCR and crop generation. The GPU gets only anonymous images."""
import os,io,csv,subprocess,re,hashlib,time
from collections import defaultdict
from PIL import Image,ImageOps,ImageFilter
import cv2,numpy as np
from gst_row_reader import detect
from engine import disputed
import gst_reader as g
from adaptive import Layout
from preprocess import prepare

def png(im):
    stream=io.BytesIO()
    im.save(stream,'PNG')
    return stream.getvalue()

def ocr(blob,tsv=False):
    opts=['--psm','6','-l','eng','tsv'] if tsv else ['--psm','7','-l','eng','-c','tessedit_char_whitelist=0123456789.,+-']
    return subprocess.run(['tesseract','stdin','stdout',*opts],input=blob,capture_output=True,
            env=dict(os.environ,OMP_THREAD_LIMIT='1'),timeout=60,check=True).stdout.decode().strip()

def groups(im,s):
    pic=ImageOps.autocontrast(im).resize((round(im.width*s),round(im.height*s)),Image.Resampling.LANCZOS)
    lines=defaultdict(list)
    for w in csv.DictReader(io.StringIO(ocr(png(pic),True)),delimiter='\t',quoting=csv.QUOTE_NONE):
        if w['level']=='5' and w['text'].strip():lines[tuple(w[n] for n in ['block_num','par_num','line_num'])].append(w)
    return list(lines.values())

def wordbox(w,s):
 return [round(x/s) for x in (int(w['left']),int(w['top']),int(w['left'])+int(w['width']),int(w['top'])+int(w['height']))]
def localize(rows,s,key,mode,count,im):
 txt=lambda row:' '.join(w['text'] for w in row).upper()
 if key in ('subtotal','total'):
  tag='TAXABLE VALUE' if key=='subtotal' else 'GRAND TOTAL'
  lines=[row for row in rows if txt(row).startswith(tag)]
  if len(lines)!=1:return
  w=lines[0][-1]
 else:

  n,name=key.split('.');n=int(n[3:])
  heads=[j for j,words in enumerate(rows) if 'TAXABLE' in txt(words) and ('GST' in txt(words) or 'RATE' in txt(words))]
  if len(heads)!=1:return
  hdr=heads[0]
  # Require as many numeric lines as the two model views independently identified.

  lines=[]
  for row in rows[hdr+1:]:
   if re.search(r'^(?:TAXABLE VALUE|CGST|SGST|IGST|ROUND|GRAND TOTAL)',txt(row)):break
   if len([w for w in row if re.search('[0-9]',w['text'])])>=4:lines.append(row)
  if len(lines)!=count or n>len(lines):return
  row=lines[n-1]
  fields=['price','base','rate']+(['cgst','sgst'] if mode=='SPLIT' else ['igst'])
  if name not in fields:return
  right=[w for w in row if w['text'].strip('|—_{} ')]
  if len(right)<len(fields)+2:return
  w=right[-len(fields)+fields.index(name)]
  ref=next((a for a in rows[hdr] if a['text'].strip('|{}').upper().startswith(dict(base='TAXABLE',rate='GST',price='RATE').get(name,name.upper()))),None)
  if not ref:return
  if abs(wordbox(w,s)[2]-wordbox(ref,s)[2])>0.035*im.width:return
 bb=wordbox(w,s);x,y,u,v=bb
 if not re.search(r'\d',w['text']) or v-y>0.027*im.height:return
 return [x-3,y-3,u+3,v+3],w['text'].strip(' |{}')
def scaled(im,box,s):
    chip=ImageOps.autocontrast(im.crop(box),cutoff=1)
    big=chip.resize((round(chip.width*s),round(chip.height*s)),Image.Resampling.LANCZOS)
    if s>=5:big=big.filter(ImageFilter.UnsharpMask(2,95,2))
    return png(ImageOps.expand(big,(round(.13*big.width),round(.10*big.height)),fill=255))

def locate(blob,rec,cpu):
    start=time.monotonic()
    evidence={};chips={}
    keys=disputed(rec,cpu)
    if not keys:return evidence,chips,0
    im=Image.open(io.BytesIO(blob)).convert('L')
    doc=g.judge(rec,cpu)
    n,mode=len(doc['full'][0]),doc['patram']
    primary=groups(im,1.33);fallback=None
    try:layout=Layout(np.asarray(im),n,mode)
    except (ValueError,IndexError,AttributeError,cv2.error):layout=None
    for k in keys:
        evidence[k]=e={}
        match=localize(primary,1.33,k,mode,n,im)
        if not match:
            if fallback is None:
                fallback=groups(im,2)
                text='\n'.join(' '.join(w['text'] for w in row)for row in fallback)
                if detect(text)!=mode:fallback=[]
            if fallback:match=localize(fallback,2,k,mode,n,im)
        if match:
            box,token=match
            e.update(old_box=box,locator=token,scales=[ocr(scaled(im,box,s)) for s in (1.33,5,6)])
        if k in ('total','subtotal'):box=match[0] if match else None
        else:
            try:box=layout.get(k) if layout else None
            except (IndexError,ValueError,cv2.error):box=None
        if box:
            chip=png(prepare(im,box))
            e.update(box=box,ocr=ocr(chip),digest=hashlib.sha256(chip).hexdigest())
            chips[k]=chip
    return evidence,chips,time.monotonic()-start
