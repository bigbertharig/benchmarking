"""Snapshot-only cross-check for the Pi's configured gpu SSH alias."""
from pathlib import Path
import sys,subprocess,json,datetime
from discover import report,ROOT

def status():
    s=json.loads(subprocess.check_output([sys.executable,'-B',str(Path.home()/'llm-gateway/tools/rigctl.py'),'status','--json'],timeout=40))
    return dict(observed=s['observed_at'],in_control=s['controller']['in_control'],fresh=s['guard']['fresh'],admitted=s['guard']['loads_admitted'],scan_ok=s['gpu_scan']['ok'],cards=len(s['gpu_scan']['ids']),claims=len(s['claims']),leases=len(s['leases']))

def screen(s,card_count):
    if not all(s[key] is True for key in ('fresh','admitted','scan_ok','in_control')):return 'guard_hold'
    if s['cards']!=card_count:return 'inventory_mismatch'
    if s['claims'] or s['leases']:return 'exclusive_rig_unavailable'
    return 'needs_fresh_claim_and_verified_mapping'

if __name__=='__main__':
    before=status()
    result=json.loads(subprocess.check_output([sys.executable,'-B',str(ROOT/'discover.py'),'--host','gpu','--margin','256'],timeout=50))
    after=status()
    result['controller']=[before,after]
    result['screen']=[screen(s,len(result['snapshot']['cards'])) for s in (before,after)]
    result['authorized']=False
    print(json.dumps(result,indent=2))
