"""Offline validation and summary for mixed placement and scheduling evidence."""
import json,statistics as stats
from pathlib import Path
from eta import task
from repair import score

def lines(name):
    return [json.loads(s) for s in Path(name+'.jsonl').read_text().splitlines()]

def scheduling():
    data=lines('eta')
    assert len(data)==13
    for role,r in enumerate(data[:2]):
        assert r['phase']=='cancel' and r['busy'] and r['role']==role
        assert r['release']<12 and r['probe']['ok']
    assert all(r['phase']=='calibration' for r in data[2:4])
    for policy in ('primary','next','eta'):
        batches=[d for d in data[4:] if d['policy']==policy]
        assert sorted(d['rep'] for d in batches)==[0,1,2]
        means=[]
        for d in batches:
            rows=d['rows']
            work=[(n,7200+d['rep']*10+i) for i,n in enumerate([6,24,10,64,16,4,32,112])]
            assert sorted((x['lines'],x['seed']) for x in rows)==sorted(work)
            assert {x['role'] for x in rows}==({0} if policy=='primary' else {0,1})
            for x in rows:
                assert 0<x['prompt']<=3840 and 0<x['output']<=128
                assert x['finish']=='stop' and json.loads(x['answer'])=={'name':task(x['lines'],x['seed'])[1]}
                assert 0<x['wait']+x['service']<=d['seconds']+.001
            assert d['passed']==8
            means.append(stats.mean(x['wait']+x['service'] for x in rows))
        print(policy,'24/24 batch',round(stats.median(d['seconds'] for d in batches),3),
              'median of batch means',round(stats.median(means),3))

def placements():
    data=json.loads(Path('placements.json').read_text())
    byname={r['name']:r for r in data}
    assert len(data)==len(byname)
    for r in data:
        assert r['ctx']==8192 and r['slots']==[4096,4096]
        assert len(r['buffers'])==len(r['split'].split(','))==len(r['layout'])//2
        assert min(r['buffers'])>0 and r['cpu_model_mib']>0
        assert r['lengths']==[64 if r['image']=='20261202' else 32]*3
        assert r['single']>0 and r['pair']>0
    for main,host in [('full14','partial14'),('reverse14','host14'),('full27','ram27'),('four14','fourram14'),('moe35','moeram35')]:
        a,b=byname[main],byname[host]
        assert (a['tag'],a['layout'],a['split'],a['image'])==(b['tag'],b['layout'],b['split'],b['image'])
        assert a['gpu_layers']==a['layers']==b['layers']>b['gpu_layers']>0
        assert b['cpu_model_mib']>a['cpu_model_mib']
        print(main,host,'equal token streams',sum(x==y for x,y in zip(a['digests'],b['digests'])))
    print(len(data),'placements')

def adaptive(group='adaptive'):
    batches=lines(group)
    sizes={i:(6,24,10,64,16,4,32,112) for i in range(4)}
    policies=['primary','adaptive']
    if group=='contrast':
        sizes={10:sizes[0],11:(5,11,17,21,26,30,34,38),12:(4,6,10,12,16,18,100,112)}
        policies.append('longest')
    assert len(batches)==len(sizes)*len(policies)
    for policy in policies:
        matched=[d for d in batches if d['policy']==policy]
        assert [d['rep'] for d in matched]==list(sizes)
        means=[]
        for d in matched:
            work=[(n,8200+d['rep']*10+i) for i,n in enumerate(sizes[d['rep']])]
            assert sorted(work)==sorted((x['lines'],x['seed']) for x in d['rows'])
            for role in (0,1):
                end=0
                for row in sorted((x for x in d['rows'] if x['role']==role),key=lambda x:x['wait']):
                    assert role==0 or policy=='adaptive'
                    assert row['wait']+.001>=end
                    end=row['wait']+row['service']
                    assert end<=d['seconds']+.001 and row['prompt']<=3840 and row['output']<=128
                    try:
                        valid=json.loads(row['answer'])=={'name':task(row['lines'],row['seed'])[1]}
                    except ValueError:
                        valid=False
                    assert row['ok']==(valid and row['finish']=='stop')
            assert d['passed']==sum(r['ok'] for r in d['rows'])
            means.append(stats.mean(r['wait']+r['service'] for r in d['rows']))
        print(policy,sum(d['passed'] for d in matched),'of',8*len(matched),'batch',
              round(stats.median(d['seconds'] for d in matched),3),'mean completion',
              round(stats.median(means),3),'secondary assignments',
              sum(r['role'] for d in matched for r in d['rows']))



def repairs(group):
    jobs=lines(group)
    assert sorted((d['role'],d['window']) for d in jobs)==[(0,16384),(0,32768),(1,16384),(1,32768)]
    for d in jobs:
        assert d['window']*.85<d['prompt']<=d['window']-d['cap']
        assert 0<d['output']<=d['cap']
        assert d['ok']==(d['finish']=='stop' and score(d['answer']))
        print('repair',d['role'],d['prompt'],d['seconds'],d['ok'])
if __name__=='__main__':
    scheduling()
    placements()
    repairs('repo')
    repairs('constrained')
    adaptive()
    adaptive('contrast')
