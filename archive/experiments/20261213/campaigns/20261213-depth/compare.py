import json,csv
from pathlib import Path
def generate():
 rows=[]
 for f in sorted(Path('raw').glob('d*/result.json')):
  r=json.loads(f.read_text())
  if r['status']!='pass':continue
  for k,v in r['cfg']['plans'].items():
   steps={s['label']:s['replies'][k] for s in r['steps'] if k in s['replies']}
   rows.append(dict(model=v[0],depth=r['cfg']['depth'],position=r['cfg']['pos'],recall=r['recall'][k],state_MiB=round(steps['save0']['state_bytes']/2**20,2),advanced_MiB=round(steps['save1']['state_bytes']/2**20,2),restore_ms=round(steps['restore0']['ms'],2),resume_ms=round(steps['restore1']['ms'],2)))
 if rows:
  with open('comparison.csv','w') as h:
   w=csv.DictWriter(h,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
