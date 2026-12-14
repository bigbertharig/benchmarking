"""Synthetic worker replay. Use only on reserved local benchmark endpoints."""
import concurrent.futures as cf
import json, time, sys, random, urllib.request
from pathlib import Path
# Use the original eight fixtures. Live runs may copy probe.py beside this file.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "worker_routing_20261213"))
from probe import CASES

ports = {'27':11434,'35':11435}
def api(k, path, body=None):
    req=urllib.request.Request('http://127.0.0.1:'+str(ports[k])+path,
        json.dumps(body).encode() if body else None, {'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=120) as res:
        return json.load(res)

def idle():
    for k in slots:
        data=api(k,'/slots')
        assert len(data)==slots[k] and all(not s['is_processing'] and s['n_ctx']>=4096 for s in data)

def call(k, name, nonce, start, explicit):
    from subagent_contract import child_system_prompt, child_task_envelope
    task, target=CASES[name]
    task=f"Independent assignment {nonce}. "+task+' Return ONLY a JSON object with one key "answer" containing that value. No markdown or explanation.'
    envelope=child_task_envelope(task,result_format='json_object' if explicit else 'report')
    t=time.monotonic()
    d=api(k,'/v1/chat/completions',dict(model=models[k],temperature=0,seed=42,max_tokens=256,
        chat_template_kwargs={'enable_thinking':False}, messages=[
        dict(role='system',content=child_system_prompt('coding')),dict(role='user',content=envelope)]))
    c=d['choices'][0]
    u=d['usage']
    text=c['message']['content'] or ''
    try:
        valid=json.dumps(json.loads(text),sort_keys=True)==json.dumps({'answer':target},sort_keys=True)
    except ValueError:
        valid=False
    return dict(case=name,model=k,queue=round(t-start,4),elapsed=round(time.monotonic()-start,4),
        ok=valid and c['finish_reason']=='stop' and 0<u['prompt_tokens']<=3840 and 0<u['completion_tokens']<=256,
        finish=c['finish_reason'],prompt=u['prompt_tokens'],output=u['completion_tokens'],answer=text[:256])

def burst(pool, policy, width, repeat, explicit=True):
    idle()
    cases=list(CASES)
    random.Random(4321+repeat).shuffle(cases)
    start=time.monotonic()
    if policy=='skill':
        cases.sort(key=lambda x:x=='patch-cache')
    if policy not in (*slots,"next","prefer","skill") or width < 1:
        raise ValueError("invalid policy or width")
    primary,secondary=slots
    active={}
    busy=dict.fromkeys(slots,0)
    rows=[]
    while cases or active:
        while cases and len(active)<width:
            eligible = [k for k in slots if busy[k] < slots[k]]
            if policy in slots:
                eligible = [k for k in eligible if k == policy]
            elif policy == "skill":
                target = secondary if cases[-1] == "patch-cache" else primary
                eligible = [k for k in eligible if k == target]
            elif policy == "prefer" and busy[secondary] >= 1:
                eligible = [k for k in eligible if k == primary]
            if not eligible:
                break
            k = min(eligible, key=lambda k: busy[k] / slots[k]) if policy == "next" else eligible[0]
            name=cases.pop()
            job=pool.submit(call,k,name,f'{repeat}-{len(cases)}',start,explicit)
            active[job]=k
            busy[k]+=1
        if not active:
            raise RuntimeError("no available route")
        done,_=cf.wait(active,return_when=cf.FIRST_COMPLETED)
        for job in done:
            busy[active.pop(job)]-=1
            rows.append(job.result())
    record=dict(policy=policy,width=width,repeat=repeat,explicit=explicit,slots=slots,
        seconds=round(time.monotonic()-start,4),passed=sum(r['ok'] for r in rows),rows=rows)
    print(json.dumps(record),file=out,flush=True)
    print(policy,width,repeat,explicit,record['passed'],record['seconds'],flush=True)

if __name__=='__main__':
    mode=sys.argv[1]
    if sys.argv[1:] not in (["serial","1","1"], ["shared","4","4"]):
        raise SystemExit("Use serial 1 1 or shared 4 4")
    slots=dict(zip(ports,map(int,sys.argv[2:4])))
    models={k:api(k,'/v1/models')['data'][0]['id'] for k in ports}
    assert '27b' in models['27'].lower() and '35b' in models['35'].lower()
    print([Path(s).name for s in models.values()],flush=True)
    with open(mode+'.jsonl','x') as out, cf.ThreadPoolExecutor(16) as pool:
        if mode=='serial':
            for k in ports:
                burst(pool,k,1,0,False)
                burst(pool,k,1,0)
            for i in (1,2):
                for k in (['27','next','35'] if i==1 else ['35','next','27']):
                    burst(pool,k,8,i)
        else:
            for i in (3,4,5):
                for w in ([2,4,8] if i!=4 else [8,4,2]):
                    seq=['27','next']+(['35'] if w<=4 else ['prefer','skill'])
                    if i==4:seq.reverse()
                    for k in seq:
                        burst(pool,k,w,i*10+w)
        idle()

    if mode=='shared':
        import subprocess
        subprocess.run([sys.executable,'-B','transfer.py'],check=True)
