"""Check that every variant has matched case sets at each arrival width."""
import json
from pathlib import Path
from probe import CASES

def summarize(path):
    batches=[json.loads(line) for line in path.read_text().splitlines()]
    assert len(batches)==15
    totals=[]
    for width in (1,2,4,8):
        cohort=[b for b in batches if b['width']==width]
        assert len(cohort)==8//width
        rows=[row for batch in cohort for row in batch['rows']]
        assert sorted(row['case'] for row in rows)==sorted(CASES)
        assert all(len(b['rows'])==width and b['slots']>=b['workers'] and b['slot_ctx']>=4096 for b in cohort)
        assert all(row.get('prompt',99999)<=3840 and row.get('output',99999)<=256 for row in rows)
        seconds=sum(b['seconds'] for b in cohort)
        totals.append(dict(width=width,passed=sum(r['ok'] for r in rows),
            seconds=round(seconds,3),mean_queue=round(sum(r['queue'] for r in rows)/8,3)))
    return totals

if __name__=='__main__':
    for path in sorted(Path('.').glob('*.jsonl')):
        print(path.stem,[(t['passed'],t['seconds'],t['mean_queue']) for t in summarize(path)])
    import statistics
    from ast import parse
    for p in Path('.').glob('*.py'):
        parse(p.read_text())
    paired=list(map(json.loads,Path('paired.ndjson').read_text().splitlines()))
    assert [b['workers'] for b in paired]==[1,8,8,1,8,1,1,8]
    for b in paired:
        assert sorted(r['case'] for r in b['rows'])==sorted(CASES)
        assert {r['case'] for r in b['rows'] if not r['ok']}=={'logs-retry','patch-cache'}
    for n in (1,8):
        print(n,statistics.median(b['seconds'] for b in paired if b['workers']==n))
    edits=json.loads(Path('edits.json').read_text())
    assert [sum(r['ok'] for r in lane['rows']) for lane in edits]==[4,2]
    live=json.loads(Path('live.json').read_text())
    assert len(live)==3 and all(r['roster_stable'] and r['exit_code']==0 for r in live)
    assert sum(r['correct_fix'] for r in live)==2
