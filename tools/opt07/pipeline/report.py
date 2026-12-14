"""Summarize controller measurements. Retain partial evidence and failure codes."""
import json
import statistics as st
import sys
from pathlib import Path

def row(folder):
    events=[json.loads(x) for x in (folder/'events.jsonl').read_text().splitlines()]
    meta=events[0]
    receipt=json.loads((folder/'receipt.json').read_text())
    closed=[f.read_text().splitlines() for f in folder.glob('worker-*.log')]
    readings=[l.split() for lines in closed for l in lines if l.startswith('closed ')]
    if len(readings)!=len(meta['hosts']):raise ValueError('incomplete worker telemetry')
    steps=[sum(e['stage_s']) for e in events if e['event']=='step' and e['n']==1]
    replies=[e for e in events if e['event']=='reply']
    warm=[sum(e['stage_s']) for e in events if e['event']=='step' and e['n']==1 and e['pos']<=5]
    parity=next((e for e in events if e['event']=='parity'),None)
    return dict(name=folder.name,exit=receipt['exit_code'],mhz=meta.get('mhz',816 if folder.name=='trial03' else None),threads=meta['threads'],
                decode_threads=meta.get('decode_threads',meta['threads']),
                startup_s=round(max(e['time'] for e in events if e['event']=='ready')-meta['time'],2),
                warm5_s=round(st.median(warm),3) if warm else None,
                median_step_s=round(st.median(steps),3),step_count=len(steps),
                step_tps=round(1/st.median(steps),4),
                peak_c=max(float(r[1]) for r in readings),pauses=sum(int(r[3]) for r in readings),
                peak_context=max(e['pos'] for e in events if e['event'] in ('batch','step')),
                parity=parity,turns=[dict(text=r['text'],decode_tps=r['decode'],ttft=round(r['ttft'],2),
                      prefill=round(r['prefill'],3),stop=r['stop'],elapsed=round(r['elapsed'],2)) for r in replies])

if __name__=='__main__':
    print(json.dumps([row(Path(d)) for d in sys.argv[1:]],indent=2))
