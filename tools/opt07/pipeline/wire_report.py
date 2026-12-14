"""Check complete requests, reference inputs and measured per-rank traffic."""
import csv
import json
from pathlib import Path
from statistics import median
import sys

MODES=('fp32','fp16','q8','fp32-pool','fp16-pool','q8-pool','scatter-pool','q4-pool','q4-fused','q8-fused','q4-neon','q8-neon')


def measure(folder):
    log=[json.loads(line) for line in (folder/'events.jsonl').read_text().splitlines()]
    start=log[0]
    hosts=start['hosts']
    if (json.loads((folder/'receipt.json').read_text())['exit_code'] or
            log[-1].get('codes')!=[0]*len(hosts) or start['groups']!=[list(range(len(hosts)))]):
        raise ValueError('incomplete or unsupported placement')
    requests=[e for e in log if e['event']=='request']
    replies=[e for e in log if e['event']=='reply']
    modes=list(dict.fromkeys(r['mode'] for r in replies))
    if not modes or modes[0]!='fp32' or len(replies)!=len(requests) or len(replies)!=4*len(modes):
        raise ValueError('missing rounds')
    ref=replies[0]
    model=requests[0]['model']
    dim={'Qwen3-4B-Q4_K_M.gguf':2560,'Qwen3-8B-Q4_K_M.gguf':4096}[model]
    peers=[]
    health=[]
    for host in hosts:
        lines=[s.split() for s in (folder/(host+'.log')).read_text().splitlines() if s]
        health.append(next(row[1:] for row in lines if row[0]=='closed'))
        chunks=[row[1:] for row in lines if row[0]=='wire']
        if len(chunks)!=12*len(replies):raise ValueError('missing transfer stats')
        peers.append(chunks)
    results={m:[] for m in modes}
    for j,(req,r) in enumerate(zip(requests,replies)):
        mode=r['mode']
        if (req['prompt']!=requests[0]['prompt'] or req['model']!=model or req['mode']!=mode
                or req['round']!=r['round'] or r['round']!=len(results[mode])
                or r['forced']!=(ref['ids'] if r['round'] else None) or len(r['ids'])!=12):
            raise ValueError('mismatched workloads')
        seconds=0
        for k,pos in enumerate([0]+list(range(5,16))):
            mode_id=MODES.index(mode)
            unit=(256,128,68,256,128,68,256,36,36,68,36,68)[mode_id]
            raw=73*(1 if k else 5)*(dim//64)*unit
            steps=len(hosts).bit_length()-1
            expected=(raw+8)*steps
            if mode=='scatter-pool':
                expected=2*raw*(len(hosts)-1)//len(hosts)+8*steps
            records=[peer[j*12+k] for peer in peers]
            if any(list(map(int,row[:3]))!=[pos,mode_id,expected] for row in records):
                raise ValueError((j,k,expected,records))
            if k:seconds+=max(float(row[3]) for row in records)
        results[mode].append((r,seconds/11,expected))
    # Changing how a given precision is computed must preserve every
    # prediction and winning score, including the initial unforced round.
    for base,variant in (("q4-pool","q4-fused"),("q4-pool","q4-neon"),
                         ("q8-pool","q8-fused"),("q8-pool","q8-neon")):
        if base in results and variant in results:
            for (a,_,_),(b,_,_) in zip(results[base],results[variant]):
                if a["ids"]!=b["ids"] or a["logits"]!=b["logits"]:
                    raise ValueError("codec parity failed: "+variant)
    for mode,items in results.items():
        if len(items)!=4:raise ValueError('unbalanced')
        free=items[0][0]
        matches=[sum(x==y for x,y in zip(r['ids'],ref['ids'])) for r,_,_ in items[1:]]
        rates=[round(r['tps'],5) for r,_,_ in items[1:]]
        yield dict(mode=mode,model=model,free_matches=sum(x==y for x,y in zip(free['ids'],ref['ids'])),
                   replay_matches=sum(matches),max_winning_score_delta=round(max(abs(x-y)
                       for r,_,_ in items[1:] for x,y in zip(r['logits'],ref['logits'])),5),
                   bytes_per_rank_token=items[0][2],reduce_s=round(median(s for _,s,_ in items[1:]),4),
                   ttft_s=round(median(r['ttft_s'] for r,_,_ in items[1:]),4),
                   tps1=rates[0],tps2=rates[1],tps3=rates[2],median_tps=median(rates),
                   session_peak=max(float(h[0]) for h in health),session_pauses=sum(int(h[2]) for h in health))


if __name__=='__main__':
    rows=list(measure(Path(sys.argv[1])))
    writer=csv.DictWriter(sys.stdout,fieldnames=rows[0].keys(),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
