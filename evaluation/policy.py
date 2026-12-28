import gst_reader as g
def coherent(doc,receipt=False):
    rows,t,mask=doc
    if sum(t[:5])!=t[-1] or sum(row[2] for row in rows)!=t[0]:return []
    if not receipt and any(sum(row[k+3] for row in rows)!=t[k] for k in (1,2,3) if not mask[k]):return []
    if receipt and not t[3]:return []
    policies=[]
    for i,mode in enumerate(g.POLICIES):
        if any(g.alternatives(q*u)[i]!=b for q,u,b,*_ in rows):continue
        if receipt:
            if sum(g.alternatives(b*rate/100)[i] for q,u,b,rate,*_ in rows)!=t[3]:continue
        elif any(v is not None and g.alternatives(b*rate/(100 if j==2 else 200))[i]!=v for q,u,b,rate,*taxes in rows for j,v in enumerate(taxes)):continue
        policies.append(mode)
    return policies
def candidate(r,c):
    v=g.judge(r,c)
    if v['decision']!='REVIEW':return v['decision'],'unchanged',[]
    if v['reason']=='half-paise rounding policy uncertain':
        methods=coherent(v['full'])
        if methods:return 'MATCH','One consistent rounding method across all equations',methods
    if v['patram']==v['tesseract']=='RECEIPT_IGST' and v['reason']=='receipt layout requires review':
        a,b=[g.tryread(r.get(k,{}).get('raw',''),v['patram'])[0] for k in ('full','crop')]
        if a and a==b and g.row_support(a,c) in ('confirmed','unavailable'):
            methods=coherent(a,True)
            if methods:return 'MATCH','Receipt IGST recalculated from every item',methods
            if any(price not in g.alternatives(q*unit) for q,unit,price,*_ in a[0]):
                return 'MISMATCH','Receipt line amount fails all methods',[]
    return 'REVIEW','unchanged',[]
