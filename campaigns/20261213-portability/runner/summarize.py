import json,sys
from pathlib import Path
d=Path('../raw')/sys.argv[1]
r=json.loads((d/'result.json').read_text())
p=json.loads((d/'power.json').read_text())
ret={k:v for k,v in r.items() if k!='steps'}
ret.update(exit=int((d/'exit').read_text()),stop=(d/'STOP').exists(),power=p,placement={},steps=[])
for f in d.glob('?.log'):
    ret['placement'][f.stem]=list(dict.fromkeys(line.strip() for line in f.read_text(errors='replace').splitlines() if any(x in line for x in ['model buffer size',' KV buffer size',' RS buffer size'])))
for s in r['steps']:
    ret['steps'].append(dict(label=s['label'],mem=s.get('mem'),ms={k:v['ms'] for k,v in s['replies'].items()},elapsed=s.get('elapsed'),state={k:v['state_bytes'] for k,v in s['replies'].items() if v['state_bytes']}))
print(json.dumps(ret))

