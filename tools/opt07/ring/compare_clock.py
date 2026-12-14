"""Evaluate a new model against the frozen normalized curve, without refitting."""
import csv
import json
from pathlib import Path
from statistics import mean
import sys

from clock_curve import LEVELS, predict, summary, fit


def compare(base, new, coefficient, extra=()):
    for key in ('binary','participants'):
        if base[key]!=new[key]:
            raise ValueError(key)
    for key in ('ips','wire','prompt','tokens'):
        if base['config'][key]!=new['config'][key]:
            raise ValueError(key)
    if [r['speed'] for r in base['stage']]!=[r['speed'] for r in new['stage']]:
        raise ValueError('link changed')
    for run in [base,new]:
        if run['exit_code'] or not all(t['match'] for t in run['trials']):
            raise ValueError('incomplete or incorrect run')
    measured=[*extra,*new['trials']]
    if sorted(t['mhz'] for t in measured)!=LEVELS:
        raise ValueError('need one measurement per frequency')
    rows=summary(measured)
    for row,original in zip(rows,summary(base['trials'])):
        estimate=100*predict('reciprocal',row['cap_mhz']/1368,coefficient)
        row['baseline_percent']=original['percent']
        row['formula_percent']=round(estimate,2)
        row['error_points']=round(row['percent']-estimate,2)
        row['difference_points']=round(row['percent']-original['percent'],2)
    return rows


def validate_branch(folder, new):
    """Independently audit one divergent first trial. Never rewrite the failed receipt."""
    prev=folder/'sweep'
    first=json.loads((prev/'receipt.json').read_text())
    if first['exit_code']!=1 or first['trials']:
        raise ValueError('unexpected first attempt')
    for key in ('source','binary','participants'):
        if first[key]!=new[key]:raise ValueError(key)
    for key in ('wire','prompt','tokens','ips'):
        if first['config'][key]!=new['config'][key]:raise ValueError(key)
    if first['config']['clocks'][1:]!=new['config']['clocks']:
        raise ValueError('order changed')
    if [x['speed'] for x in first['stage']]!=[x['speed'] for x in new['stage']]:
        raise ValueError('link changed')
    ref=(folder/'reference.txt').read_text().splitlines()
    branch=(folder/'germany.txt').read_text().splitlines()
    def top(lines):
        return [int(line.split()[2].split(':')[0]) for line in lines if line.startswith('step ')]
    choice=int(ref[6].split()[3].split(':')[0])
    prefix=top(ref)[:5]+[choice]
    prefix_ids=list(map(int,new['config']['prompt'].split(',')))+prefix
    if list(map(int,branch[0].split('] ')[1].split()))!=prefix_ids:
        raise ValueError('conditioned prompt mismatch')
    expected=prefix+top(branch)[:6]
    if expected!=new['expected_tokens']:raise ValueError('branch mismatch')
    ranks=[]
    for n in first['participants']:
        logs=list(map(json.loads,(prev/f'worker-{n}.jsonl').read_text().splitlines()))
        result,=[r for r in logs if r['event']=='result']
        if any(result['counters_delta'][2:]) or result['clock']['peak']>=75:
            raise ValueError('network or thermal stop')
        if [r['token'] for r in result['rows']]!=expected:
            raise ValueError('different answer')
        if ranks and [r['logit'] for r in result['rows']]!=[r['logit'] for r in ranks[0]['rows']]:
            raise ValueError('rank disagreement')
        ranks.append(result)
    t0=max(r['rows'][0]['elapsed_ms'] for r in ranks)
    t1=max(r['rows'][-1]['elapsed_ms'] for r in ranks)
    return dict(mhz=first['config']['clocks'][0],ttft_ms=t0,decode_tps=11000/(t1-t0),
                peak=max(r['clock']['peak'] for r in ranks),
                observed=[r['clock']['mean_mhz'] for r in ranks])


if __name__=='__main__':
    base,new=map(Path,sys.argv[1:3])
    read=lambda p:json.loads(p.read_text())
    coefficient=read(base/'fits.json')['reciprocal']['coefficient']
    result=read(new/'receipt.json')
    extra=[validate_branch(new.parent,result)] if '--verify-germany' in sys.argv[3:] else []
    rows=compare(read(base/'receipt.json'),result,coefficient,extra)
    with (new/'comparison.csv').open('w') as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)
    print((new/'comparison.csv').read_text())
    print('Exploratory reciprocal fit, coefficient and in-sample RMSE:',fit('reciprocal',rows))
    for field in ['error_points','difference_points']:
        errors=[abs(row[field]) for row in rows[:-1]]
        print(field,'excluding baseline, mean',round(mean(errors),2),'max',max(errors))
