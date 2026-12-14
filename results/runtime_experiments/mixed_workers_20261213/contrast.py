"""Rotate longest-first, short-first and adaptive on identical new batches."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import adaptive
import eta

if __name__=='__main__':
    eta.models={p:eta.request(p,'/v1/models')['data'][0]['id'] for p in eta.ports}
    assert '27b' in eta.models[11434].lower() and '35b' in eta.models[11435].lower()
    rates={}
    for case in map(json.loads,Path('eta.jsonl').read_text().splitlines()):
        if case['phase']=='calibration':
            a,b=case['rows']
            slope=max(0,(b['service']-a['service'])/92)
            rates[eta.ports[a['role']]]=(max(.01,a['service']-4*slope),slope)
    batches=[(6,24,10,64,16,4,32,112),(5,11,17,21,26,30,34,38),(4,6,10,12,16,18,100,112)]
    with open('contrast.jsonl','x') as f, ThreadPoolExecutor(2) as pool:
        for i,lengths in enumerate(batches):
            plans=['longest','primary','adaptive']
            for policy in plans[i:]+plans[:i]:
                record=adaptive.run(pool,policy,10+i,rates,lengths)
                print(json.dumps(record),file=f,flush=True)
                print(i,policy,record['seconds'],record['passed'],flush=True)
    assert all(eta.idle(p) for p in eta.ports)
