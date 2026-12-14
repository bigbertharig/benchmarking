"""Check recorded timings and scores. Supply --sources after preparing the pinned packets."""
from collections import Counter
import json
from pathlib import Path
from statistics import median,mean
import sys


def rows(name):
    return list(map(json.loads,Path(name+'.jsonl').read_text().splitlines()))


def load(name):
    return json.loads(Path(name+'.json').read_text())


cases=load('manifest')
fact=load('fact')
assert len(cases)==8 and fact==dict(job=3,line=75,supported=False,observed='candidate',terminal=False)
pairs=rows('reviews')
assert len(pairs)==9 and pairs[0]['policy']=='independent'
independent=pairs[0]['rows']
assert [(r['role'],r['job']) for r in independent]==[(role,i) for role in (0,1) for i in range(8)]
if '--sources' in sys.argv:
    from repo_analyzer.short_review import compare_reviews,review_evidence
    from filtered import decide
    packets=load('cases')
    assert cases==[{k:v for k,v in c.items() if k!='chunk'}|{'digest':c['chunk']['id']} for c in packets]
    assert fact==decide(packets)
    chunks=[dict(c['chunk'],text_sha256=c['chunk']['id']) for c in packets]
    for i in range(8):
        result=compare_reviews(chunks[i],json.loads(independent[i]['answer']),
                               json.loads(independent[8+i]['answer']),fact=fact['supported'] if i==3 else None)
        print(i,result['disposition'])


def score(r):
    i=r['job']
    a=json.loads(r['answer'])
    assert r['finish']=='stop' and set(a)=={'supported','line'}
    assert type(a['line']) is int and type(a['supported']) is bool and r['role'] in (0,1)
    if '--sources' in sys.argv:
        review_evidence(chunks[i],a)
    return (a['supported']==cases[i]['expected'],a['line'] in cases[i]['lines'])


for role in (0,1):
    values=[score(r) for r in independent if r['role']==role]
    print('independent',role,sum(a for a,b in values),sum(a and b for a,b in values))
for name,batches in [('raw',pairs[1:]),('filtered',rows('filtered'))]:
    assert len(batches)==8
    for policy in ('primary','adaptive'):
        selected=[b for b in batches if b['policy']==policy]
        assert len(selected)==4
        for rep,b in enumerate(selected):
            order=list(range(8))
            order=order[2*rep:]+order[:2*rep]
            if name=='filtered':
                order.remove(fact['job'])
            assert b['order']==order and sorted(r['job'] for r in b['rows'])==sorted(order)
            for role in (0,1):
                end=0
                for r in sorted((x for x in b['rows'] if x['role']==role),key=lambda x:x['wait']):
                    assert role==0 or policy=='adaptive'
                    assert r['wait']+.001>=end and r['service']>0
                    end=r['wait']+r['service']
                    assert end<=b['seconds']+.001
        tasks=[r for b in selected for r in b['rows']]
        values=[score(r) for r in tasks]
        print(name,policy,'seconds',round(median(b['seconds'] for b in selected),3),
              'mean completion',round(median(mean(r['service']+r['wait'] for r in b['rows']) for b in selected),3),
              'secondary',sum(r['role'] for r in tasks),'correct',sum(a for a,b in values),
              'strict',sum(a and b for a,b in values),'of',len(tasks),
              'misses',dict(Counter(r['job'] for r in tasks if not all(score(r)))))
extract=rows('extract')
assert sorted((r['role'],r['job']) for r in extract)==[(role,i) for role in (0,1) for i in range(3)]
assert all(r['finish']=='stop' and json.loads(r['answer'])==dict(state=fact['observed'],line=fact['line']) for r in extract)
print('literal extraction 6/6')
