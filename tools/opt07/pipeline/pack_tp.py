"""Pack native quantized Qwen tensors by group. No float conversion."""
from pathlib import Path
import argparse
from contextlib import ExitStack
import json
import re
import zlib

import gguf
import numpy as np
from roster import roster
from inventory import inventory


def bounds(units, rank, width):
    # Boundaries use whole units. Extra blocks go to alternating ranks.
    return units*rank//width, units*(rank+1)//width


def slice_for(name, x, y, rank, width):
    key=name.split('.')[-2]
    if key in ('attn_output','ffn_down'):
        if x%256:raise ValueError('partial quantization block')
        a,b=bounds(x//256,rank,width)
        return a*256,b*256,0,y
    if key in ('ffn_gate','ffn_up'):
        if y%256:raise ValueError('partial FFN block')
        a,b=bounds(y//256,rank,width)
        return 0,x,a*256,b*256
    if key in ('attn_q','attn_k','attn_v','token_embd','output'):
        if name.endswith('.bias'):
            if x%width:raise ValueError('bias')
            return (*bounds(x,rank,width),0,1)
        if y%width:raise ValueError('uneven split')
        return (0,x,*bounds(y,rank,width))
    if key not in ('attn_norm','attn_q_norm','attn_k_norm','ffn_norm','output_norm'):
        raise ValueError(name)
    return 0,x,0,y


def pack(src,dest,hosts,groups):
    info=inventory(src)
    if info['arch'] not in ('qwen2','qwen3'):raise ValueError('architecture')
    if sum(w for w,n in groups)!=len(hosts) or sum(n for w,n in groups)!=info['block_count']:
        raise ValueError('incomplete roster or layers')
    if any(w not in (1,2,4,8) or n<=0 for w,n in groups):raise ValueError('group size')
    gg=gguf.GGUFReader(str(src))
    dest.mkdir(exist_ok=False)
    parts=[]
    specs=[]
    crcs=[0]*len(hosts)
    first=0
    for group,(width,layers) in enumerate(groups):
        for rank in range(width):
            parts.append(dict(group=group,width=width,local=rank,first=first,limit=first+layers,
                              rank=len(parts),weights=0))
            specs.append(f"{first} {first+layers}\n")
        first+=layers
    tied='output.weight' not in info['other']
    seen=set()
    with ExitStack() as stack:
        files=[stack.enter_context((dest/f'{i}.bin').open('xb')) for i in range(len(parts))]
        for t in sorted(gg.tensors,key=lambda t:t.data_offset):
            if t.name in seen:raise ValueError('duplicate tensor')
            seen.add(t.name)
            x,y=map(int,(*t.shape,1)[:2])
            raw=t.data.view(np.uint8).reshape(y,-1)
            stride=raw.shape[1]
            m=re.match(r'blk\.(\d+)\.',t.name)
            names=[t.name]
            if tied and t.name=='token_embd.weight' and len(groups)>1:
                names.append('output.weight')
            for name in names:
                total=0
                for i,p in enumerate(parts):
                    if m:
                        if not p['first']<=int(m[1])<p['limit']:continue
                    elif p['group']!=(0 if name=='token_embd.weight' else len(groups)-1):
                        continue
                    a,b,c,d=slice_for(name,x,y,p['local'],p['width'])
                    if (a*stride)%x or (b*stride)%x or b<=a or d<=c:
                        raise ValueError('invalid tensor boundary')
                    segment=raw[c:d,a*stride//x:b*stride//x]
                    size=segment.nbytes
                    specs[i]+=f"{name} {int(t.tensor_type)} {b-a} {d-c} {p['weights']} {size}\n"
                    for j in range(0,len(segment),512):
                        blob=segment[j:j+512].tobytes()
                        files[i].write(blob)
                        crcs[i]=zlib.crc32(blob,crcs[i])
                    p['weights']+=size
                    total+=size
                factor=1
                if 'norm.weight' in name:
                    factor=next(q['width'] for q in parts if (q['first']<=int(m[1])<q['limit'] if m else q['group']==len(groups)-1))
                if total!=int(t.n_bytes)*factor:raise ValueError('coverage '+name)
    for i,p in enumerate(parts):
        p['source']=str((dest/f'{i}.bin').resolve())
        p['ranges']=[[0,p['weights']]]
        p['need']=p['weights']+(p['limit']-p['first'])*4096*512//p['width']
        print(hosts[i],p['group'],p['local'],round(p['need']/2**20,1),flush=True)
    config=dict(hosts=hosts,model=info if info['arch']=='qwen3' else None,temporary=True,
                crcs=crcs,specs=specs,groups=groups,layout=dict(parts=parts,file=str(src)))
    (dest/'plan.json').write_text(json.dumps(config,default=int))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('model',type=Path)
    ap.add_argument('dest',type=Path)
    ap.add_argument('workers')
    ap.add_argument('groups',help='width x layers, e.g. 2x18,2x18')
    args=ap.parse_args()
    pack(args.model.resolve(),args.dest.resolve(),roster(args.workers),
         [tuple(map(int,g.split('x'))) for g in args.groups.split(',')])
