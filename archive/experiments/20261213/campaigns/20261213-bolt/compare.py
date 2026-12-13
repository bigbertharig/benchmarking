import json,csv,statistics
from pathlib import Path
def generate():
    rows=[]
    for p in sorted(Path('receipts').glob('*.json'),key=lambda p:p.stat().st_mtime):
        data=json.loads(p.read_text())
        cfg=data['cfg']
        for k,v in cfg['plans'].items():
            for mode,mapping in cfg['cases']:
                if k not in mapping:continue
                def times(tag):
                    return [s['ms'][k] for s in data['steps'] if s['label']==tag and k in s['ms']]
                def mid(x):
                    return round(statistics.median(x),3) if x else None
                ref=mid(times('reference'))
                d=mid(times(mode+'-decode'))
                attached=mid(times(mode+'-attach') or times(mode+'-attach-'+k))
                passed=data['status']=='pass'
                rows.append(dict(case=p.stem,result=data['status'],error=data.get('error',''),model=v[0],weights=v[1],split=v[2],ctx=cfg['ctx'],depth=cfg['depth'],tokens=cfg['tokens'],mode=mode,chat=mapping[k],flash=cfg.get('flash','on'),restore=cfg.get('restore',''),attach_ms=attached,decode_ms=d,reference_ms=ref,chat_tps=round(1000*cfg['tokens']/d,2) if passed and d else None,relative_speed=round(ref/d,3) if passed and ref and d else None,case_gpu_wh=data['power'].get('sampled_gpu_wh'),samples=len(times(mode+'-decode'))))
    if not rows:return
    with open('comparison.tmp','w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    Path('comparison.tmp').replace('comparison.csv')
if __name__=='__main__':generate()

