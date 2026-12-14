import json,time,threading,urllib.request as u,traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
url='http://127.0.0.1:8080'
out=Path('/results/result.json')
r={'status':'fail','requests':[],'peak_slots':0}
def save():
 p=out.with_suffix('.tmp')
 p.write_text(json.dumps(r,indent=2))
 p.replace(out)
def get(path):
 with u.urlopen(url+path,timeout=3) as f:return json.load(f)
def slots():
 return sum(bool(x['is_processing']) for x in get('/slots'))
def ask(marker,barrier=None,prior=None,cancel=False):
 messages=[dict(role='user',content='My personal label is '+marker+'. Repeat this exact label with no changes, once on each of 80 lines. Do not number lines. Start now.')]
 if prior:messages.extend([dict(role='assistant',content=prior),dict(role='user',content='Return just my original label once. Nothing else.')])
 payload=dict(model='local',messages=messages,stream=True,max_tokens=2048 if cancel else 96,temperature=0,seed=17,ignore_eos=not bool(prior))
 req=u.Request(url+'/v1/chat/completions',json.dumps(payload).encode(),{'Content-Type':'application/json'})
 if barrier:barrier.wait(10)
 start=time.monotonic();parts=[];done=False;first=None
 with u.urlopen(req,timeout=60) as f:
  for line in f:
   if not line.startswith(b'data:'):continue
   raw=line[5:].strip()
   if raw==b'[DONE]':done=True;break
   delta=json.loads(raw)['choices'][0]['delta'].get('content')
   if not delta:continue
   parts.append(delta)
   if first is None:first=time.monotonic()
   if cancel and len(parts)>=8:break
 return dict(marker=marker,cancel=cancel,turn=2 if prior else 1,done=done,text=''.join(parts),chunks=len(parts),first_ms=round(1000*(first-start),1),elapsed_ms=round(1000*(time.monotonic()-start),1))
def pair(a,b,cancel=False):
 gate=threading.Barrier(3)
 with ThreadPoolExecutor(2) as pool:
  jobs=[pool.submit(ask,a,gate,None,cancel),pool.submit(ask,b,gate)]
  gate.wait(10)
  peak=0
  while not all(j.done() for j in jobs):
   peak=max(peak,slots());time.sleep(.015)
  vals=[j.result() for j in jobs]
 r['requests'].extend(vals)
 r.setdefault('overlap',[]).append(peak)
 r['peak_slots']=max(peak,r['peak_slots'])
 save()
 return vals
def idle():
 for _ in range(100):
  if slots()==0:return True
  time.sleep(.05)
 return False
try:
 for i in range(90):
  try:
   if get('/health')['status']=='ok':break
  except OSError:pass
  time.sleep(1)
 props=get('/props')
 r['total_slots']=props['total_slots']
 assert r['total_slots']==2
 first=pair('AMBER7421','COBALT5936')
 for x in reversed(first):
  r['requests'].append(ask(x['marker'],prior=x['text']))
 cancel,peer=pair('CEDAR1019','TOPAZ8462',True)
 r['idle_after_cancel']=idle()
 r['requests'].append(ask('CEDAR1019',prior='CEDAR1019'))
 pair('RIVER6021','ORBIT4853')
 r['idle_at_end']=idle()
 labels={v['marker'] for v in r['requests']}
 for x in r['requests']:
  x['foreign']=sorted(m for m in labels if m!=x['marker'] and m in x['text'])
  x['correct']=not x['foreign'] and (not x['done'] and x['chunks']==8 if x['cancel'] else x['done'] and x['marker'] in x['text'])
 assert len(r['requests'])==9 and all(x['correct'] for x in r['requests'])
 assert r['idle_after_cancel'] and r['idle_at_end'] and min(r['overlap'])==2
 r['status']='pass'
except Exception:
 r['error']=traceback.format_exc()
finally:save()
