from pathlib import Path
from completion import exit_code
import json,subprocess,datetime
def read(path):return json.loads(Path(path).read_text())
t=read('terminal.json')
q=read('queue.json')
r=t['results']
assert len(q)==8 and t['exit']==2 and t['error'] is None and len(r)==len(q)+1
assert exit_code(q,r,True,t['restoration'],t['error'])==0
depth={k:v for k,v in r.items() if k!='http'}
assert exit_code(q,depth,False,'restored',None)==0
assert exit_code(q,depth,True,'restored',None)==2
assert exit_code(q,dict(r,http='fail'),True,'restored',None)==2
assert exit_code(q,dict(r,unknown='pass'),True,'restored',None)==2
assert exit_code(q,r,True,'held',None)==1
assert exit_code(q,r,True,'restored','exception')==1
for name in q:
 receipt=read('receipts/'+name+'.json')
 assert receipt['exit']==0 and receipt['status']=='pass' and not receipt['stop']
for script in ['verify_depth.py','verify_http.py']:
 subprocess.run(['python3','-B',script],check=True)
print('Validated nine stages with corrected completion logic. Original controller exit 2.')
