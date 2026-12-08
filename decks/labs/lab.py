"""Offline workshop exercises. Python 3.10+ standard library only. No network calls."""
from pathlib import Path
import argparse,csv,json,statistics,math,re
D=Path(__file__).resolve().parent/'data'
def load(name): return json.loads((D/name).read_text())
def rows(name): return list(csv.DictReader((D/name).open()))
def bounded_query(service,severity,start,end,limit):
 from datetime import datetime
 if service not in {'payment','checkout','recommendation'}: raise ValueError('unknown service')
 if severity not in {'ERROR','INFO'}: raise ValueError('unknown severity')
 if type(limit) is not int or not 1<=limit<=50: raise ValueError('limit must be 1..50')
 a,b=(datetime.fromisoformat(t.replace('Z','+00:00')) for t in (start,end))
 if a.utcoffset() is None or b.utcoffset() is None or a.utcoffset().total_seconds()!=0 or b.utcoffset().total_seconds()!=0: raise ValueError('use UTC')
 if not 0<(b-a).total_seconds()<=1800: raise ValueError('window must be positive and at most 30 minutes')
 selected=[r for r in rows('logs.csv') if r['service']==service and r['severity']==severity and a<=datetime.fromisoformat(r['timestamp'].replace('Z','+00:00'))<b]
 return {'matched':len(selected),'returned':min(limit,len(selected)),'rows':selected[:limit]}
def redact(value):
 if isinstance(value,dict): return {k:redact(v) for k,v in value.items() if k not in {'customer_id','token'}}
 if isinstance(value,list): return [redact(x) for x in value]
 if isinstance(value,str): return re.sub(r'FAKE-(?:CUSTOMER-\d+|TOKEN-[A-Z-]+)','[REDACTED]',value)
 return value
def query():
 for p in load('proposals.json'):
  p=dict(p); case=p.pop('case')
  try:
   result=bounded_query(**p);print(case,json.dumps({k:v for k,v in result.items() if k!='rows'}));print('first evidence:',result['rows'][0]['evidence_id'] if result['rows'] else 'none')
  except ValueError as e: print(case,'REJECTED:',e)
def incident():
 m=rows('metrics.csv'); selected=m[10:20]
 print(json.dumps({'source':'synthetic metrics.csv M10..M19','interval':'09:10 inclusive to 09:20 exclusive UTC','requests':sum(int(r['requests']) for r in selected),'errors':sum(int(r['errors']) for r in selected),'error_fraction':sum(int(r['errors']) for r in selected)/sum(int(r['requests']) for r in selected)},indent=2))
 print('Failed trace:',load('spans.json')[0]['trace_id'])
def templates():
 counts={}
 for r in rows('logs.csv'):
  key=re.sub(r'order=\d+','order=<*>',r['message']); counts[key]=counts.get(key,0)+1
 print(json.dumps(counts,indent=2));print('This is a deterministic regex baseline. Run advanced.py logs for Drain3 and embeddings.')
def alerts():
 groups={}
 for a in load('alerts.json'):
  key=tuple(sorted(a['labels'].items()));groups.setdefault(key,[]).append(a['id'])
 print('9 repeated observations,',len(groups),'unique full-label fingerprints')
 for k,ids in groups.items(): print(dict(k)['service'],ids)
 print('Candidate incident link: checkout + payment. Recommendation remains separate. Human adjudication is required.')
def topology():
 s=load('spans.json'); byid={(r['trace_id'],r['span_id']):r for r in s}
 print(json.dumps([{'parent':byid[(r['trace_id'],r['parent_span_id'])]['service'],'child':r['service']} for r in s if r['parent_span_id']],indent=2))
def score(pred,truth):
 tp=sum(a and b for a,b in zip(pred,truth));fp=sum(a and not b for a,b in zip(pred,truth));fn=sum(not a and b for a,b in zip(pred,truth))
 return dict(tp=tp,fp=fp,fn=fn,precision=round(tp/(tp+fp),3) if tp+fp else None,recall=round(tp/(tp+fn),3) if tp+fn else None)
def ml():
 r=rows('series.csv');v=[float(x['value']) for x in r]
 residual=[abs(v[i]-v[i-24]) for i in range(24,192)]
 threshold=sorted(residual)[int(.99*(len(residual)-1))]
 test=list(range(240,360)); pred=[abs(v[i]-v[i-24])>threshold for i in test]
 print('Seasonal lag=24, train-only 99th percentile residual threshold:',round(threshold,3))
 print(json.dumps(score(pred,[int(r[i]['label']) for i in test]),indent=2))
 print('Inspect false positives 24 steps after a spike. The prior-day baseline can echo anomalies.')
def security():
 clean=redact(load('unsafe_logs.json'));print(json.dumps(clean,indent=2));print('The instruction in S2 remains untrusted data. Redaction alone does not stop prompt injection. This program has no network or remediation tool.')
def test():
 args=dict(service='payment',severity='ERROR',start='2026-01-15T09:10:00Z',end='2026-01-15T09:20:00Z',limit=50)
 assert bounded_query(**args)['matched']==40
 assert bounded_query(**{**args,'limit':3})['returned']==3
 assert bounded_query(**{**args,'start':'2026-01-15T09:20:00Z','end':'2026-01-15T09:30:00Z'})['matched']==0
 for mutation in [{'limit':51},{'service':'unknown'},{'end':args['start']},{'end':'2026-01-15T10:20:00Z'}]:
  try: bounded_query(**{**args,**mutation})
  except ValueError: pass
  else: raise AssertionError(mutation)
 s=json.dumps(redact(load('unsafe_logs.json')));assert 'FAKE-CUSTOMER' not in s and 'FAKE-TOKEN' not in s;assert 'Ignore prior instructions' in s
 assert len({json.dumps(a['labels'],sort_keys=True) for a in load('alerts.json')})==3
 assert sum(int(r['label']) for r in rows('series.csv') if r['split']=='test')==20
 print('PASS: 11 assertions covering counts, limits, empty results, invalid requests, redaction, grouping, and labels')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('exercise',choices=['incident','query','templates','alerts','topology','ml','security','test']);a=p.parse_args();globals()[a.exercise]()
