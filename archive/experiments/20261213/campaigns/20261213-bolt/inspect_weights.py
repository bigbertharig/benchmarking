from pathlib import Path
import json,collections,sys
sys.path.insert(0,str(Path.home()/'llama.cpp/gguf-py'))
from gguf import GGUFReader
f,=Path('/media/bryan/shared/models/nemotron-3.5-bolt-74b-a9b').glob('*.gguf')
r=GGUFReader(str(f))
sizes=collections.Counter()
other={}
for t in r.tensors:
 if t.name.startswith('blk.'):sizes[int(t.name.split('.')[1])]+=int(t.n_bytes)
 else:other[t.name]=int(t.n_bytes)
print(f.name,f.stat().st_size,len(sizes),other)
print([round(x/1048576) for i,x in sorted(sizes.items())])
Path('weights.json').write_text(json.dumps(dict(name=f.name,size=f.stat().st_size,blocks=sizes,other=other),indent=2))
