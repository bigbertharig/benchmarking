"""Audit native Qwen pipeline and Vulkan timings from a dated result folder."""
import csv
import json
from pathlib import Path
from statistics import median
import sys

prompt = [785, 6722, 315, 9625, 374]


def read(folder):
    receipt = json.loads((folder / 'receipt.json').read_text())
    gpu = (folder / 'runs.jsonl').exists()
    if gpu:
        if not receipt['released'] or receipt['before'] != receipt['after']:
            raise ValueError('claim cleanup')
    elif receipt['exit_code'] != 0:
        raise ValueError('failed CPU run')
    path = folder / ('runs.jsonl' if gpu else 'events.jsonl')
    return [json.loads(line) for line in path.read_text().splitlines()]


def cpu(folder):
    events = read(folder)
    meta = events[0]
    if (meta['hosts'] != ['worker-'+str(n) for n in (17,11,12,13,14,16,10)]
            or (meta['mhz'],meta['threads'],meta['decode_threads'],meta['cap']) != (816,2,4,512)):
        raise ValueError('different CPU conditions')
    req, = [e for e in events if e['event']=='request']
    reply, = [e for e in events if e['event']=='reply']
    if req['prompt']!=prompt or events[-1]['codes']!=[0]*7 or len(reply['ids'])!=12:
        raise ValueError('CPU protocol')
    steps=[e for e in events if e['event']=='step']
    if [s['n'] for s in steps]!=[5]+[1]*11:
        raise ValueError('missing steps')
    logs=[(folder/(h+'.log')).read_text().splitlines()[-1].split() for h in meta['hosts']]
    if not all(r[0]=='closed' and r[-1]=='0' for r in logs):
        raise ValueError('incomplete release')
    return reply, max(float(r[1]) for r in logs),sum(int(r[3]) for r in logs)


def gpu(folder,tag,num):
    rows=[r for r in read(folder) if r['model']==tag]
    stop, = [r for r in rows if r['event']=='stop']
    total={'q06':29, 'q17':29, 'q4':37, 'q8':37, 'q14':49}[tag]
    if not any(f'offloaded {total}/{total} layers' in l for l in stop['logs']):
        raise ValueError('partial offload')
    if sum('model buffer size' in l and 'Vulkan' in l and 'Host' not in l for l in stop['logs'])!=num:
        raise ValueError('placement')
    results=[r for r in rows if r['event']=='result' and not r['warmup']]
    if len(results)!=5:raise ValueError('missing repetitions')
    for r in results:
        t=r['timings']
        if (r['request']['prompt']!=prompt or t['cache_n'] or t['prompt_n']!=5 or
                t['predicted_n']!=12 or len(r['tokens'])!=12 or r['tokens']!=results[0]['tokens']):
            raise ValueError('GPU timing or parity')
    return results[0]['tokens'],median(11000/r['timings']['predicted_ms'] for r in results)


def analyze(root):
    rows=[]
    for tag,run,dual in [('q06','cpu06','dual-small'),('q17','cpu17','dual-small'),('q4','cpu4','dual-retry'),('q8','cpu8-disk','dual-large'),('q14','cpu14','dual-retry')]:
        reply,peak,pauses=cpu(root/run)
        for num in ([1,2] if tag!='q14' else [2]):
            single=root.parent/'20261213-gpu-ratio/trial02' if tag in ('q06','q17') else root/'single'
            ids,speed=gpu(single if num==1 else root/dual,tag,num)
            matches=ids==reply['ids']
            forced=None
            if not matches:
                check,_,_=cpu(root/(run+'-matched'))
                if check['forced']!=ids:raise ValueError('history mismatch')
                forced=check['tps']
            rows.append(dict(model=tag,cards=num,cpu_tps=round(reply['tps'],5),
                             gpu_tps=round(speed,4),speedup=round(speed/reply['tps'],2),
                             tokens_identical=matches,peak_cpu=peak,pauses=pauses,
                             matched_cpu_tps=round(forced,5) if forced else '',
                             matched_ratio=round(speed/forced,2) if forced else ''))
    with (root/'speed.csv').open('w') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print((root/'speed.csv').read_text())


if __name__=='__main__':
    analyze(Path(sys.argv[1]))
