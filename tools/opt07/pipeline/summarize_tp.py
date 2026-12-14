"""Summarize a completed layout against an earlier CPU free-generation receipt."""
import json
import sys
from pathlib import Path
from statistics import median


def events(folder):
    return [json.loads(s) for s in (folder/'events.jsonl').read_text().splitlines()]


def summarize(folder, reference):
    run=events(folder)
    ref=events(reference)
    start=run[0]
    hosts=start['hosts']
    groups=start['groups']
    if (json.loads((folder/'receipt.json').read_text())['exit_code']!=0 or
            run[-1].get('codes')!=[0]*len(hosts)):
        raise ValueError('incomplete run')
    chat=next((i for i,r in enumerate(run) if r['event']=='chat_start'),None)
    if chat is not None and not any(r['event']=='chat_check' for r in run[chat:]):
        raise ValueError('missing chat result')
    replies=[r for r in run[:chat] if r['event']=='reply']
    prev=next(r for r in ref if r['event']=='reply')
    prompt=next(r for r in ref if r['event']=='request')
    inputs=[r for r in run if r['event']=='request']
    if (len(inputs)!=3 or len(replies)!=3 or any(r['prompt']!=prompt['prompt'] or
            Path(r['model']).name!=Path(prompt['model']).name for r in inputs)
            or any(r.get('forced')!=replies[0].get('forced') or len(r['ids'])!=12 for r in replies)
            or replies[0].get('forced') not in (None,prev['ids'])):
        raise ValueError('workload mismatch')
    closed=[]
    waits=[]
    for h in hosts:
        log=[s.split() for s in (folder/(h+'.log')).read_text().splitlines() if s]
        closed.append(next(row[1:] for row in log if row[0]=='closed'))
        waits.append([float(row[2]) for row in log if row[0]=='collective' and int(row[1])>0])
    if chat is not None:
        # Chat follows the three decode probes and uses the same resident workers.
        waits=[values[:33] for values in waits]
    collective=0
    for g in groups:
        if len(g)>1:
            if any(len(waits[i])!=33 for i in g):raise ValueError('incomplete timing')
            collective+=sum(max(t) for t in zip(*(waits[i] for i in g)))/33
    rates=[11/r['decode_s'] for r in replies]
    same=[r['ids']==prev['ids'] for r in replies]
    return dict(name=folder.name,replay=bool(replies[0].get('forced')),hosts=hosts,groups=groups,sha=start['sha'],
                mhz=start['mhz'],setup_s=round(inputs[0]['time']-start['time'],2),
                ttft_s=[round(r['ttft_s'],3) for r in replies],
                rates=[round(x,5) for x in rates],median=round(median(rates),5),
                peak=max(float(row[0]) for row in closed),min_mib=min(int(row[1]) for row in closed),
                pauses=sum(int(row[2]) for row in closed),matched=sum(same),
                consistent=all(r['ids']==replies[0]['ids'] for r in replies),
                max_logit_delta=round(max(abs(a-b) for r in replies for a,b in
                    zip(r['logits'],prev['logits'])),5) if all(same) or replies[0].get("forced") else None,
                peer_s_per_token=round(collective,4))


if __name__=='__main__':
    print(json.dumps(summarize(*map(Path,sys.argv[1:]))))
