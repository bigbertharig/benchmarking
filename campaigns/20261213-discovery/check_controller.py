import json
from controller_screen import ROOT,screen
r=json.loads((ROOT/'receipts/reserved.json').read_text())
assert not r['authorized'] and r['screen']==['exclusive_rig_unavailable']*2
assert all(c['status']=='live_fit' for c in r['cases'].values())
for s in r['controller']:
 assert screen(s,8)=='exclusive_rig_unavailable'
 free=dict(s,leases=0,claims=0)
 assert screen(free,8)=='needs_fresh_claim_and_verified_mapping'
 assert screen(free,7)=='inventory_mismatch'
 for key in ('fresh','admitted','scan_ok','in_control'):
  assert screen(dict(free,**{key:False}),8)=='guard_hold'
print('Controller samples and synthesized guard exclusions passed')
