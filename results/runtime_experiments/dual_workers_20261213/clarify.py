"""Exploratory follow-up on three frequent misses. Run on two reserved idle local endpoints."""
import dual
import transfer
import concurrent.futures as cf
def variants(i, specific):
    base=transfer.tasks(i)
    out={k:base[k] for k in ('bug-bound','patch-pages','logs-retry')}
    if specific:
        for k,hint in {
            'bug-bound':'Identify the conditional guard that must change to reject negative n. Do not select the indexing expression.',
            'patch-pages':'Check that zero items need zero pages and one item needs a page. Compute the constant to add directly to n before division, with no other terms.',
            'logs-retry':'Read top to bottom. Overwrite the status for each ID. Ignore superseded failures. Include only IDs ending in FAIL.'
        }.items():
            prompt,expected=out[k]
            out[k]=(hint+' '+prompt,expected)
    return out

if __name__=='__main__':
    dual.slots={'27':1,'35':1}
    dual.models={k:dual.api(k,'/v1/models')['data'][0]['id'] for k in dual.ports}
    assert '27b' in dual.models['27'].lower() and '35b' in dual.models['35'].lower()
    with open('clarify.jsonl','x') as dual.out, cf.ThreadPoolExecutor(1) as pool:
        for i in range(4):
            for specific in ([False,True] if i%2==0 else [True,False]):
                dual.CASES=variants(i,specific)
                for p in ['27','35']:
                    dual.burst(pool,p,1,200+i*2+int(specific))
    dual.idle()
