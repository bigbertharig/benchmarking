import json, csv, statistics, hashlib
from pathlib import Path
def rows():
 for f in sorted(Path('raw').glob('*/result.json')):
    r=json.loads(f.read_text())
    if r['status']!='pass' or (f.parent/'exit').read_text().strip()!='0':continue
    cfg=r['cfg']
    for mode,placements in cfg['cases']:
        def hits(action):return [s for s in r['steps'] if s['label']==mode+'-'+action]
        a,b=hits('attach'),hits('decode')
        assert len(a)==len(b)==cfg['reps']
        for n,(attach,decode) in enumerate(zip(a,b),1):
            participants=list(placements)
            durations=[decode['replies'][k]['ms']/1000 for k in participants]
            ref=next(s for s in r['steps'] if s['label']=='reference')
            for k in participants:
                assert ref['replies'][k]['tokens']==decode['replies'][k]['tokens']
            yield [f.parent.name,mode,n,attach['elapsed'],decode['elapsed'],len(participants)*cfg['tokens']/decode['elapsed'],attach['elapsed']+decode['elapsed'],*[cfg['tokens']/t for t in durations]]
if __name__=='__main__':
 with open('paired-turns.csv','w',newline='') as out:
    w=csv.writer(out)
    w.writerow(['case','mode','rep','attach_wall_s','decode_wall_s','aggregate_decode_tps','combined_wall_s','q27_tps','q4_tps'])
    for row in rows():w.writerow([round(x,3) if isinstance(x,float) else x for x in row])
