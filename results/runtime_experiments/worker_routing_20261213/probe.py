"""Run 8 independent assignments at each burst width on one local endpoint."""
import argparse, concurrent.futures, json, random, time, urllib.request
from pathlib import Path


# Restrict patches to literal edits. Never execute model text.
CASES = {
 'bug-bound': ("Return the faulty line number as an integer. get(xs,i) should reject negative and out-of-range indices.\n1 def get(xs,i):\n2     if i < 0 or i > len(xs):\n3         return None\n4     return xs[i]", 2),
 'bug-state': ("Return the line number that causes state to leak across independent calls.\n1 def add(x, items=[]):\n2     items.append(x)\n3     return list(items)",1),
 'patch-cache': ("Replace only TOKEN in Python to retain valid cached values including 0 and False. None is the only cache miss. Return the exact Python operator as a string.\nif cached TOKEN None: return cached", "is not"),
 'patch-pages': ("For integer n>=0 and size>0 compute ceiling division. Return the integer literal replacing TOKEN.\nreturn (n + size - TOKEN) // size",1),
 'logs-retry': ("Return sorted IDs still failing after the last attempt for each job as an array of strings.\na FAIL\nb PASS\nc FAIL\na PASS\nd FAIL\nb FAIL\nd PASS", ['b','c']),
 'logs-tests': ("Return sorted names of failing tests as an array of strings. Exclude skips and expected failures.\nFAILED test_zip\nXFAIL test_io\nSKIPPED test_new\nPASSED test_read\nFAILED test_add", ['test_add','test_zip']),
 'docs-default': ("Return the stale documented default and actual default as an array of integers in that order. README: timeout defaults to 60 seconds. Code: parser.add_argument('--timeout', type=int, default=15). Example: --timeout 120.",[60,15]),
 'docs-flag': ("Return the replacement CLI flag as a string. Migration note: --compact replaces --brief for short output. --json stays supported. README still shows app --brief.",'--compact')
}

def request(path, payload=None):
    body=None if payload is None else json.dumps(payload).encode()
    req=urllib.request.Request(base+path,body,{'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=90) as r:
        return json.load(r)

def run(name, start):
    from subagent_contract import child_system_prompt, child_task_envelope
    task,expected=CASES[name]
    prompt=child_task_envelope(task+' Return ONLY a JSON object with one key "answer" containing that value. No markdown or explanation.')
    payload=dict(model=model,temperature=0,seed=42,max_tokens=budget['output_cap'],
        chat_template_kwargs={'enable_thinking':False},
        messages=[dict(role='system',content=child_system_prompt('coding')),dict(role='user',content=prompt)])
    if args.structured:
        payload["response_format"]={"type":"json_object"}
    t=time.monotonic()
    row=dict(case=name,queue=round(t-start,4),ok=False)
    try:
        d=request('/v1/chat/completions',payload)
        c=d['choices'][0]
        u=d['usage']
        row.update(prompt=u['prompt_tokens'],output=u['completion_tokens'],finish=c['finish_reason'])
        value=json.loads(c['message']['content'] or '')
        row['ok']=(json.dumps(value,sort_keys=True)==json.dumps({'answer':expected})
                   and row['finish']=='stop' and 0<row['prompt']<=budget['prompt']
                   and 0<row['output']<=budget['output_cap'])
    except Exception as e:
        row['error']=type(e).__name__+': '+str(e)[:100]
    row['service']=round(time.monotonic()-t,4)
    return row

if __name__=='__main__':
    from subagent_contract import CONTRACT_VERSION
    p=argparse.ArgumentParser()
    p.add_argument('port',type=int)
    p.add_argument('out')
    p.add_argument('--widths',default='1,2,4,8')
    p.add_argument('--workers',type=int)
    p.add_argument('--structured',action='store_true')
    args=p.parse_args()
    base=f'http://127.0.0.1:{args.port}'
    budget=next(r for r in json.loads(Path('context_workloads.json').read_text())['cases'] if r['name']=='worker-4k')
    model=request('/v1/models')['data'][0]['id']
    slots=request('/slots')
    assert slots and all(not x['is_processing'] and x['n_ctx']>=budget['window'] for x in slots)
    workers=args.workers or len(slots)
    assert 1<=workers<=len(slots)
    with open(args.out,'x') as f, concurrent.futures.ThreadPoolExecutor(workers) as pool:
        for w in map(int,args.widths.split(',')):
            assert w in (1,2,4,8)
            ids=list(CASES)
            random.Random(42+w).shuffle(ids)
            for i in range(0,len(ids),w):
                start=time.monotonic()
                jobs=[pool.submit(run,k,start) for k in ids[i:i+w]]
                rows=[job.result() for job in jobs]
                record=dict(model=Path(model).name,contract=CONTRACT_VERSION,slots=len(slots),workers=workers,structured=args.structured,
                    slot_ctx=min(s['n_ctx'] for s in slots),width=w,seconds=round(time.monotonic()-start,4),
                    ended=time.time(),rows=rows)
                print(json.dumps(record),file=f,flush=True)
                print(w,i,sum(r['ok'] for r in rows),record['seconds'],flush=True)
                if any('HTTPError' in r.get('error','') for r in rows):
                    raise RuntimeError('endpoint error')
