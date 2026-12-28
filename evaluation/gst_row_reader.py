"""Independent layout check. The candidate policy also checks printed row evidence."""
import io,subprocess,os,re,shutil
from PIL import Image, ImageOps
UNKNOWN='UNKNOWN'
def detect(text):
 headers=[];tax=[];receipt=False
 for s in text.upper().splitlines():
  line=' '.join(re.sub('[^A-Z0-9% ]',' ',s).split())
  if not line:continue
  if re.search(r'\b(?:CESS|DISCOUNT|FREIGHT CHARGE ADDITIONAL|ADDITIONAL CHARGES|OTHER CHARGES|CARRIED FORWARD)\b',line):return 'UNSUPPORTED'
  if re.fullmatch('ITEM AMOUNT',line):receipt=True
  if 'TAXABLE' in line and ('QTY' in line or 'RATE' in line or 'HSN' in line):
   cols=re.findall(r'\b(?:CGST|SGST|IGST)\b',line)
   if cols==['CGST','SGST']:headers.append('SPLIT')
   elif cols==['IGST']:headers.append('IGST')
   elif cols and ('IGST' in cols and len(cols)>1):return 'UNSUPPORTED'
  m=re.match(r'^(CGST|SGST|IGST)\b',line)
  if m:tax.append(m.group(1))
 if len(headers)>1 or (headers and receipt) or len(set(tax))!=len(tax):return 'UNSUPPORTED'
 if 'IGST' in tax and len(tax)>1:return 'UNSUPPORTED'
 if tax==['CGST','SGST']:summary='SPLIT'
 elif tax==['IGST']:summary='IGST'
 else:return UNKNOWN
 if receipt and not headers and re.search(r'\bHSN\b',text,re.I) and 'GST' in text.upper():return 'RECEIPT_'+summary
 if not headers:return UNKNOWN
 return summary if headers[0]==summary else 'UNSUPPORTED'
def cpu(blob):
 out=[]
 for i in range(2):
  try:
   if i:
    im=ImageOps.autocontrast(Image.open(io.BytesIO(blob)).convert('L'))
    im=im.resize((round(im.width*1.33),round(im.height*1.33)),Image.Resampling.LANCZOS)
    buf=io.BytesIO();im.save(buf,'PNG');blob=buf.getvalue()
   s=subprocess.run(['tesseract','stdin','stdout','-l','eng','--psm','6'],input=blob,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=dict(os.environ,OMP_THREAD_LIMIT='1'),check=True,timeout=25).stdout.decode(errors='replace')
   mode=detect(s);out.append(mode)
   if mode!=UNKNOWN:return dict(mode=mode,attempts=out,table=table_evidence(s,mode),extra_fee=bool(re.search(r'^\s*freight(?: charges?)?\s*:?\s*(?:Rs\.?|INR|₹)?\s*[0-9]',s,re.I|re.M)))
  except (OSError,subprocess.SubprocessError):out.append('OCR_ERROR')
 return dict(mode=UNKNOWN,attempts=out)

"""Obtain independent line evidence only from the same OCR pass that identified the table.
No reference labels, proposed amounts or image identifiers are used here.
"""
def table_evidence(text,mode):
 if mode not in ('SPLIT','IGST'):return None
 lines=[line.strip() for line in text.splitlines() if line.strip()]
 heads=[i for i,s in enumerate(lines) if re.search(r'\bQTY\b',s,re.I) and re.search(r'\bTAXABLE\b',s,re.I) and re.search(r'\bRATE\b',s,re.I)]
 ends=[i for i,s in enumerate(lines) if re.match(r'^Taxable\s+Value\b',s,re.I)]
 if len(heads)!=1 or len(ends)!=1:return None
 a,b=heads[0],ends[0]
 if not 1<=b-a-1<=8 or re.search(r'\b(?:DISCOUNT|CESS|REBATE|ADJUSTMENT)\b',lines[a],re.I):return None
 rows=[]
 for idx,line in enumerate(lines[a+1:b],1):
  # Printed serial numbers must be consecutive. Never infer an unreadable row.
  bits=re.sub(r'[|{}]',' ',line).split()
  width=7 if mode=='SPLIT' else 6
  if len(bits)<width+2 or bits[0]!=str(idx):return None
  qty,unit,price,amount,rate,*tax=bits[-width:]
  if not re.fullmatch('[a-zA-Z]+',unit):return None
  rows.append([qty,price,amount,rate.rstrip('%'),*tax])
 return dict(lines=rows,subtotal=lines[b].split()[-1])
