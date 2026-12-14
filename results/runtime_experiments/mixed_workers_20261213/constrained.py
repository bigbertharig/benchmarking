"""Replay the same seeded repair asking the server for a JSON object."""
import json
import repair
from concurrent.futures import ThreadPoolExecutor
base=repair.request
def structured(p,path,data=None):
    if path=='/v1/chat/completions':
        data=dict(data,response_format={'type':'json_object'})
    return base(p,path,data)
if __name__=='__main__':
    repair.request=structured
    with open('constrained.jsonl','x') as f,ThreadPoolExecutor(2) as pool:
        def replay(p):
            for n in (16384,32768):
                result=repair.test(p,n)
                print(json.dumps(result),file=f,flush=True)
                print(p,n,result['prompt'],result['seconds'],result['ok'],flush=True)
        list(pool.map(replay,repair.ports))
