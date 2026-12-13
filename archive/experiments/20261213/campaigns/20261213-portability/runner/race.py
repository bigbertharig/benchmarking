import admission as a,subprocess as sp,sys,json,time
import json,os
from pathlib import Path
def profile(k):
 return dict(max_tokens=4096,cost=json.loads(os.environ['BB_COST'])[k])
def amd(i):
 root=Path('/sys/class/drm/card'+str(i)+'/device')
 return (int((root/'mem_info_vram_total').read_text())-int((root/'mem_info_vram_used').read_text()))//1048576
def reserve(k,name):
 def observe():
  free=list(map(int,sp.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits']).split()))
  free.extend([amd(6),amd(7)])
  return {d:(v+128,128,free[int(d)],False,{}) for d,v in profile(k)['cost'].items()}
 return a.reserve('/tmp/slot'+k,name,name,4096,profile(k),observe)
def mark(k,name,state):
 a.reconcile('/tmp/slot'+k,name,name,state,verified=True,profile=profile(k))
if __name__=='__main__':
 k,name=sys.argv[1:]
 print('ready',flush=True)
 input()
 try:print(reserve(k,name))
 except a.Refused as e:
  if not str(e).startswith('capacity:'):raise
  print(False)
