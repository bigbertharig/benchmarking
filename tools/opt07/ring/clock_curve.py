"""Normalized speed vs ceiling, including held-out block errors."""
import csv
import json
from pathlib import Path
from statistics import median,mean
import sys

LEVELS=[480,648,816,960,1008,1104,1200,1296,1368]

def summary(trials):
    rows=[]
    base=median(t['decode_tps'] for t in trials if t['mhz']==1368)
    for f in LEVELS:
        group=[t for t in trials if t['mhz']==f]
        rates=[t['decode_tps'] for t in group]
        rows.append(dict(cap_mhz=f,observed_mhz=round(mean(mean(t['observed']) for t in group),1),
                         runs=len(group),median_tps=round(median(rates),4),
                         low=round(min(rates),4),high=round(max(rates),4),
                         percent=round(100*median(rates)/base,2),
                         peak_c=round(max(t['peak'] for t in group),1),
                         ttft_ms=round(median(t['ttft_ms'] for t in group),1)))
    return rows

def predict(model,x,a):
    if model=='linear':return 1+a*(x-1)
    if model=='power':return x**a
    return 1/(1+a*(1/x-1))

def fit(model,rows):
    def loss(a):
        return mean((100*predict(model,r['cap_mhz']/1368,a)-r['percent'])**2 for r in rows)
    a=min((i/1000 for i in range(1001)),key=loss)
    return a,round(loss(a)**.5,3)

def analyze(folder):
    receipt=json.loads((folder/'receipt.json').read_text())
    trials=receipt['trials']
    blocks=sorted({t['block'] for t in trials})
    if receipt['exit_code'] or len(blocks)<3 or any(not t['match'] for t in trials):
        raise ValueError('need at least three complete verified blocks')
    for b in blocks:
        if sorted(t['mhz'] for t in trials if t['block']==b)!=LEVELS:
            raise ValueError('incomplete block')
    rows=summary(trials)
    models={}
    for model in ('linear','power','reciprocal'):
        a,rmse=fit(model,rows)
        errors=[]
        for b in blocks:
            aa,_=fit(model,summary([t for t in trials if t['block']!=b]))
            for r in summary([t for t in trials if t['block']==b]):
                if r['cap_mhz']!=1368:
                    errors.append(abs(100*predict(model,r['cap_mhz']/1368,aa)-r['percent']))
        models[model]=dict(coefficient=a,rmse_points=rmse,heldout_mae_points=round(mean(errors),3))
    with (folder/'curve.csv').open('w') as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)
    coefficient=models['reciprocal']['coefficient']
    with (folder/'predictions.csv').open('w') as f:
        out=csv.writer(f)
        out.writerow(['mhz','predicted_percent','measured_percent','residual_points','peak_c'])
        for row in rows:
            est=100*predict('reciprocal',row['cap_mhz']/1368,coefficient)
            out.writerow([row['cap_mhz'],round(est,2),row['percent'],round(row['percent']-est,2),row['peak_c']])
    (folder/'fits.json').write_text(json.dumps(models,indent=2))
    print((folder/'curve.csv').read_text(),models)

if __name__=='__main__':analyze(Path(sys.argv[1]))
