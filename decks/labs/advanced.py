"""Optional actual library experiments. Install requirements-lab.txt first."""
from pathlib import Path
import argparse,json,re
import pandas as pd
from lab import score
D=Path(__file__).resolve().parent/'data'
def sql():
 import duckdb
 db=duckdb.connect()
 print(db.execute("SELECT service, count(*) AS errors FROM read_csv_auto(?) WHERE severity='ERROR' AND timestamp >= TIMESTAMPTZ '2026-01-15 09:10:00+00' AND timestamp < TIMESTAMPTZ '2026-01-15 09:20:00+00' GROUP BY service ORDER BY service",[str(D/'logs.csv')]).fetchall())
def logs():
 from drain3 import TemplateMiner
 from sentence_transformers import SentenceTransformer
 from sklearn.cluster import DBSCAN
 frame=pd.read_csv(D/'logs.csv');miner=TemplateMiner();cluster_ids=[]
 for message in frame.message: cluster_ids.append(miner.add_log_message(message)['cluster_id'])
 templates=[miner.drain.id_to_cluster[cid].get_template() for cid in cluster_ids]
 unique=sorted(set(templates));model=SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')
 vectors=model.encode(unique,normalize_embeddings=True);clusters=DBSCAN(eps=.3,min_samples=1,metric='cosine').fit_predict(vectors)
 print(json.dumps([{'template':t,'count':templates.count(t),'cluster':int(c)} for t,c in zip(unique,clusters)],indent=2))
 print('Model-dependent clusters are candidates. Compare representative messages, counts, and severity manually.')
def forest():
 from sklearn.ensemble import IsolationForest
 import numpy as np
 f=pd.read_csv(D/'series.csv');v=f.value
 x=pd.DataFrame({'value':v,'lag1':v.shift(1),'mean6':v.shift(1).rolling(6).mean(),'delta':v.diff()})
 train=(f.t<192)&x.notna().all(axis=1);valid=(f.t>=192)&(f.t<240);test=f.t>=240
 model=IsolationForest(random_state=41,n_estimators=100).fit(x[train]);val_scores=-model.score_samples(x[valid]);threshold=np.quantile(val_scores,.99)
 pred=-model.score_samples(x[test])>threshold
 print('Threshold from validation only:',threshold);print(score(pred.tolist(),f.loc[test,'label'].tolist()))
 print('Batch scoring in chronological groups of 24; each feature uses only current/past observations.')
 for start in range(240,360,24): print(start,int((-model.score_samples(x.iloc[start:start+24])>threshold).sum()))
def chronos():
 from chronos import Chronos2Pipeline
 import numpy as np
 f=pd.read_csv(D/'series.csv');f['timestamp']=pd.date_range('2026-01-01',periods=len(f),freq='h');f['item_id']='synthetic'
 model=Chronos2Pipeline.from_pretrained('amazon/chronos-2',device_map='cpu')
 results=[]
 for origin in range(240,360,24):
  context=f.iloc[:origin][['item_id','timestamp','value']]
  forecast=model.predict_df(context,prediction_length=24,quantile_levels=[.1,.5,.9],id_column='item_id',timestamp_column='timestamp',target='value')
  actual=f.iloc[origin:origin+24].reset_index(drop=True);forecast=forecast.reset_index(drop=True)
  for i,row in forecast.iterrows(): results.append({'t':int(actual.iloc[i].t),'actual':float(actual.iloc[i].value),'label':int(actual.iloc[i].label),'lower':float(row['0.1']),'median':float(row['0.5']),'upper':float(row['0.9'])})
 out=pd.DataFrame(results);out.to_csv(D/'chronos_results.csv',index=False)
 print(score(((out.actual<out.lower)|(out.actual>out.upper)).tolist(),out.label.tolist()))
 print('80% interval exceedance is an anomaly heuristic, not a calibrated incident probability. Results saved to data/chronos_results.csv.')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('exercise',choices=['sql','logs','forest','chronos']);a=p.parse_args();globals()[a.exercise]()
