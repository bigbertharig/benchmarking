"""Repeat the short decode screen on a reserved loopback endpoint. No lease changes."""
import concurrent.futures as cf
import json,sys,time,urllib.request as u
from pathlib import Path

def req(path,body=None):
    r=u.Request('http://127.0.0.1:'+str(port)+path,json.dumps(body).encode() if body else None,{'Content-Type':'application/json'})
    with u.urlopen(r,timeout=180) as res:return json.load(res)
def decode(j):
    prompt=f'Experiment {j}. List the integers from 1 to 500 in ascending order.\n1\n2\n'
    d=req('/completion',dict(prompt=prompt,temperature=0,seed=42,n_predict=count,ignore_eos=True,cache_prompt=False,return_tokens=True))
    return dict(n=d['tokens_predicted'],tps=d['timings']['predicted_per_second'],tokens=d.get('tokens'),text=d['content'])

if __name__=='__main__':
    port=int(sys.argv[1])
    count=int(sys.argv[2])
    assert count in (32,64)
    assert len(req('/slots'))==2 and all(not x['is_processing'] for x in req('/slots'))
    with open(sys.argv[3],'x') as f:
        warm=decode(0)
        t=time.monotonic()
        with cf.ThreadPoolExecutor(2) as pool:r=list(pool.map(decode,[1,2]))
        wall=time.monotonic()-t
        assert all(x['n']==count for x in [warm,*r])
        assert all(not s['is_processing'] for s in req('/slots'))
        print(json.dumps(dict(single=warm['tps'],pair=2*count/wall,answers=[warm,*r])),file=f)
