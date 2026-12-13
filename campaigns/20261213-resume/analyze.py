from pathlib import Path
from statistics import median
import json,csv
out=[]
for p in sorted(Path('raw').glob('*/result.json')):
 r=json.loads(p.read_text())
 if r['status']!='pass' or not Path('receipts',p.parent.name+'.json').exists():continue
 for m in ['host','gpu']:
  def steps(label):return [s for s in r['steps'] if s['label']==m+'-'+label]
  def seconds(label):return [s['elapsed'] for s in steps(label)]
  def total(*labels):return round(median([sum(t) for t in zip(*map(seconds,labels))]),3)
  assert len(steps('resume1'))==3
  out.append(dict(case=p.parent.name,initial=m,attach=total('attach'),decode16=total('decode'),save=total('save'),restore=total('restore'),restore_decode16=total('restore','resume0'),roundtrip16=total('save','restore','resume0'),resume32=total('restore','resume0','resume1'),saved_MiB=round(sum(x['state_bytes'] for x in steps('save')[0]['replies'].values())/2**20,2),gpu_delta_MiB=median([sum(a['mem'])-sum(b['mem']) for a,b in zip(steps('restore'),steps('save'))])))
if out:
 with open('resume.csv','w') as f:
  w=csv.DictWriter(f,fieldnames=out[0]);w.writeheader();w.writerows(out)
