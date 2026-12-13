from pathlib import Path
import json,statistics
from compare import generate
def read(p):return json.loads(Path(p).read_text())
rows=[]
for name,cfg in read('queue.json').items():
 p=Path('raw')/name
 if not (p/'exit').exists():continue
 r=read(p/'result.json')
 assert r['status']=='pass' and r['cfg']==cfg and (p/'exit').read_text().strip()=='0'
 assert not (p/'STOP').exists() and set(r['exits'].values())=={0}
 delta=max(abs(x-y) for x,y in zip(r['after'],r['cold']))
 assert delta<=32
 for k in cfg['plans']:
  s={x['label']:x['replies'][k] for x in r['steps'] if k in x['replies']}
  assert s['load-'+k]['trained']>=cfg['ctx'] and s['load-'+k]['extra_used']==cfg['depth']
  assert len(s['control']['tokens'])==32
  assert s['control']['tokens']==s['decode0']['tokens']+s['decode1']['tokens']
  assert s['save1']['state_bytes']>s['save0']['state_bytes']>0
  for i in (0,1):
   a=s['save'+str(i)];b=s['restore'+str(i)]
   assert b['state_bytes']==a['state_bytes'] and b['extra_used']==a['state_used']==cfg['depth']+16*i
   assert not s['park'+str(i)]['extra_used']
  assert not s['park2']['extra_used']
  marker=cfg['markers'][k]
  text=s['control']['text'].split('<|')[0].strip()
  assert marker in text or not r['recall'][k]
  rows.append((cfg['depth'],k,cfg['pos'],text==marker,s['save0']['state_bytes'],s['restore0']['ms'],s['restore1']['ms'],delta))
  if text!=marker:print(name,k,'non-exact',repr(text[:90]))
for n in sorted(set(t[0] for t in rows)):
 a=[t for t in rows if t[0]==n]
 print(n,len(a),sum(t[3] for t in a),'exact',round(a[0][4]/2**20,2),'MiB',round(statistics.median(m for t in a for m in t[5:7]),2),'ms',max(t[-1] for t in a),'MiB delta')
generate()
if Path('terminal.json').exists():assert len(rows)==16
