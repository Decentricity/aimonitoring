"""Optional localhost-only backends. These are isolated, unauthenticated training instances."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,csv,json,urllib.request,urllib.parse,urllib.error
D=Path(__file__).parent/'data'
BASE={'opensearch':'http://localhost:9200','elasticsearch':'http://localhost:9201','loki':'http://localhost:3100'}
def request(base,path,data=None,method=None,content_type='application/json'):
 if data is not None and not isinstance(data,bytes): data=json.dumps(data).encode()
 req=urllib.request.Request(base+path,data=data,method=method,headers={'Content-Type':content_type})
 with urllib.request.urlopen(req,timeout=30) as r:
  body=r.read();return json.loads(body) if body else {'status':r.status}
def import_data(engine):
 base=BASE[engine];rows=list(csv.DictReader((D/'logs.csv').open()))
 if engine=='loki':
  streams={}
  for r in rows:
   key=r['service'];stamp=str(int(datetime.fromisoformat(r['timestamp'].replace('Z','+00:00')).timestamp())*10**9)
   streams.setdefault(key,[]).append([stamp,json.dumps(r)])
  return request(base,'/loki/api/v1/push',{'streams':[{'stream':{'service':s},'values':v} for s,v in streams.items()]})
 mapping={'mappings':{'properties':{k:{'type':'keyword'} for k in ['evidence_id','service','severity','trace_id','phase']}}}
 mapping['mappings']['properties'].update(timestamp={'type':'date'},message={'type':'text'},latency_ms={'type':'integer'})
 try: request(base,'/training-logs',mapping,'PUT')
 except urllib.error.HTTPError as e:
  body=e.read().decode()
  if e.code!=400 or 'resource_already_exists_exception' not in body: raise RuntimeError(body) from e
 lines=[]
 for r in rows:
  r['latency_ms']=int(r['latency_ms']);lines.extend([json.dumps({'index':{'_index':'training-logs','_id':r['evidence_id']}}),json.dumps(r)])
 result=request(base,'/_bulk?refresh=true',('\n'.join(lines)+'\n').encode(),content_type='application/x-ndjson')
 if result.get('errors'): raise RuntimeError(json.dumps(result))
 return {'imported':len(rows),'errors':False}
def query(engine):
 base=BASE[engine]
 if engine=='opensearch':
  q="source=training-logs | where service = 'payment' and severity = 'ERROR' | where timestamp >= '2026-01-15T09:10:00Z' and timestamp < '2026-01-15T09:20:00Z' | stats count() as errors"
  return request(base,'/_plugins/_ppl',{'query':q})
 if engine=='elasticsearch':
  q='FROM training-logs | WHERE service == "payment" AND severity == "ERROR" | WHERE timestamp >= TO_DATETIME("2026-01-15T09:10:00Z") AND timestamp < TO_DATETIME("2026-01-15T09:20:00Z") | STATS errors = COUNT(*)'
  return request(base,'/_query',{'query':q})
 params=urllib.parse.urlencode({'query':'{service="payment"} | json | severity="ERROR"','start':'2026-01-15T09:10:00Z','end':'2026-01-15T09:20:00Z','limit':1000,'direction':'forward'})
 result=request(base,'/loki/api/v1/query_range?'+params)
 found=[json.loads(line) for stream in result['data']['result'] for _,line in stream['values']]
 found=[r for r in found if '2026-01-15T09:10:00Z'<=r['timestamp']<'2026-01-15T09:20:00Z']
 return {'matching_rows':len(found),'first_evidence':found[0]['evidence_id'] if found else None}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('engine',choices=list(BASE));p.add_argument('action',choices=['import','query']);a=p.parse_args()
 print(json.dumps(import_data(a.engine) if a.action=='import' else query(a.engine),indent=2))
