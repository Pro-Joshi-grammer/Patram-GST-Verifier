"""Reference metadata is joined only after computing all decisions."""
import csv,io,collections,json,statistics,math
from engine import decide,disputed
import gst_reader as g

def single(rec):
    mode=g.header(rec.get('header',{}).get('raw',''))
    if mode not in ('SPLIT','IGST'):return 'REVIEW'
    data=g.tryread(rec.get('full',{}).get('raw',''),mode)[0]
    if not data:return 'REVIEW'
    checks=g.checks(data)
    if any(z['state']=='fail' for z in checks):return 'MISMATCH'
    return 'MATCH' if all(z['state']=='ok' for z in checks) else 'REVIEW'

def makecsv(rows):
    f=io.StringIO(newline='')
    w=csv.DictWriter(f,fieldnames=list(rows[0]))
    w.writeheader();w.writerows(rows)
    return f.getvalue()

def compute(m,records):
    keys={x['id'] for x in m}
    if len(keys)!=221 or keys!=set(records):raise ValueError('Incomplete run')
    decisions={}
    for k,item in records.items():
        rec,cpu,ev=item['page']['read'],item['cpu']['result'],item['evidence']
        if set(disputed(rec,cpu))!=set(ev):raise ValueError('Evidence map mismatch '+k)
        if any('digest' in e and 'patram' not in e for e in ev.values()):raise ValueError('Missing crop read')
        decisions[k]=dict(single=single(rec),**decide(rec,cpu,ev))
    rows=[]; workers={}
    for x in m:
        k=x['id'];d=decisions[k];item=records[k]
        ev=item['evidence']; page=item['page'];extra=item['extra']
        for note in [page]+list(extra.values()):
            w=note['worker']
            workers[w]=max(workers.get(w,0),note['elapsed'])
        row={key:x[key] for key in ('id','source_id','layout','quality','kind','paired','altered')}
        row.update(expected='MISMATCH' if x['altered'] else 'MATCH',**d)
        row.update(cpu_s=item['cpu']['seconds'],page_s=page['seconds'],crop_cpu_s=item['crop_cpu_s'],
                   target_count=len(extra),target_gpu_s=sum(v['seconds'] for v in extra.values()))
        row['model_s']=row['page_s']+row['target_gpu_s']
        row['silent_pass']=x['altered'] and d['final']=='MATCH'
        row['false_flag']=not x['altered'] and d['final']=='MISMATCH'
        row['rounding']='|'.join(row['rounding'])
        row['proposed']=json.dumps(row['proposed'],sort_keys=True)
        rows.append(row)
    def totals(data,col):
        a=[r[col] for r in data if not r['altered']]
        b=[r[col] for r in data if r['altered']]
        byid={r['source_id']:r[col] for r in data if not r['altered']}
        return dict(originals=len(a),cleared=a.count('MATCH'),false_flags=a.count('MISMATCH'),original_review=a.count('REVIEW'),
                    altered=len(b),detected=b.count('MISMATCH'),silent_passes=b.count('MATCH'),altered_review=b.count('REVIEW'),
                    pairs_solved=sum(r['altered'] and r[col]=='MISMATCH' and byid.get(r['source_id'])=='MATCH' for r in data),
                    total_review=a.count('REVIEW')+b.count('REVIEW'),correct_auto=a.count('MATCH')+b.count('MISMATCH'))
    methods={col:totals(rows,col) for col in ('single','initial','prior','final')}
    report=['GST-221 | repeat evaluation on previously used synthetic invoices','Stage      Cleared  False flags   Detected   Silent passes   Total reviews']
    for name,t in methods.items():
        report.append(f"{name:9s} {t['cleared']:3d}/197 {t['false_flags']:9d} {t['detected']:9d}/24 {t['silent_passes']:10d} {t['total_review']:15d}")
    t=methods['final']
    report += [f"Final | {t['original_review']} original and {t['altered_review']} altered in review | {t['pairs_solved']}/24 pairs solved",
               'ALERT: altered pages were cleared. Inspect errors.csv.' if t['silent_passes'] else 'No altered invoice cleared in this run.']
    times=sorted(r['model_s'] for r in rows);rate=.000608
    timing=dict(workers=workers,observed_worker_s=sum(workers.values()),model_s=sum(times),
                cpu_checks_s=sum(r['cpu_s']+r['crop_cpu_s'] for r in rows),
                target_reads=sum(r['target_count'] for r in rows),median_model_s=statistics.median(times),
                p95_model_s=times[math.ceil(.95*len(times))-1],assumed_gpu_usd_per_second=rate,
                model_only_usd=sum(times)*rate,worker_estimate_usd=sum(workers.values())*rate,
                worker_estimate_per_1000_usd=sum(workers.values())*rate*1000/len(rows),
                scope='Intervals overlap. Worker time includes model load and warm-up through last recorded response per worker. Estimates exclude unobserved time, failed work, CPU, RAM and transfer. Not a bill.')
    report.append('Model %.1fs | median %.2fs | p95 %.2fs | %d target reads | observed GPU estimate USD %.3f' %
                  (sum(times),timing['median_model_s'],timing['p95_model_s'],timing['target_reads'],timing['worker_estimate_usd']))
    metrics=dict(stages=methods,by_layout={a:totals([r for r in rows if r['layout']==a],'final')for a in sorted(set(r['layout'] for r in rows))},
            by_quality={a:totals([r for r in rows if r['quality']==a],'final')for a in sorted(set(r['quality'] for r in rows))},
            by_alteration={a:totals([r for r in rows if r['kind']==a],'final')for a in sorted(set(r['kind'] for r in rows if r['altered']))},
            review_reasons=collections.Counter(r['reason'] for r in rows if r['final']=='REVIEW'))
    bad=[r for r in rows if r['silent_pass'] or r['false_flag']]
    return {'decisions.csv':makecsv(rows),'errors.csv':makecsv(bad) if bad else makecsv(rows).splitlines()[0]+'\n',
            'metrics.json':json.dumps(metrics,indent=2),'timing.json':json.dumps(timing,indent=2),'summary.txt':'\n'.join(report)+'\n'}
