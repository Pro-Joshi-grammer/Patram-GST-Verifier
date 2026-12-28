"""Locate amounts independently of benchmark labels. A missing box never causes a match."""
import io,os,csv,re,subprocess,collections
from PIL import Image
from decimal import Decimal as D, ROUND_HALF_UP
import gst_reader as g

def lines(blob):
    result=subprocess.run(['tesseract','stdin','stdout','-l','eng','--psm','6','tsv'],input=blob,
        capture_output=True,check=True,env=dict(os.environ,OMP_THREAD_LIMIT='1'),timeout=30)
    groups=collections.defaultdict(list)
    for x in csv.DictReader(io.StringIO(result.stdout.decode(errors='replace')),delimiter='\t',quoting=csv.QUOTE_NONE):
        if x.get('level')=='5' and x.get('text','').strip():
            groups[tuple(x[v] for v in ('block_num','par_num','line_num'))].append(x)
    return list(groups.values())

def text(words):return ' '.join(w['text'] for w in words)
def box(ws):
    if not ws:return None
    return [min(int(w['left']) for w in ws),min(int(w['top']) for w in ws),
            max(int(w['left'])+int(w['width']) for w in ws),max(int(w['top'])+int(w['height']) for w in ws)]
def val(w):
    try:return g.number(w['text'].strip(' |{}'))
    except (ArithmeticError,ValueError):return None

def locate(groups,label,number=None,row=None):
    if row:
        candidates=[ws for ws in groups if re.match(r'^[ |]*'+str(row)+r'(?=\s|[|.])',text(ws)) and sum(val(w)!=None for w in ws)>=4]
        if len(candidates)!=1:return None
        ws=candidates[0];hits=[w for w in ws if val(w)==number]
        if len(hits)==1:return box(hits)
        # Resolve equal taxes only if the header independently confirms both columns.
        if len(hits)==2 and label in ('CGST','SGST') and ws[-2:]==hits:
            heads=[h for h in groups if 'TAXABLE' in text(h).upper() and
                   [a['text'].upper() for a in h[-2:]]==['CGST','SGST']]
            if len(heads)==1:
                cells=heads[0][-2:]
                def center(a):return int(a['left'])+int(a['width'])/2
                span=center(cells[1])-center(cells[0])
                if all(abs(center(h)-center(w))<span*.4 for h,w in zip(cells,hits)):
                    return box([hits[0 if label=='CGST' else 1]])
        return None
    patterns={'Grand total':r'^(?:grand\s*total|total\s*invoice\s*value|invoice\s*total)\b',
      'Round-off':r'^round\s*[- ]?off\b','Taxable subtotal':r'^(?:taxable\s+value|sub\s*total)\b',
      'Table header':r'\b(?:qty|quantity)\b.*\b(?:taxable|amount)\b'}
    pat=patterns.get(label,r'^'+re.escape(label)+r'\b')
    rows=[ws for ws in groups if re.search(pat,text(ws),re.I)]
    if len(rows)!=1:return None
    ws=rows[0]
    if label=='Table header':return box(ws)
    if label=='Round-off' and number is None:return box(ws[-1:]) if val(ws[-1]) is not None else box(ws)
    if val(ws[-1])==number:return box(ws[-1:])
    return None

def fmt(v):return f'{v:.2f}'

def union(rects):
    rects=[r for r in rects if r]
    if not rects:return None
    return [min(b[0] for b in rects),min(b[1] for b in rects),max(b[2] for b in rects),max(b[3] for b in rects)]

def rowcells(groups,n,values):
    """Use column positions and actual numbers, never match the first equal number."""
    heads=[a for a in groups if re.search(r'\b(?:qty|quantity)\b',text(a),re.I) and re.search(r'\btaxable\b',text(a),re.I)]
    candidates=[ws for ws in groups if re.match(r'^[ |]*'+str(n)+r'(?=\s|[|.])',text(ws)) and sum(val(w)!=None for w in ws)>=4]
    if len(heads)!=1 or len(candidates)!=1:return {}
    fields=['Quantity','Unit price','Taxable','GST rate','CGST','SGST','IGST']
    hmap={'QTY':'Quantity','QUANTITY':'Quantity','RATE':'Unit price','TAXABLE':'Taxable','GST%':'GST rate',
          'CGST':'CGST','SGST':'SGST','IGST':'IGST'}
    heads=heads[0]; ws=candidates[0]
    if box(heads)[1]>=box(ws)[1]:return {}
    anchors={}
    for w in heads:
        name=hmap.get(w['text'].strip('|{}').upper())
        if name in anchors:return {}
        if name:anchors[name]=box([w])
    out={}
    for name,target in zip(fields,values):
        if target is None or name not in anchors:continue
        candidates=[]
        for w in ws[1:]:
            a=box([w])
            token=w['text'].strip(' |{}')
            if name=='GST rate':token=token.rstrip('%')
            try:
                if g.number(token)!=target:continue
            except (ValueError,ArithmeticError):continue
            # Right-aligned numeric columns can have different text widths.
            def dist(h):return min(abs(h[2]-a[2]), abs((h[0]+h[2]-a[0]-a[2])/2))
            d=dist(anchors[name])
            if d>max(14,1.3*(a[3]-a[1])) or any(dist(h)<=d for key,h in anchors.items() if key!=name):continue
            candidates.append(a)
        if len(candidates)==1:out[name]=candidates[0]
    return out

def details(blob,rec,local):
    W,H=Image.open(io.BytesIO(blob)).size
    try:groups=lines(blob)
    except (OSError,subprocess.SubprocessError):groups=[]
    verdict=g.judge(rec,local)
    status=verdict['decision']
    info=dict(status=status,width=W,height=H,issues=[],model_s=round(sum(r['seconds'] for r in rec.values()),2))
    doc=verdict['full'];other=verdict['crop'];issues=info['issues']
    top=locate(groups,'Table header')
    cells={n:rowcells(groups,n,row) for n,row in enumerate(doc[0],1)} if doc else {}
    def add(title,hint,target=None,inputs=(),parts=(),printed=None,choices=(),reads=(),n=0,kind=''):
        boxes=[dict(name=k,rect=b) for k,b in inputs if b]
        allboxes=[x['rect'] for x in boxes]+[target]
        area=union(allboxes)
        table=bool(n or kind in (*g.TAXES,'Taxable subtotal'))
        if area and table:
            area=union([area,top]);area[0]=0;area[2]=W
        elif area:
            # Include summary labels even if OCR only localized the amount.
            area[0]=max(0,min(area[0],int(.45*W)));area[2]=W
        issues.append(dict(title=title,hint=hint,box=target,inputs=boxes,area=area,
            missing=len(inputs)-len(boxes)+int(not target),table=table,line=n,kind=kind,parts=parts,
            printed=fmt(printed) if printed is not None else None,
            computed=fmt(choices[0]) if choices else None,options=[fmt(v) for v in choices],reads=reads))
    why=verdict['reason']
    if status=='REVIEW' and not why.startswith('half-paise'):
        if doc and other and doc[1][4]!=other[1][4]:
            add('Round-off sign','Check the printed sign. The two views disagree.',locate(groups,'Round-off'),
                reads=[['Full page',fmt(doc[1][4])],['Cropped page',fmt(other[1][4])]])
        elif why.startswith('round-off'):
            add('Round-off sign','The sign alone would change the verdict. Check the original.',locate(groups,'Round-off'))
        elif 'single item' in why:
            add('Single item','One row cannot corroborate the column totals when the independent header read fails.',top)
        elif 'header' in why or 'receipt' in why:
            add('Check the tax columns','The layout or column totals could not be verified. Check the original headings.',top)
        elif 'missing or duplicated' in why or why.startswith('independent OCR'):
            add('Check the item table','Confirm the item count and printed values before proceeding.',top)
        elif 'freight' in why:
            add('Additional charges','A possible freight charge falls outside the supported calculation.')
        elif why=='numeric views disagree' and doc and other:
            for name,x,y in zip(['Taxable subtotal','CGST','SGST','IGST','Round-off','Grand total'],doc[1],other[1]):
                if x!=y:add(name,'Verify the printed summary.',locate(groups,name,x) or locate(groups,name,y),reads=[['Full page',fmt(x)],['Cropped page',fmt(y)]])
            if len(doc[0])==len(other[0]):
                for n,(a,b) in enumerate(zip(doc[0],other[0]),1):
                    for name,x,y in zip(['Quantity','Unit price','Taxable','GST rate','CGST','SGST','IGST'],a,b):
                        if x!=y and x is not None and y is not None:
                            add(f'Line {n} · {name}','The two views disagree. Check the original line.',cells[n].get(name) or rowcells(groups,n,b).get(name),reads=[['Full page',fmt(x)],['Cropped page',fmt(y)]],n=n,kind=name)
        if not issues:add('Check the source','The available evidence is insufficient for an automatic decision.')
        return info
    rows,(sub,c,s,i,ro,grand),mask=doc
    info['count']=len(rows)
    info['uncertain']=sum(h['state'] in ('sign','uncertain') for h in verdict['checks'])
    for h in verdict['checks']:
        n,k,p,ch=h['n'],h['kind'],h['printed'],h['choices']
        if status=='MATCH' and k!='Grand total':continue
        if status=='MISMATCH' and h['state']!='fail':continue
        if status=='REVIEW' and h['state']!='uncertain':continue
        parts=[];inputs=[]
        if n:
            q,unit,base,rate,*tax=rows[n-1]
            target=cells[n].get(k)
            if k=='Taxable':
                title=f'Line {n} · taxable value'
                hint='Check quantity × unit price against the printed amount.'
                parts=[['Quantity',str(q)],['Unit price',fmt(unit)]]
            else:
                title=f'Line {n} · {k}'
                hint='Taxable value × GST rate'+(' ÷ 2 for the split tax.' if k!='IGST' else '.')
                parts=[['Taxable',fmt(base)],['GST rate',str(rate)+'%']]
            inputs=[(label,cells[n].get(label)) for label,_ in parts]
        else:
            target=locate(groups,k,p)
            if k=='Grand total':
                title='Totals reconcile' if status=='MATCH' else k
                hint='Taxable value plus tax and signed round-off '+('matches the printed total.' if status=='MATCH' else 'differs from the printed total.')
                vals=[('Taxable subtotal',sub)]+([('IGST',i)] if mask[1] else [('CGST',c),('SGST',s)])+[('Round-off',ro)]
                inputs=[(key,locate(groups,key,x)) for key,x in vals]
                parts=[[key,fmt(x)] for key,x in vals]
            elif k=='Taxable subtotal':
                title=k;hint='Sum the printed taxable amounts across the items.'
                for j,row in enumerate(rows,1):
                    inputs.append((str(j),cells[j].get('Taxable')))
                    parts.append([f'Line {j}',fmt(row[2])])
            else:
                title=k+' total';hint='Sum the tax recalculated from each taxable value and GST rate'+(' ÷ 2.' if k!='IGST' else '.')
                for j,row in enumerate(rows,1):
                    inputs.extend([(f'{j} · {lab}',cells[j].get(lab)) for lab in ['Taxable','GST rate']])
                    parts.append([f'Line {j} tax',fmt(g.alternatives(row[2]*row[3]/(100 if k=='IGST' else 200))[0])])
        if status=='REVIEW':hint='The accepted rounding methods give different results. Verify the rounding convention.'
        if len(ch)>1 and not n:hint+=' The breakdown shows half-up rounding.'
        add(title,hint,target,inputs,parts,p,ch,n=n,kind=k)
    if not issues:raise ValueError('No displayable evidence')
    return info
