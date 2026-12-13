"""Reconstruct placement, token parity and schedule timing from each native receipt."""
from pathlib import Path
from collections import Counter
import json, statistics, csv
from compare import generate
root=Path(__file__).resolve().parent
def read(p):return json.loads((root/p).read_text())
def verify(name,cfg):
 d=Path('raw')/name
 r=read(d/'result.json')
 receipt=read(Path('receipts')/(name+'.json'))
 assert r['cfg']==cfg and not receipt['stop'] and receipt['exit']==0 and r['status']==receipt['status']=='pass'
 assert not r['mismatches'] and set(r['exits'].values())=={0}
 assert len(r['races'])==cfg['rounds'] and all(x['retried'] and set(x['winners'])=={'a','b'} for x in r['races'])
 assert len(r['checks'])==cfg['slots']
 delta=max(abs(a-b) for a,b in zip(r['cold'],r['after']))
 assert delta<=32
 rows=[]
 for k,(model,ids,split) in cfg['plans'].items():
  def get(tag):return [s['replies'][k] for s in r['steps'] if s['label']==tag]
  log=(root/d/(k+'.log')).read_text(errors='replace')
  assert 'CPU KV buffer size' in log and set(r['cost'][k])==set(ids.split(','))
  for i in ids.split(','):
   dev='CUDA'+i if int(i)<6 else 'Vulkan'+str(int(i)-6)
   assert dev+' model buffer size' in log
  controls={x['slot']:x['tokens'] for x in get('control')}
  assert set(controls)==set(range(cfg['slots'])) and all(len(t)==16 for t in controls.values())
  assert Counter(x['slot'] for x in get('resume'))=={i:2 for i in controls}
  assert len(get('reply'))==cfg['rounds']*2
  for j,race in enumerate(r['races']):
   win=race['winners'][k]
   assert [x['slot'] for x in get('reply')[2*j:2*j+2]]==[win,1-win]
  assert all(x['tokens']==controls[x['slot']] for x in get('resume')+get('reply'))
  def med(values):return round(statistics.median(values),2)
  row=dict(case=name,model=model,cards=ids,split=split,distinct=len(set(map(tuple,controls.values()))),state_MiB=round(sum(x['state_bytes'] for x in get('save'))/2**20/cfg['slots'],2),restore_ms=med(x['ms'] for x in get('switch')),delta_MiB=delta)
  for mode in ['queue','cpu','p1','p2','p4']:
   runs=get(mode+'-run')
   assert len(runs)==cfg['reps']
   totals=[];fg=[];first=[]
   for i,x in enumerate(runs):
    restore=get(mode+'-restore')[i]
    assert restore['device']==('CPU' if mode=='cpu' else 'DEFAULT')
    if mode=='queue':
     y=get('queue-finish')[i]
     assert x['tokens']==controls[0] and y['tokens']==controls[1]
     base=x['ms']+get('queue-free')[i]['ms']+restore['ms']
     totals.append(base+y['ms']);fg.append(x['ms']);first.append(base+y['gaps'][0])
    else:
     assert x['foreground']==controls[0] and x['tokens']==controls[1]
     totals.append(restore['ms']+x['ms']);fg.append(restore['ms']+x['foreground_ms']);first.append(restore['ms']+x['first_bg'])
   for key,values in [('total',totals),('active',fg),('first',first)]:row[mode+'_'+key+'_ms']=med(values)
  rows.append(row)
 return rows
if __name__=='__main__':
 import os
 os.chdir(root)
 rows=[]
 for name,cfg in read('queue.json').items():
  p=Path('receipts')/(name+'.json')
  if not p.exists():continue
  if read(p)['status']!='pass':
   print(name,'failed',read(p).get('error'));continue
  rows.extend(verify(name,cfg))
  print(name,'verified')
 if rows:
  with open('comparison.csv','w') as f:
   w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
 if Path('terminal.json').exists():
  t=read('terminal.json')
  assert t['exit']==0 and t['restoration']=='restored' and len(rows)==2*len(read('queue.json'))
