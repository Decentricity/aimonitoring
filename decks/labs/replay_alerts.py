from pathlib import Path
from datetime import datetime,timedelta,timezone
import json,urllib.request
alerts=json.loads((Path(__file__).parent/'data/alerts.json').read_text())
now=datetime.now(timezone.utc)
for a in alerts:
 a.pop('id',None)
 a['startsAt']=now.isoformat();a['endsAt']=(now+timedelta(minutes=10)).isoformat()
req=urllib.request.Request('http://localhost:9093/api/v2/alerts',data=json.dumps(alerts).encode(),headers={'Content-Type':'application/json'},method='POST')
with urllib.request.urlopen(req,timeout=5) as response: print('Replay status:',response.status)
