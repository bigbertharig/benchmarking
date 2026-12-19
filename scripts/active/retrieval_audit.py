"""Compare frozen claims without exposing questions, answers or repository contents."""
import argparse
import csv
import json
from pathlib import Path


def audit(run, baseline, usage):
    read = lambda path: json.loads(path.read_text())
    report, = (run/'export').glob('*_metrics.json')
    grades = read(report.with_name(report.name.replace('_metrics','')))
    model = grades['model']
    with usage.open() as handle:
        old = {r['task']:r for r in csv.DictReader(handle)
               if r['model']==model and r['window']=='65536' and r['grounded']!=''}
    new = {r['task']:r for r in read(report)}
    if set(new)!=set(old) or len(new)!=24 or set(new)!=set(grades['grades']):
        raise ValueError('expected 24 paired grades')
    rows=[]
    policy=None
    for key in sorted(new):
        a=read(baseline/model/(key+'.json'))
        b=read(run/model/(key+'.json'))
        if (a['model']!=model or b['model']!=model or not a['wide'] or
                a['task']['id']!=key or b['task']['id']!=key or a['task']['question']!=b['task']['question']):
            raise ValueError('different question or model')
        if policy is not None and policy!=b['policy']:
            raise ValueError('mixed retrieval settings')
        policy=b['policy']
        g=new[key]
        if g['grounded']!=grades['grades'][key]['grounded']:
            raise ValueError('disagreement with grade file')
        cause=('grounded' if g['grounded'] else 'missing_evidence' if not g['found']
               else 'invalid_final' if not g['accepted'] else 'wrong_verdict' if not g['correct']
               else 'citation_coverage')
        rows.append(dict(task=key,previous_grounded=bool(int(old[key]['grounded'])),
                         previous_found=bool(int(old[key]['found'])),previous_lines=len(a['seen']),
                         grounded=g['grounded'],correct=g['correct'],found=g['found'],outcome=cause,
                         lines=len(b['seen']),evidence_chars=b['evidence_chars'],stop=b['stop'],
                         research_batches=sum(bool(e['tools']) for e in b['events']),
                         repairs=sum(e['phase']=='repair' for e in b['events'])))
    return dict(model=model,policy=policy,results=rows)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('run',type=Path)
    ap.add_argument('baseline',type=Path)
    ap.add_argument('usage',type=Path)
    args=ap.parse_args()
    print(json.dumps(audit(args.run,args.baseline,args.usage),indent=2))
