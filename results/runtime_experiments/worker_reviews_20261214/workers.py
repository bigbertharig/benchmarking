"""Run independent reviews, then compare a queue with estimated-time dispatch."""
import json, time, statistics, concurrent.futures as cf
from pathlib import Path
from eta import request, ports, idle
from subagent_contract import child_task_envelope, child_system_prompt

def review(i,role,start):
    t=time.monotonic()
    d=request(ports[role],'/v1/chat/completions',dict(model=models[role],temperature=0,seed=42,max_tokens=96,
        response_format={'type':'json_object'},chat_template_kwargs={'enable_thinking':False},
        messages=[dict(role='system',content=child_system_prompt('coding')),
        dict(role='user',content=child_task_envelope(jobs[i],result_format='json_object'))]))
    c=d['choices'][0]
    return dict(job=i,role=role,wait=round(t-start,5),service=round(time.monotonic()-t,5),
                answer=c['message']['content'],finish=c['finish_reason'],tokens=d['usage']['prompt_tokens'],
                output=d['usage']['completion_tokens'])

def run(policy,order,pool,rates):
    assert all(idle(p) for p in ports)
    start=time.monotonic()
    pending=list(order)
    busy={}
    rows=[]
    scale=[1.,1.]
    def send(role,i):
        busy[role]=(pool.submit(review,i,role,start),time.monotonic()+scale[role]*rates[role])
    while pending or busy:
        if pending and 0 not in busy:
            send(0,pending.pop(0))
        if pending and policy=='adaptive' and 1 not in busy:
            backlog=max(0,busy[0][1]-time.monotonic())+len(pending)*scale[0]*rates[0]
            if scale[1]*rates[1]<backlog:
                send(1,pending.pop())
        cf.wait([a for a,b in busy.values()],return_when=cf.FIRST_COMPLETED)
        for role,(future,_) in list(busy.items()):
            if future.done():
                row=future.result()
                rows.append(row)
                scale[role]=.7*scale[role]+.3*max(.5,min(2.,row['service']/rates[role]))
                del busy[role]
    return dict(policy=policy,order=order,seconds=round(time.monotonic()-start,5),rows=rows)

if __name__=='__main__':
    jobs=json.loads(Path('jobs.json').read_text())
    models=[request(p,'/v1/models')['data'][0]['id'] for p in ports]
    assert '27b' in models[0].lower() and '35b' in models[1].lower()
    assert all(idle(p) for p in ports)
    with open('reviews.jsonl','x') as out, cf.ThreadPoolExecutor(2) as pool:
        def save(batch):
            print(json.dumps(batch),file=out,flush=True)
            print(batch['policy'],batch['seconds'],[r['job'] for r in batch['rows'] if r['role']],flush=True)
        start=time.monotonic()
        def independent(role):
            return [review(i,role,start) for i in range(len(jobs))]
        a,b=pool.map(independent,[0,1])
        save(dict(policy='independent',seconds=round(time.monotonic()-start,5),rows=a+b))
        rates=[statistics.median(r['service'] for r in group) for group in [a,b]]
        for rep in range(4):
            order=list(range(len(jobs)))
            order=order[rep*2:]+order[:rep*2]
            for policy in (['primary','adaptive'] if rep in (0,3) else ['adaptive','primary']):
                save(run(policy,order,pool,rates))
    assert all(idle(p) for p in ports)
