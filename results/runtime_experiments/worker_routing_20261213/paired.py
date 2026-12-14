"""Compare 1 vs 8 clients on the same warm eight-slot process, alternating order."""
import concurrent.futures, json, time
from pathlib import Path
import probe

if __name__=='__main__':
    probe.base='http://127.0.0.1:11434'
    probe.model=probe.request('/v1/models')['data'][0]['id']
    slots=probe.request('/slots')
    assert len(slots)==8 and all(not x['is_processing'] and x['n_ctx']>=4096 for x in slots)
    probe.budget=next(c for c in json.loads(Path('context_workloads.json').read_text())['cases'] if c['name']=='worker-4k')
    from types import SimpleNamespace
    probe.args=SimpleNamespace(structured=False)
    with open('paired.ndjson','x') as f:
        for i,n in enumerate([1,8,8,1,8,1,1,8]):
            ids=list(probe.CASES)
            with concurrent.futures.ThreadPoolExecutor(n) as pool:
                start=time.monotonic()
                jobs=[pool.submit(probe.run,k,start) for k in ids]
                rows=[j.result() for j in jobs]
                seconds=time.monotonic()-start
            print(json.dumps(dict(model=Path(probe.model).name,workers=n,seconds=round(seconds,4),rows=rows)),file=f,flush=True)
            print(i,n,round(seconds,2),sum(r['ok'] for r in rows),flush=True)
