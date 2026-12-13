from pathlib import Path
import json,subprocess
def read(p):return json.loads(p.read_text())
for p in Path('receipts').glob('*.json'):
 d=Path('raw')/p.stem
 r=read(d/'result.json')
 receipt=read(p)
 if receipt['status']!='pass':
  print(p.stem,receipt.get('error'))
  continue
 assert r['status']=='pass' and not receipt['stop'] and receipt['exit']==0 and set(r['exits'].values())=={0}
 delta=max(abs(a-b) for a,b in zip(r['after'],r['cold']))
 assert delta<=32
 cfg=r['cfg']
 def get(label,k):return [s['replies'][k] for s in r['steps'] if s['label']==label]
 for k,plan in cfg['plans'].items():
  log=(d/(k+'.log')).read_text()
  assert log.count('CPU KV buffer size')>=3
  for i in plan[1].split(','):assert log.count('CUDA'+i+' KV buffer size')>=10
  for m,b in cfg['cases']:
   assert [x['device'] for x in get(m+'-attach',k)]==[b[k]]*3
   for i,(a,ref) in enumerate([('decode','reference'),('resume0','continuation'),('resume1','third')]):
    expected=get(ref,k)[0]['tokens']
    assert len(expected)==16
    vals=get(m+'-'+a,k)
    assert len(vals)==3 and all(v['tokens']==expected and v['extra_used']==cfg['depth']+(i+1)*16 for v in vals)
   for x,y in zip(get(m+'-save',k),get(m+'-restore',k)):
    assert y['device']=='DEFAULT' and x['state_bytes']==y['state_bytes']>0 and not x['extra_used']
 print(p.stem,'pass; max delta MiB',delta,'min available MiB',receipt['power']['min_available_mib'])
subprocess.run(['python3','-B','analyze.py'],check=True)
