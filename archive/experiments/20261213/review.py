"""Regenerate the paired and Bolt status from immutable raw outputs on the Pi."""
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
import json, hashlib, re, statistics, os
os.chdir(Path(__file__).resolve().parent)
def read(p):
    return json.loads(p.read_text())
def atomic(f,text):
    t=f.with_suffix('.new')
    t.write_text(text)
    t.replace(f)
def stage(path):
    out=[]
    events=path/'last.json'
    terminal=path/'terminal.json'
    if terminal.exists():
        t=read(terminal)
        out.append(f"Controller exit {t['exit']}, restoration {t['restoration']}, {t.get('finish')}.")
    elif events.exists():
        e=read(events)
        out.append(f"Last controller event {e['kind']} {e.get('case','')} at {e['time']}.")
    else:out.append('Waiting for handoff.')
    out+=['','| Case | Result | Mode | Model | Prompt | Attach s | Decode t/s | Main t/s | Samples |','|---|---|---|---|---:|---:|---:|---:|---:|']
    notes=[]
    for f in sorted((path/'raw').glob('*/result.json'),key=lambda f:f.stat().st_mtime):
        r=read(f)
        d=f.parent
        cfg=r['cfg']
        if not (d/'exit').exists():
            if r['steps']:notes.append(f"{d.name} last checkpoint {r['steps'][-1]['label']}.")
            continue
        if r['status']!='pass' or (d/'exit').read_text().strip()!='0':
            notes.append(f"Failed {d.name} at {r['steps'][-1]['label']} with {r.get('error','check exit or telemetry')}.")
            continue
        def records(label):
            return [s['replies'] for s in r['steps'] if s['label']==label]
        for key,plan in cfg['plans'].items():
            base=records('reference')[0][key]
            log=(d/(key+'.log')).read_text(errors='replace')
            for mode,placement in cfg['cases']:
                values=[s[key] for s in records(mode+'-decode')]
                attach=[s[key] for s in records(mode+'-attach')]
                assert len(values)==len(attach)==cfg['reps']
                assert all(a['device']==placement[key] and a['extra_used']==cfg['depth'] for a in attach)
                assert all(v['tokens']==base['tokens'] and len(v['tokens'])==cfg['tokens'] for v in values)
                assert placement[key]+' KV buffer size' in log, (d,placement[key])
                speed=1000*cfg['tokens']/statistics.median(v['ms'] for v in values)
                ms=statistics.median(a['ms'] for a in attach)
                main=1000*cfg['tokens']/base['ms']
                out.append(f"| {d.name} | pass | {mode} {placement[key]} | {plan[0]} | {cfg['depth']} | {ms/1000:.2f} | {speed:.2f} | {main:.2f} | {len(values)} |")
            if plan[0]=='bolt':
                layers=Counter(re.findall(r'assigned to device (CUDA[0-9]+)',log))
                target=read(path/'plan.json')
                actual=[layers['CUDA'+str(i)] for i in target['gpu']]
                notes.append(f"{d.name} layer counts {actual}, planned {target['candidate']['counts']}.")
        power=read(d/'power.json')
        delta=max(abs(a-b) for a,b in zip(r['after'],r['cold']))
        notes.append(f"{d.name} max absolute card change after exit {delta} MiB. Minimum available system memory {power['min_available_mib']:.0f} MiB.")
    if terminal.exists():
        files=sorted(p for p in path.rglob('*') if p.is_file() and not p.is_symlink() and p.suffix not in ['.pyc'] and p.name not in ['SHA256SUMS','SHA256SUMS.new','checks.jsonl','watch-latest.json','events.log'])
        atomic(path/'SHA256SUMS',''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+str(f.relative_to(path))+'\n' for f in files))
    return '\n'.join(out+['']+['- '+s for s in notes])
text=['# Pi GPU results', '','[Five-layout portability campaign](campaigns/20261213-portability/README.md) passed across five models and ten placements. [Timing data](campaigns/20261213-portability/comparison.csv) and [controller receipt](campaigns/20261213-portability/terminal.json) cover the short-context screen. Both services returned ready. See the [consolidated report](REPORT-20261213.md) for parking and priority results. See [32K replay and HTTP concurrency](campaigns/20261213-depth/README.md) and [device discovery](campaigns/20261213-discovery/README.md). The tables below cover the earlier paired and Bolt runs.','',datetime.now(timezone.utc).isoformat(),'','Short greedy token parity. Rates divide output length by median decode duration. Attach includes prefill. Each main reference was measured once with the same resident model set.']
for name in ('20261213-paired','20261213-bolt'):
    text+=['','## '+name,'',stage(Path('campaigns')/name)]
atomic(Path('RESULTS.md'),'\n'.join(text)+'\n')

