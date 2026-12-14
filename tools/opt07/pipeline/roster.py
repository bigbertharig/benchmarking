"""Create a Qwen2.5 14B or dense Qwen3 plan for any ordered subset of enrolled workers."""
import argparse
import json
import sys
from pathlib import Path
from stage import NODES, fit
from manifest import specs, tie_output
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'fit'))
from plan import plan, split
from check import checks

def roster(numbers):
    names=['worker-'+str(int(n)) for n in numbers.split(',')]
    if not 1<=len(names)<=48 or len(set(names))!=len(names) or any(h not in NODES for h in names):
        raise ValueError('specify unique enrolled workers, one or more layers each')
    return names

def estimate(info,n,cap):
    if not 1<=n<=len(info['layers']) or not 1<=cap<=8192:
        raise ValueError('invalid count or context')
    p=plan(info,n,cap)
    return [dict(first=a,limit=b,need=size) for a,b,size in p['spans']]

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('workers',help='ordered worker numbers, comma separated')
    ap.add_argument('--context',type=int,default=4096)
    ap.add_argument('--save',type=Path,help='write complete plan after computing checksums')
    ap.add_argument('--gguf',type=Path,help='Qwen3 0.6B, 1.7B, 4B or 8B GGUF')
    ap.add_argument('--temporary',action='store_true',help='load into worker temporary storage per session')
    args=ap.parse_args()
    names=roster(args.workers)
    info=json.loads((fit/'qwen2.5-coder-14b.json').read_text())
    if args.gguf:
        from inventory import inventory
        from chat import geometry
        info=inventory(args.gguf)
    stages=estimate(info,len(names),args.context)
    tied="output.weight" not in info["other"]
    if tied and len(names)>1:stages[-1]["need"]+=info["other"]["token_embd.weight"]
    for h,p in zip(names,stages):
        print(h,p['first'],p['limit'],round(p['need']/2**20,1),'MiB plus 256 MiB reserve')
    if args.save:
        if args.save.exists():raise FileExistsError(args.save)
        layout=split(info,len(names),False,args.context)
        manifest=specs(layout)
        if tied:tie_output(layout,manifest)
        if args.gguf:geometry(info,manifest)
        data=dict(hosts=names,layout=layout,specs=manifest,crcs=checks(layout),
                  model=info if args.gguf else None,temporary=args.temporary)
        with args.save.open('x') as f:json.dump(data,f,default=int)
