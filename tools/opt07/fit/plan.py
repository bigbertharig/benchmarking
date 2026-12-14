"""Plan a contiguous layer split, reserving space for FP16 KV at a short context."""
import json,sys,re
from pathlib import Path
import gguf
from functools import lru_cache
from itertools import accumulate

def placement(layers, first, last, n):
    sums=[0,*accumulate(layers)]
    @lru_cache(None)
    def best(rank,a):
        opts=[]
        stop=len(layers)-(n-rank-1)
        for b in ([stop] if rank==n-1 else range(a+1,stop+1)):
            load=sums[b]-sums[a]+(first if not rank else 0)+(last if rank==n-1 else 0)
            rest, spans=best(rank+1,b) if rank+1<n else (0,[])
            opts.append((max(load,rest),[(a,b,load)]+spans))
        return min(opts)
    return best(0,0)

def plan(info,n=7,ctx=512):
    other=info["other"]
    first=other["token_embd.weight"]
    last=sum(other.values())-first
    dim=info.get("attention.key_length",info["embedding_length"]//info["attention.head_count"])
    per=2*ctx*info["attention.head_count_kv"]*(dim+info.get("attention.value_length",dim))
    peak,spans=placement([v+per for v in info["layers"]],first,last,n)
    return dict(peak=peak,spans=spans,kv_per_layer=per,context=ctx)

def split(info,n,share_vocab,ctx=512):
    if not share_vocab:
        layout=plan(info,n,ctx)
    else:
        if len(info["layers"])%n: raise ValueError("non-uniform layer count")
        count=len(info["layers"])//n
        layout=dict(context=ctx,kv_per_layer=plan(info,n,ctx)["kv_per_layer"],
                    spans=[[i*count,(i+1)*count,0] for i in range(n)])
    gg=gguf.GGUFReader(info["file"])
    parts=[]
    covered=0
    for rank,(a,b,need) in enumerate(layout['spans']):
        ranges=[]
        for t in gg.tensors:
            m=re.match(r'blk\.(\d+)\.',t.name)
            start,end=int(t.data_offset),int(t.data_offset+t.n_bytes)
            if m:
                if not a<=int(m[1])<b: continue
            elif share_vocab and t.name in ("token_embd.weight","output.weight"):
                if len(t.shape)!=2 or t.shape[1]%n or t.n_bytes%n:
                    raise ValueError("cannot split vocabulary by rows")
                start+=rank*int(t.n_bytes)//n
                end=start+int(t.n_bytes)//n
            elif rank!=(0 if t.name=="token_embd.weight" else n-1):
                continue
            ranges.append([start,end])
            covered+=end-start
        merged=[]
        for start,end in sorted(ranges):
            if merged and start==merged[-1][1]: merged[-1][1]=end
            else: merged.append([start,end])
        weights=sum(end-start for start,end in merged)
        calc=weights+(b-a)*layout["kv_per_layer"]
        if not share_vocab and calc!=need: raise ValueError("tensor accounting")
        parts.append(dict(rank=rank,first=a,limit=b,need=calc,weights=weights,ranges=merged))
    if covered!=sum(info['layers'])+sum(info['other'].values()): raise ValueError("coverage")
    last=0
    for a,b in sorted(span for p in parts for span in p['ranges']):
        if a<last or b>info['bytes']: raise ValueError("overlap or short file")
        last=b
    layout.update(file=info["file"],size=info["bytes"],weights=covered,parts=parts,
                  spans=[[p['first'],p['limit'],p['need']] for p in parts],
                  peak=max(p['need'] for p in parts),shared_vocab=share_vocab)
    return layout

if __name__=="__main__":
    info=json.loads(Path(sys.argv[1]).read_text())
    print(json.dumps(split(info,int(sys.argv[2]),"--share-vocab" in sys.argv)))
