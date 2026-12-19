"""Run beside the frozen Harness adapter after managed cleanup."""
from pathlib import Path
import hashlib,json,sys
import research_review as r
import score_research_review as s

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

root=Path('/data/bench-staging/harness64-1217b')
key=Path('/mnt/shared/analyzer-runs/brokers-26930d3-DLRBuU/cases.json')
assert digest(key)=='4969222ddc2e949ac427ed065d79a171da3ace7548affae2c3be9a58863051c2'
keys={v['id']:v for v in json.loads(key.read_text())}
taskfile=root.parent/'blind64-1217/tasks.json'
tasks={t['id']:dict(t,domain='repository' if t['id'].startswith('G') else 'privacy')
       for t in json.loads(taskfile.read_text()) if t['type']=='claim'}
idx=r.Tools(root)
idx.wide=True
assert idx.files==json.loads((root/'paths.json').read_text())
out=Path('export')
out.mkdir(exist_ok=True)
for m in sys.argv[1:]:
    folder=Path(m)
    r.FINALISTS[m]=512
    r.PROFILES[m]=dict(max_tokens=2048,final_tokens=2048)
    label=m.split(':')[0].replace('.','_')
    loads=[]
    grades={}
    details=[]
    for path in sorted(folder.glob('*-load.json')):
        load=json.loads(path.read_text())
        clean=json.loads(path.with_name(path.name.replace('-load','-cleanup')).read_text())
        assert load['state']=='ready' and load['model']==m and load['estimate']['registry_profile']=='default'
        assert load['ctx']==65536 and load['estimate']['use']=='benchmark'
        assert not clean['errors'] and load['lease'] in clean['leases_released'] and load['profile'] in clean['profiles_unloaded']
        loads.append(dict(profile='default',gpus=load['gpus'],context=load['ctx'],released=True,unloaded=True,errors=[]))
    assert loads
    for path in sorted(folder.glob('[GS][0-9][0-9].json')):
        rec=json.loads(path.read_text())
        t=tasks[path.stem]
        assert rec['task']==t and rec['model']==m
        assert rec['policy']['context_tokens']==65536 and rec['policy']['evidence_chars']==49152
        s.replay(idx,t,m,rec)
        row=s.row_for(idx,m,t,rec,keys,'64k')
        grades[path.stem]={k:row[k] for k in 'accepted correct covered seen_evidence grounded peak_total cutoffs'.split()}
        grades[path.stem]['receipt_sha256']=digest(path)
        details.append({k:row[k] for k in 'task domain calls searches seconds correct found grounded cutoffs peak_total accepted reason'.split()})
    expected={'G04','G05','G06'} if m=='nex-n2.5:mini' else set(tasks)
    assert set(grades)==expected
    data=dict(schema='harness-repository/1',model=m,context=65536,fixture='26930d3',
              tasks_sha256=digest(taskfile),corpus_sha256=digest(root/'corpus.sqlite'),
              scorer_sha256=digest(root/'scripts/score_research_review.py'),grades=grades,loads=loads)
    r.base.save(out/(label+'.json'),data)
    r.base.save(out/(label+'_metrics.json'),details)
    print(m,len(grades),{k:round(sum(t[k] for t in details),2) for k in ['accepted','correct','found','grounded','seconds','cutoffs']})
idx.corpus.close()
