import admission as a,subprocess as sp,sys,json,time
def profile(k):
 return dict(max_tokens=4096,cost={'0':512} if k=='a' else {str(i):128 for i in (2,3,4,5)})
def reserve(k,name):
 def observe():
  free=list(map(int,sp.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits']).split()))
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
