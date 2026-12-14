"""Queue short synthetic review jobs on two reserved local worker endpoints."""
import json, time, random, urllib.request as http, concurrent.futures as cf
from pathlib import Path
ports=[11434,11435]
def request(p,path,data=None,stream=False):
    req=http.Request('http://127.0.0.1:'+str(p)+path,json.dumps(data).encode() if data else None,{'Content-Type':'application/json'})
    r=http.urlopen(req,timeout=240)
    if stream:return r
    with r:return json.load(r)
def idle(p):
    slots=request(p,'/slots')
    return len(slots)==1 and not slots[0]['is_processing']
def task(n,seed):
    rng=random.Random(seed)
    bad=rng.randrange(n)
    lines=[]
    for i in range(n):
        number=rng.randrange(100,990)
        a='enabled' if i!=bad else 'disabled'
        lines.append(f"def route_{seed}_{i}(): return Config({number}, '{a}')")
    return ("Review routes.py. Exactly one function passes 'disabled' to Config. Return only a JSON object with key name and the exact function name.\n"+'\n'.join(lines),f'route_{seed}_{bad}')
def call(p,n,seed,start):
    from subagent_contract import child_task_envelope, child_system_prompt
    prompt,target=task(n,seed)
    t=time.monotonic()
    d=request(p,'/v1/chat/completions',dict(model=models[p],temperature=0,seed=42,max_tokens=128,
        chat_template_kwargs={'enable_thinking':False},messages=[dict(role='system',content=child_system_prompt('coding')),
        dict(role='user',content=child_task_envelope(prompt,result_format='json_object'))]))
    c=d['choices'][0]
    text=c['message']['content'] or ''
    try:ok=json.loads(text)=={'name':target} and c['finish_reason']=='stop'
    except ValueError:ok=False
    return dict(role=ports.index(p),lines=n,seed=seed,wait=round(t-start,5),service=round(time.monotonic()-t,5),ok=ok,
        prompt=d['usage']['prompt_tokens'],output=d['usage']['completion_tokens'],answer=text[:256],finish=c['finish_reason'])
def schedule(policy,work,rates):
    plan={p:[] for p in ports}
    loads=dict.fromkeys(ports,0.)
    for n,seed in sorted(work,reverse=True):
        candidates=ports if policy=='eta' else ports[:1]
        def end(p):
            a,b=rates[p]
            return loads[p]+a+n*b
        p=min(candidates,key=end)
        loads[p]=end(p)
        plan[p].append((n,seed))
    return plan
def cancel(p):
    assert idle(p)
    start=time.monotonic()
    with request(p,'/completion',dict(prompt="List the integers from 1 to 500, one per line.\n1\n2\n",n_predict=512,
                                     stream=True,temperature=0,ignore_eos=True),True) as resp:
        for line in resp:
            if line.startswith(b'data:') and json.loads(line[5:]).get('content'):break
        else:raise ValueError('stream ended early')
        was_busy=not idle(p)
    cut=time.monotonic()
    while not idle(p):
        if time.monotonic()-cut>12:raise RuntimeError('slot not released')
        time.sleep(.05)
    elapsed=time.monotonic()-cut
    check=call(p,4,5555,time.monotonic())
    return dict(phase='cancel',role=ports.index(p),busy=was_busy,first=round(cut-start,4),release=round(elapsed,4),probe=check)
if __name__=='__main__':
    models={p:request(p,'/v1/models')['data'][0]['id'] for p in ports}
    assert '27b' in models[ports[0]].lower() and '35b' in models[ports[1]].lower()
    assert all(idle(p) for p in ports)
    with open('eta.jsonl','x') as f,cf.ThreadPoolExecutor(2) as pool:
        def save(d):
            print(json.dumps(d),file=f,flush=True)
            print(d['phase'],d.get('policy'),d.get('seconds'),d.get('passed'),flush=True)
        for p in ports:save(cancel(p))
        rates={}
        for p in ports:
            a,b=[call(p,n,6110+n,time.monotonic()) for n in (4,96)]
            slope=max(0,(b['service']-a['service'])/92)
            rates[p]=(max(.01,a['service']-4*slope),slope)
            save(dict(phase='calibration',rows=[a,b]))
        for i in range(3):
            work=[(n,7200+i*10+j) for j,n in enumerate([6,24,10,64,16,4,32,112])]
            policies=['next','primary','eta']
            for policy in policies[i:]+policies[:i]:
                assert all(idle(p) for p in ports)
                start=time.monotonic()
                queues={p:list(work) for p in ports} if policy=='next' else schedule(policy,work,rates)
                if policy=='next':queues[ports[1]]=queues[ports[0]]
                def worker(p):
                    result=[]
                    while True:
                        try:n,seed=queues[p].pop(0)
                        except IndexError:return result
                        result.append(call(p,n,seed,start))
                rows=sum([future.result() for future in [pool.submit(worker,p) for p in ports]],[])
                save(dict(phase='batch',policy=policy,rep=i,seconds=round(time.monotonic()-start,4),passed=sum(x['ok'] for x in rows),rows=rows))
        assert all(idle(p) for p in ports)
