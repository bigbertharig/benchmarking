import json,sys,uuid,urllib.request,traceback,hashlib
from pathlib import Path
import research_review as r
import score_research_review as score
root=Path('/data/bench-staging/harness64-1217b')
idx=r.Tools(root)
idx.wide=True
assert idx.files==json.loads((root/'paths.json').read_text())
assert hashlib.sha256((root/'corpus.sqlite').read_bytes()).hexdigest()=='6acb597bd74fe2e61282ac12928e0884e4d4da430cf54ebe392ef88ba3ab4adb'
tasks=[dict(t,domain='repository' if t['id'][0]=='G' else 'privacy') for t in json.loads((root.parent/'blind64-1217/tasks.json').read_text()) if t['type']=='claim']
assert len(tasks)==len({t['id'] for t in tasks})==24
model,gpu,mode=sys.argv[1:]
if mode=='pilot': tasks=[t for t in tasks if t['id'] in ('G04','G05','G06')]
out=Path(model)
out.mkdir(exist_ok=True)
owner='review64-'+uuid.uuid4().hex[:12]
r.FINALISTS[model]=512
r.PROFILES[model]=dict(max_tokens=2048, final_tokens=2048)
# Strata validates JSON server-side and can return no answer or token counts.
# Represent zero delivered tokens separately from unknown compute usage.
import urllib.error
original_ask=r.base.ask
def ask(*args, **kwargs):
 try:
  return original_ask(*args, **kwargs)
 except urllib.error.HTTPError as exc:
  if exc.code!=502 or model!='qwen3.8-flash-next:q2_0':
   raise
  error=json.loads(exc.read()).get('error',{})
  if error.get('code')!='structured_output_failed':
   raise
  print(model,task['id'],'structured_output_failed',flush=True)
  return '', 'structured_output_failed', dict(completion_tokens=0,usage_unreported=True)
r.base.ask=ask
l=None
try:
 l=r.base.rigctl('load-model',model,'--gpus',gpu,'--ctx','65536','--use','benchmark','--profile','default','--owner',owner,'--wait','900','--json')
 r.base.save(out/(owner+'-load.json'),l)
 assert l['state']=='ready' and l['model']==model and l['ctx']==65536 and l['gpus']==list(map(int,gpu.split(',')))
 port=int(l['port'])
 with urllib.request.urlopen(f'http://127.0.0.1:{port}/v1/models',timeout=15) as response:
  mid=json.load(response)['data'][0]['id']
 print(model,mid,flush=True)
 for task in tasks:
  dest=out/(task['id']+'.json')
  if dest.exists():
   rec=json.loads(dest.read_text())
   assert rec['model']==model and rec['task']==task
  else:
   rec=dict(model=model,**r.worker(idx,task,port,mid,model))
   r.base.save(dest,rec)
  score.replay(idx,task,model,rec)
  print(model,task['id'],len(rec['events']),bool(rec['final']),flush=True)
finally:
 clean=r.base.rigctl('cancel-owner',owner,'--reason','64K repository trial ended')
 r.base.save(out/(owner+'-cleanup.json'),clean)
 assert not clean['errors'] and (not l or l['lease'] in clean['leases_released'])
 idx.corpus.close()
