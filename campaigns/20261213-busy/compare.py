from pathlib import Path
import json,csv,statistics as st,math
def generate():
 rows=[]
 for p in sorted(Path('receipts').glob('*.json')):
  r=json.loads((Path('raw')/p.stem/'result.json').read_text())
  if r['status']!='pass':continue
  for mode in ['host','gpu']:
   def group(x):return [s for s in r['steps'] if s['label']==mode+'-'+x]
   for k in r['pids']:
    def field(x,f):return [s['replies'][k][f] for s in group(x)]
    gaps=sorted(sum(field('duet','gaps'),[]))
    med=lambda vals:round(st.median(vals),2)
    rows.append(dict(case=p.stem,model=r['cfg']['plans'][k][0],mode=mode,solo_ms=med(field('solo','ms')),duet_ms=med(field('duet','ms')),restore_ms=med(field('restore','ms')),gap95_ms=round(gaps[math.ceil(.95*len(gaps))-1],2),paired_ms=med([1000*(a['elapsed']+b['elapsed']) for a,b in zip(group('restore'),group('duet'))])))
 if rows:
  with open('comparison.csv','w') as f:
   w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
if __name__=='__main__':generate()
