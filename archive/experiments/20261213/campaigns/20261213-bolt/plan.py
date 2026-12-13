import json,itertools
from pathlib import Path
w=json.loads(Path('weights.json').read_text())
vals=[w['blocks'][str(i)]/1048576 for i in range(88)]+[(w['other']['output.weight']+w['other']['output_norm.weight'])/1048576]
prefix=list(itertools.accumulate(vals,initial=0))
caps=[24564,8192,6144,6144,6144]
def layout(cuts):
 marks=(0,*cuts,89)
 used=[prefix[b]-prefix[a] for a,b in zip(marks,marks[1:])]
 margin=[cap-u for cap,u in zip(caps,used)]
 counts=[b-a for a,b in zip(marks,marks[1:])]
 return dict(cuts=cuts,counts=counts,weights_mib=used,margin_mib=margin)
def score(c):
 p=layout(c)
 return min(m-t for m,t in zip(p['margin_mib'],[1536,1024,1024,1024,1024]))
best=max(itertools.combinations(range(40,87),4),key=score)
p=dict(gpu=[0,2,1,3,4],original=layout((45,59,69,79)),candidate=layout(best))
# Midpoint cuts avoid float rounding in layer_index / 89 comparisons.
a,b,c,d,e=p['candidate']['counts']
p['split']=[2*a-1,2*b,2*c,2*d,2*e+1]
print(p)
Path('plan.json').write_text(json.dumps(p,indent=1))
