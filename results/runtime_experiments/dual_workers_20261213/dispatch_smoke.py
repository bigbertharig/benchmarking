"""Validate endpoint order, no overcommit and termination without contacting a model."""
import concurrent.futures as cf
import contextlib, io, json, time
import dual
dual.idle=lambda:None
def response(k, name, nonce, start, explicit):
    t=time.monotonic()-start
    time.sleep(.003 if k=='A' else .010)
    return dict(case=name,model=k,ok=True,queue=t,elapsed=time.monotonic()-start)
dual.call=response
with cf.ThreadPoolExecutor(8) as pool:
    for limits in [(1,1),(4,4),(3,2)]:
        dual.slots=dict(zip(['A','B'],limits))
        for policy in ['A','B','next','prefer','skill']:
            for w in (1,2,4,8):
                dual.out=io.StringIO()
                with contextlib.redirect_stdout(io.StringIO()):
                    dual.burst(pool,policy,w,77)
                r=json.loads(dual.out.getvalue())
                assert len(r['rows'])==8 and {x['case'] for x in r['rows']}==set(dual.CASES)
                for x in r['rows']:
                    if policy in dual.slots:assert x['model']==policy
                    if policy=='skill':assert (x['model']=='B')==(x['case']=='patch-cache')
                    running=[a['model'] for a in r['rows'] if a['queue']<=x['queue']<a['elapsed']]
                    assert len(running)<=w
                    if policy=='prefer':assert running.count('B')<=1
                    assert all(running.count(k)<=n for k,n in dual.slots.items())
print('60 synthetic scheduling checks passed')
