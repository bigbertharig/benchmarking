"""Replay only unresolved claims with the original calibration frozen."""
import concurrent.futures as cf
import json
from pathlib import Path
from statistics import median
import workers as w

def decide(cases):
    from security_analyzer.state_evidence import candidate_state
    from security_analyzer.contracts import is_terminal_finding_state
    assert cases[3]['claim']=='The _candidate helper assigns validated state on creation.'
    chunk=cases[3]['chunk']
    fact=candidate_state(chunk['text'],chunk['start_line'])
    if fact is None:
        raise ValueError('unresolved constructor')
    return dict(job=3,line=fact['line'],supported=fact['state']=='validated',
                terminal=is_terminal_finding_state(fact['state']),observed=fact['state'])

if __name__=='__main__':
    w.jobs=json.loads(Path('jobs.json').read_text())
    w.models=[w.request(p,'/v1/models')['data'][0]['id'] for p in w.ports]
    assert '27b' in w.models[0].lower() and '35b' in w.models[1].lower()
    prior=list(map(json.loads,Path('reviews.jsonl').read_text().splitlines()))
    fact=json.loads(Path('fact.json').read_text())
    rates=[median(r['service'] for r in prior[0]['rows'] if r['role']==role) for role in (0,1)]
    with open('filtered.jsonl','x') as out, cf.ThreadPoolExecutor(2) as pool:
        for batch in prior[1:]:
            order=[i for i in batch['order'] if i!=fact['job']]
            result=w.run(batch['policy'],order,pool,rates)
            print(json.dumps(result),file=out,flush=True)
            print(result['policy'],result['seconds'],[r['job'] for r in result['rows'] if r['role']],flush=True)
    assert all(w.idle(p) for p in w.ports)
