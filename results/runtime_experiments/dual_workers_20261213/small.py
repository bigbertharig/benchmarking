"""Sanity check the routing experiment on a different model pair."""
import concurrent.futures as cf
import dual
if __name__=='__main__':
    dual.slots={'4':4,'7':4}
    dual.ports={'4':11434,'7':11435}
    dual.models={k:dual.api(k,'/v1/models')['data'][0]['id'] for k in dual.ports}
    assert '4b' in dual.models['4'].lower() and '7b' in dual.models['7'].lower()
    with open('small.jsonl','x') as dual.out, cf.ThreadPoolExecutor(8) as pool:
        for i in range(2):
            policies=['4','7','next']
            if i:policies.reverse()
            for p in policies:
                dual.burst(pool,p,8,38+i*10)
    dual.idle()
