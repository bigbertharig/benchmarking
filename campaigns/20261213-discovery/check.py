"""Offline deterministic replay of observed.json with synthetic mutations."""
from copy import deepcopy
import json
from discover import ROOT, report, screen, CASES

if not __debug__:
    raise RuntimeError('Assertions required')
saved = json.loads((ROOT/'receipts/observed.json').read_text())
snap = saved['snapshot']
margin = saved['margin_mib']
assert report(deepcopy(snap), margin) == saved
assert all(v['status'] == 'busy' for v in saved['cases'].values())
idle = deepcopy(snap)
for c in idle['cards']:
    c['free_mib'] = c['total_mib']
baseline = report(idle, margin)['cases']
assert all(v['status'] == 'live_fit' for v in baseline.values())
remapped = deepcopy(idle)
remapped['cards'].reverse()
for i, c in enumerate(remapped['cards']):
    if c['backend'] == 'CUDA':
        c['index'] = 20+i
    else:
        c['drm'] = 'card'+str(30+i)
assert report(remapped, margin)['cases'] == baseline
changed = deepcopy(idle)
for c in changed['cards']:
    c['id'] = 'other-' + c['id']
for case, outcome in report(changed, margin)['cases'].items():
    expected = {k:'other-'+v for k,v in baseline[case]['live']['assignment'].items()}
    assert outcome['live']['assignment'] == expected
checks = ['replay', 'busy vs capacity', 'idle', 'reordered and renumbered', 'replacement IDs']
for name, updates in [('empty ID', dict(id='')), ('duplicate ID', dict(id=idle['cards'][1]['id'])),
                      ('duplicate PCI', dict(pci=idle['cards'][1]['pci'])),
                      ('negative', dict(free_mib=-1)), ('impossible', dict(total_mib=1)),
                      ('missing free', dict(free_mib=None))]:
    cards = deepcopy(idle['cards'])
    cards[0].update(updates)
    try:
        screen(cards)
    except ValueError:
        checks.append(name)
    else:
        raise AssertionError(name)
for key, value, status in [('temperature_c', None, 'health_exclusion'),
                           ('temperature_c', 85, 'health_exclusion'),
                           ('backend', 'other', 'no_capacity_match'),
                           ('model', 'other', 'no_capacity_match'),
                           ('free_mib', 0, 'busy')]:
    changed = deepcopy(idle)
    next(c for c in changed['cards'] if c['backend']=='Vulkan')[key] = value
    cases = report(changed, margin)['cases']
    assert cases['mixed14']['status'] == cases['hybrid35']['status'] == status
    assert cases['cuda14']['status'] == 'live_fit'
    checks.append(f'AMD {key}={value} gives {status}')
print(json.dumps(dict(status='pass', checks=checks, count=len(checks), cases=CASES), indent=2))
