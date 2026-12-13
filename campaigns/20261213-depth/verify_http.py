from pathlib import Path
import json,re
d=Path('raw/http')
r=json.loads((d/'result.json').read_text())
assert r==json.loads(Path('receipts/http.json').read_text())
assert r['status']=='pass' and r['total_slots']==2 and r['overlap']==[2,2,2]
assert r['idle_after_cancel'] and r['idle_at_end'] and len(r['requests'])==9
assert (d/'exit').read_text().strip()=='0' and not (d/'STOP').exists()
labels={v['marker'] for v in r['requests']}
assert len(labels)==6
for i,v in enumerate(r['requests']):
 assert v['marker'] in v['text'] and not any(t in v['text'] for t in labels-{v['marker']})
 assert v['done']==(i!=4) and v['cancel']==(i==4)
 if v['turn']==2:assert v['text'].strip()==v['marker']
 if i==4:assert v['chunks']==8
 if i==5:assert v['chunks']==96
log=(d/'server.log').read_text()
task=re.findall(r'cancel task, id_task = (\d+)',log)
assert len(task)==1
m=re.search(r'release: id\s+(\d+) \| task '+task[0]+r' \| stop processing:',log)
assert m and re.search(r'release: id\s+'+m[1]+r' \| task ',log[m.end():])
print('9 requests, 3 overlapping pairs, 1 server cancellation and subsequent slot reuse verified')
