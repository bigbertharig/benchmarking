import json,collections
from pathlib import Path
from compare import generate
for p in sorted(Path('receipts').glob('*.json')):
 d=Path('raw')/p.stem
 receipt=json.loads(p.read_text())
 r=json.loads((d/'result.json').read_text())
 if r['status']!='pass':
  print(p.stem,r.get('error'))
  continue
 assert receipt['status']=='pass' and receipt['exit']==0 and not receipt['stop'] and set(r['exits'].values())=={0}
 for k in ('a','b'):
  seq=[(s['label'],s['replies'][k]) for s in r['steps'] if k in s['replies']]
  control=dict(seq)['control']['tokens']
  size=dict(seq)['park']['state_bytes']
  assert len(control)==208 and size>0
  foreground=[]
  count=collections.Counter()
  for label,x in seq:
   if label=='warmup' or label.endswith('-solo'):foreground.extend(x['tokens'])
   if label.endswith('-restore'):
    assert x['device']==('CPU' if label.startswith('host') else 'DEFAULT') and x['state_bytes']==size
   if label.endswith('-duet'):
    foreground.extend(x['foreground'])
    assert x['tokens']==control[16:32] and len(x['gaps'])==16
   count[label]+=1
  assert foreground==control
  for mode in ('host','gpu'):
   for phase in ('restore','duet','detach','solo'):assert count[mode+'-'+phase]==3
  log=(d/(k+'.log')).read_text()
  assert log.count('CPU KV buffer size')>=3
  for card in r['cfg']['plans'][k][1].split(','):assert log.count('CUDA'+card+' KV buffer size')>=6
 delta=max(abs(a-b) for a,b in zip(r['after'],r['cold']))
 assert delta<=32
 print(p.stem,'pass, delta MiB',delta,'min available MiB',int(receipt['power']['min_available_mib']))
generate()
