"""Create a Qwen2.5 14B plan for any ordered subset of enrolled workers."""
import argparse
import json
import sys
from pathlib import Path
from stage import NODES, fit
from manifest import specs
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
    args=ap.parse_args()
    names=roster(args.workers)
    info=json.loads((fit/'qwen2.5-coder-14b.json').read_text())
    stages=estimate(info,len(names),args.context)
    for h,p in zip(names,stages):
        print(h,p['first'],p['limit'],round(p['need']/2**20,1),'MiB plus 256 MiB reserve')
    if args.save:
        if args.save.exists():raise FileExistsError(args.save)
        layout=split(info,len(names),False,args.context)
        data=dict(hosts=names,layout=layout,specs=specs(layout),crcs=checks(layout))
        with args.save.open('x') as f:json.dump(data,f)
