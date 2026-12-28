"""Recreate paired images by swapping two original rectangles, preserving all other pixels."""
from PIL import Image
from pathlib import Path
import io,hashlib,json
def swap(blob,edit):
 im=Image.open(io.BytesIO(blob))
 a,b=map(tuple,edit['boxes'])
 p,q=im.crop(a),im.crop(b)
 assert p.size==q.size and p.tobytes()!=q.tobytes()
 im.paste(q,a);im.paste(p,b)
 fp=io.BytesIO();im.save(fp,'PNG')
 return fp.getvalue()
def verify():
 root=Path(__file__).resolve().parent
 rows=json.loads((root/'manifest.json').read_bytes())
 edits=json.loads((root/'edits.json').read_bytes())
 for uid,e in edits.items():
  x,y=sorted([r for r in rows if r['source_id']==uid],key=lambda r:r['altered'])
  orig,alt=[(root/'images'/(k['id']+'.img')).read_bytes() for k in [x,y]]
  def pix(blob):return Image.open(io.BytesIO(blob)).convert('RGB').tobytes()
  assert pix(swap(orig,e))==pix(alt) and pix(swap(alt,e))==pix(orig)
  import copy
  truth=copy.deepcopy(x['gold'])
  assert [r[e['column']] for r in truth['rows'][:2]]==e['old']
  assert e['new']==e['old'][::-1] and e['new'][0]!=e['new'][1]
  for r,v in zip(truth['rows'],e['new']):r[e['column']]=v
  assert y['gold']==truth
 print('Reconstructed and reversed all 24 edits. Numeric labels and pixels agree with the recorded edits.')
if __name__=='__main__':verify()
