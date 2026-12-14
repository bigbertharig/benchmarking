"""Compare a short-first queue with incremental spillover on two reserved one-slot endpoints."""
import concurrent.futures as cf
import json
from pathlib import Path
import time
import eta

def run(pool, policy, rep, rates, lengths=(6,24,10,64,16,4,32,112)):
    fast, other=eta.ports
    pending=sorted([(n,8200+rep*10+i) for i,n in enumerate(lengths)],reverse=policy=="longest")
    busy={}
    done=[]
    scale=dict.fromkeys(eta.ports,1.0)
    def cost(p,n):
        base,slope=rates[p]
        return scale[p]*(base+n*slope)
    assert all(eta.idle(p) for p in eta.ports)
    start=time.monotonic()
    def send(p,index):
        n,seed=pending.pop(index)
        busy[p]=(pool.submit(eta.call,p,n,seed,start),time.monotonic()+cost(p,n))
    while pending or busy:
        if pending and fast not in busy:
            send(fast,0)
        if policy=='adaptive' and pending and other not in busy:
            remaining=max(0,busy[fast][1]-time.monotonic())
            backlog=remaining+sum(cost(fast,n) for n,_ in pending)
            def makespan(i):
                n=pending[i][0]
                return max(backlog-cost(fast,n),cost(other,n))
            idx=min(range(len(pending)),key=makespan)
            if makespan(idx)<backlog:
                send(other,idx)
        cf.wait([j for j,_ in busy.values()],return_when=cf.FIRST_COMPLETED)
        for p,(j,_) in list(busy.items()):
            if j.done():
                row=j.result()
                done.append(row)
                a,b=rates[p]
                factor=row['service']/(a+row['lines']*b)
                scale[p]=.7*scale[p]+.3*max(.5,min(factor,2.))
                del busy[p]
    return dict(policy=policy,rep=rep,rows=done,seconds=round(time.monotonic()-start,4),passed=sum(x['ok'] for x in done))

if __name__=='__main__':
    eta.models={p:eta.request(p,'/v1/models')['data'][0]['id'] for p in eta.ports}
    assert '27b' in eta.models[11434].lower() and '35b' in eta.models[11435].lower()
    rates={}
    for case in map(json.loads,Path('eta.jsonl').read_text().splitlines()):
        if case['phase']=='calibration':
            a,b=case['rows']
            slope=max(0,(b['service']-a['service'])/92)
            rates[eta.ports[a['role']]]=(max(.01,a['service']-4*slope),slope)
    with open('adaptive.jsonl','x') as f, cf.ThreadPoolExecutor(2) as pool:
        for rep in range(4):
            for policy in (['primary','adaptive'] if rep in (0,3) else ['adaptive','primary']):
                record=run(pool,policy,rep,rates)
                print(json.dumps(record),file=f,flush=True)
                print(rep,policy,record['seconds'],record['passed'],flush=True)
    assert all(eta.idle(p) for p in eta.ports)
