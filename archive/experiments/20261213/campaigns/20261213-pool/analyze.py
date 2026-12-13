from pathlib import Path
import json,statistics as st,csv,collections
r=json.loads(Path('raw/pool64/result.json').read_text())
print(r['status'],r.get('error'),len(r['races']),len(r['checks']),r['mismatches'])
def items(label,k):
 return [s['replies'][k] for s in r['steps'] if s['label']==label]
rows=[]
for k in 'ab':
 controls={x['slot']:x['tokens'] for x in items('control',k)}
 print(k,len(controls),'distinct outputs',len(set(map(tuple,controls.values()))),'total state MiB',round(sum(x['state_bytes'] for x in items('save',k))/2**20,2))
 for mode in ['queue','cpu','p1','p2','p4']:
  runs=items(mode+'-run',k)
  for i,x in enumerate(runs):
   restore=items(mode+'-restore',k)[i]['ms']
   if mode=='queue':
    y=items('queue-finish',k)[i]
    fg=x['ms']
    base=fg+items('queue-free',k)[i]['ms']+restore
    tt=base+y['gaps'][0]
    total=base+y['ms']
    ok=x['tokens']==controls[0] and y['tokens']==controls[1]
   else:
    fg=restore+x['foreground_ms']
    tt=restore+x['first_bg']
    total=restore+x['ms']
    ok=x['foreground']==controls[0] and x['tokens']==controls[1]
   rows.append(dict(model=k,mode=mode,trial=i,active=fg,first=tt,total=total,match=ok))
  vals=[v for v in rows if v['model']==k and v['mode']==mode]
  if vals:print(mode,len(vals),*[round(st.median(v[f] for v in vals),1) for f in ('active','first','total')],all(v['match'] for v in vals))
 if r['status']=='pass':
  assert len(controls)==32 and all(len(x)==16 for x in controls.values())
  assert collections.Counter(x['slot'] for x in items('resume',k))=={i:2 for i in range(32)}
  assert len(items('reply',k))==12 and all({x['slot'] for x in items('reply',k)[i:i+2]}=={0,1} for i in range(0,12,2))
  for label in ['resume','reply']:
   assert all(x['tokens']==controls[x['slot']] for x in items(label,k))
  print('median restore ms',round(st.median(x['ms'] for x in items('switch',k)),2))
if r['status']=='pass':
 assert len(rows)==30 and all(x['match'] for x in rows) and not r['mismatches']
 assert len(r['races'])==6 and all(x['retried'] and set(x['winners'])=={'a','b'} for x in r['races'])
 print('memory delta', [x-y for x,y in zip(r['after'],r['cold'])], 'available', r['checks'][0]['available'],r['checks'][-1]['available'])
 with open('trials.csv','w') as f:
  w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
