"""Check receipt completeness, budgets, type-sensitive answers and dispatch capacity offline."""
import collections
import json
import statistics
import math
from pathlib import Path
import transfer
import clarify
from probe import CASES

def verify(group):
    records=[json.loads(x) for x in Path(group+'.jsonl').read_text().splitlines()]
    expected=[]
    if group=='serial':
        expected=[(k,1,0,b) for k in ('27','35') for b in (False,True)]
        expected.extend((k,8,i,True) for i in (1,2) for k in ('27','35','next'))
    elif group=='shared':
        expected=[(p,w,10*i+w,True) for i in (3,4,5) for w in (2,4,8)
                  for p in (['27','35','next'] if w<8 else ['27','next','prefer','skill'])]
    elif group=='clarify':
        expected=[(p,1,i,True) for i in range(200,208) for p in ('27','35')]
    elif group=='small':
        expected=[(p,8,i,True) for i in (38,48) for p in ('4','7','next')]
    elif group=='transfer':
        expected=[(p,8,i,True) for i in range(100,104) for p in ('27','35','next','skill')]
    assert sorted(expected)==sorted((r['policy'],r['width'],r['repeat'],r['explicit']) for r in records)
    stats=collections.defaultdict(list)
    for r in records:
        cases=transfer.tasks(r['repeat']-100) if group=='transfer' else CASES
        if group=='clarify':
            cases=clarify.variants((r['repeat']-200)//2,r['repeat']%2)
        n=1 if group in ('serial','clarify') else 4
        assert r['slots']==({'4':4,'7':4} if group=='small' else {'27':n,'35':n})
        rows=r['rows']
        assert sorted(x['case'] for x in rows)==sorted(cases)
        assert r['passed']==sum(x['ok'] for x in rows)
        for x in rows:
            assert 0<=x['queue']<=x['elapsed']<=r['seconds']+0.0001
            assert x['model'] in r['slots']
            if r['policy'] in r['slots']: assert x['model']==r['policy']
            if r['policy']=='skill': assert (x['model']=='35')==(x['case']=='patch-cache')
            active=[a for a in rows if a['queue']<=x['queue']<a['elapsed']]
            assert len(active)<=r['width']
            if r['policy']=='prefer':
                assert sum(a['model']=='35' for a in active)<=1
            assert sum(a['model']==x['model'] for a in active)<=n
            try:
                valid=json.dumps(json.loads(x['answer']),sort_keys=True)==json.dumps({'answer':cases[x['case']][1]},sort_keys=True)
            except ValueError:
                valid=False
            assert x['ok']==(valid and x['finish']=='stop' and 0<x['prompt']<=3840 and 0<x['output']<=256)
        stats[r['width'],r['policy'],r['repeat']%2 if group=='clarify' else r['explicit']].append(r)
    for key, batches in sorted(stats.items()):
        rows=[x for b in batches for x in b['rows']]
        times=sorted(x['elapsed'] for x in rows)
        print(group,*key, f"{sum(x['ok'] for x in rows)}/{len(rows)}",
              round(statistics.median(b['seconds'] for b in batches),3),
              times[math.ceil(.95*len(times))-1],sum(x['model'] in ('35','7') for x in rows),
              dict(collections.Counter(x['case'] for x in rows if not x['ok'])))
    return sum(len(r['rows']) for r in records)

if __name__=='__main__':
    print('suite width policy explicit_or_clarified passes median_batch_s p95_job_s secondary_jobs misses')
    print(sum(map(verify,['serial','shared','transfer','small','clarify'])),'requests verified')
