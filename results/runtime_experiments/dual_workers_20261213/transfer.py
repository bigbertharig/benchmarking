"""Generate new variants of eight short independent tasks for a paired transfer check."""
import concurrent.futures as cf
import dual
def tasks(i):
    key=['state','result','flag','entry'][i]
    names=['xyz','mno','pqr','uvw'][i]
    a,b,c=names
    f=['sync','join','merge','export'][i]
    x=13+i
    return {
      'patch-cache': (f"Python: return {key} for every value except None (including empty strings). Fill GAP in if {key} GAP None: return {key}. Supply only the Python identity operator as a string.",'is not'),
      'patch-pages': (f"Patch the missing integer literal as a JSON number. For page size {x}, compute pages needed for n >= 0 using (n + GAP) // {x}.",x-1),
      'logs-retry': (f"Each line supersedes earlier status for the same ID. Return a sorted list of IDs whose latest status is FAIL. Oldest first:\n{c} PASS\n{a} FAIL\n{b} FAIL\n{c} FAIL\n{b} PASS\n{a} PASS",[c]),
      'logs-tests': (f"Collect sorted failed test names, excluding expected failures, as an array.\nXFAIL test_{f}\nFAILED test_{c}\nPASSED test_{b}\nFAILED test_{a}",sorted(['test_'+c,'test_'+a])),
      'bug-bound': (f"In this Python fragment, which numbered line allows negative indexes? Return an integer.\n{x} def {f}(items,n):\n{x+1}     if n < len(items):\n{x+2}         return items[n]",x+1),
      'bug-state': (f"Which line creates a shared mutable default? Return an integer.\n{x} def {f}(value, {key}={{}}):\n{x+1}     {key}['latest']=value\n{x+2}     return {key}",x),
      'docs-default': (f"Output the documented and implemented integer defaults in that order as an array. Command sample --{f} 123. Help says default {x}. Parser: add_argument('--{f}', type=int, default={2*x}).",[x,x*2]),
      'docs-flag': (f"Extract the new CLI flag as a string including both dashes. The old --{key} option was renamed to --{f}. --dry-run is unchanged.",'--'+f)
    }
if __name__=='__main__':
    dual.slots={'27':4,'35':4}
    dual.models={k:dual.api(k,'/v1/models')['data'][0]['id'] for k in dual.ports}
    assert '27b' in dual.models['27'].lower() and '35b' in dual.models['35'].lower()
    with open('transfer.jsonl','x') as dual.out, cf.ThreadPoolExecutor(8) as pool:
        for i in range(4):
            dual.CASES=tasks(i)
            policies=['27','next','skill','35']
            for p in policies[i:]+policies[:i]:
                dual.burst(pool,p,8,100+i)
    dual.idle()
