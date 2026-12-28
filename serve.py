"""Local-only review page. Run with python serve.py after following README.md."""
import base64, io, json, sys, traceback
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from PIL import Image
ROOT=Path(__file__).resolve().parent
SITE=ROOT/'site'
sys.path[:0]=[str(ROOT/'evaluation'),str(ROOT/'evaluation/inference')]
from engine import decide,disputed
from gst_row_reader import cpu
from evidence import details

def render(raw):
    import fitz
    with fitz.open(stream=raw,filetype='pdf') as f:
        if f.needs_pass or len(f)!=1:raise ValueError('One unencrypted page required')
        page=f[0]
        size=max(page.rect.width,page.rect.height)
        if not 1<size<20000:raise ValueError('Invalid page dimensions')
        return page.get_pixmap(matrix=fitz.Matrix(1754/size,1754/size),alpha=False,colorspace=fitz.csRGB).tobytes('png')

def analyze(blob,run):
    local=cpu(blob)
    if 'OCR_ERROR' in local.get('attempts',[]): raise RuntimeError('OCR failed')
    reply=run([blob],False)[0]
    rec=reply['read'];seconds=reply['seconds'];ev={}
    if disputed(rec,local):
        from locate import locate
        ev,chips,_=locate(blob,rec,local)
        if chips:
            answers=run(list(chips.values()),True)
            if len(answers)!=len(chips):raise RuntimeError('Missing crop')
            for key,item in zip(chips,answers):
                seconds+=item['seconds'];ev[key]['patram']=item['read']
    result=decide(rec,local,ev)
    try:card=details(blob,rec,local)
    except Exception:card=None
    if not card or card['status']!=result['final']:
        w,h=Image.open(io.BytesIO(blob)).size
        issue=dict(title='Invoice check',hint=result['reason'],inputs=[],parts=[],reads=[],options=[],box=None,area=None,missing=1,line=0,kind='',printed=None,computed=None)
        card=dict(width=w,height=h,status=result['final'],issues=[issue])
    card.update(model_s=seconds,raw={k:v['raw'] for k,v in rec.items()},image='data:image/png;base64,'+base64.b64encode(blob).decode())
    return card

class Handler(BaseHTTPRequestHandler):
    def reply(self,code,body,mime='application/json'):
        self.send_response(code);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def allowed(self):return self.headers.get('Host')=='127.0.0.1:8765'
    def do_GET(self):
        if not self.allowed():return self.send_error(403)
        if self.path=='/':return self.reply(200,(SITE/'index.html').read_bytes().replace(b'const LIVE=false;',b'const LIVE=true;'),'text/html; charset=utf-8')
        if self.path in ['/pdfs/'+p.name for p in (SITE/'pdfs').glob('*.pdf')]:return self.reply(200,(SITE/self.path[1:]).read_bytes(),'application/pdf')
        self.send_error(404)
    def do_POST(self):
        if not self.allowed() or self.path!='/analyze' or self.headers.get('Origin')!='http://127.0.0.1:8765' or self.headers.get('X-Invoice')!='1':return self.send_error(403)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=5000000:raise ValueError()
            blob=render(self.rfile.read(n))
        except Exception:return self.reply(400,b'{"error":"Provide one unencrypted PDF page up to 5 MB."}')
        try:
            from remote import app,Reader
            with app.run():card=analyze(blob,Reader().read.remote)
            self.reply(200,json.dumps(card,default=str).encode())
        except Exception:
            traceback.print_exc()
            self.reply(500,b'{"error":"No verdict. Check server logs, Tesseract, Modal and model access."}')
if __name__=='__main__':
    print('Open http://127.0.0.1:8765/   Ctrl+C to stop. Each submitted PDF requests billable Modal compute.',flush=True)
    HTTPServer(('127.0.0.1',8765),Handler).serve_forever()
