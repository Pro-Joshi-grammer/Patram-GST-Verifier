"""Label-free invoice policy. Never revise an already decided invoice."""
import copy,json
import gst_reader as g
from policy import candidate
def parse(x):
    try:return g.number(x)
    except (ValueError,ArithmeticError,TypeError):return None

def disputed(rec,cpu):
    check=g.judge(rec,cpu)
    if check['reason']!='numeric views disagree':return {}
    a,b=check['full'],check['crop']
    if len(a[0])!=len(b[0]):return {}
    def fields(doc):
        nums={f'row{i}.{name}':v for i,row in enumerate(doc[0],1)
              for name,v in zip(('qty','price','base','rate','cgst','sgst','igst'),row)}
        nums.update(zip(('subtotal','cgst','sgst','igst','round_off','total'),doc[1]))
        return nums
    f,h=fields(a),fields(b)
    return {k:(f[k],h[k]) for k in f if f[k]!=h[k] and k!='round_off' and
            (k in ('subtotal','total') or (k.startswith('row') and not k.endswith('.qty')))}

def resolve(pair,e):
    loc=parse(e.get('locator'))
    votes=[parse(y) for y in e.get('scales',[])]
    votes=[y for y in votes if y is not None]
    orig=votes[0] if len(votes)>=2 and len(set(votes))==1 and votes[0] in pair and loc in (None,votes[0]) else None
    p,t=parse(e.get('patram',{}).get('raw')),parse(e.get('ocr'))
    value=orig if orig is not None else (p if p is not None and p==t and p in pair else None)
    if value is None or any(x is not None and x!=value for x in (p,t,loc)):return None
    return value

def replace(rec,field,x):
    for view in ('full','crop'):
        doc=g.decode(rec[view]['raw'])
        if field.startswith('row'):
            n,key=field.split('.')
            idx=4 if key=='igst' else ['qty','price','base','rate','cgst','sgst'].index(key)
            doc['rows'][int(n[3:])-1][idx]=str(x)
        else:doc['totals'][{'subtotal':0,'total':-1}[field]]=str(x)
        rec[view]['raw']=json.dumps(doc,default=str)

def decide(rec,cpu,evidence):
    old=g.judge(rec,cpu)
    base,why,rounding=candidate(rec,cpu)
    out=dict(initial=old['decision'],initial_reason=old['reason'],prior=base,final=base,
             reason=old['reason'] if why=='unchanged' else why,rounding=rounding,proposed={})
    if base!='REVIEW':return out
    targets=disputed(rec,cpu)
    if not targets:return out
    adjusted=copy.deepcopy(rec)
    for key,pair in targets.items():
        val=resolve(pair,evidence.get(key,{}))
        if val is not None:
            out['proposed'][key]=str(val)
            replace(adjusted,key,val)
    if len(targets)!=len(out['proposed']):
        out['reason']='unresolved values: '+', '.join(x for x in targets if x not in out['proposed'])
        return out
    verdict,_,rounding=candidate(adjusted,cpu)
    if verdict=='MATCH':
        out.update(final='MATCH',reason='corroborated values and all checks passed',rounding=rounding)
    else:out['reason']='recheck: '+g.judge(adjusted,cpu)['reason']
    return out
