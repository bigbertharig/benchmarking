"""Read-only remote inventory and local placement screen."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent/'20261213-portability'))
import placement

CASES = ('small', 'swapped', 'cuda14', 'mixed14', 'hybrid35')


def screen(cards):
    if not cards:
        raise ValueError('Empty discovery')
    placement.fit([], cards, 0)
    if len({c['pci'] for c in cards if c['pci']}) != len(cards):
        raise ValueError('Duplicate or missing PCI address')
    for c in cards:
        if type(c['total_mib']) is not int or not 0 < c['total_mib'] or c['free_mib'] > c['total_mib']:
            raise ValueError('Invalid VRAM')
        temp = c['temperature_c']
        if temp is None or not 0 <= temp < 85:
            c['health'] = 'missing or out-of-range temperature'
        elif c['backend'] == 'CUDA' and c.get('compute_mode') != 'Default':
            c['health'] = 'review compute mode'
        else:
            c['health'] = 'screen passed'
    return [c for c in cards if c['health'] == 'screen passed']


def assess(needs, cards, margin):
    try:
        return dict(fits=True, assignment=placement.fit(needs, cards, margin))
    except ValueError as err:
        if not str(err).startswith('No qualified free card'):
            raise
        return dict(fits=False, reason=str(err))


def report(snapshot, margin):
    cards = snapshot['cards']
    live = screen(cards)
    capacity = [dict(c, free_mib=c['total_mib']) for c in cards]
    results = {}
    for case in CASES:
        needs = list(placement.requirements(case))
        physical = assess(needs, capacity, margin)
        current = assess(needs, live, margin)
        status = ('live_fit' if current['fits'] else
                  'no_capacity_match' if not physical['fits'] else
                  'health_exclusion' if assess(needs, cards, margin)['fits'] else
                  'busy')
        results[case] = dict(status=status, capacity=physical, live=current)
    return dict(snapshot=snapshot, margin_mib=margin, cases=results)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--host', default='gpu')
    p.add_argument('--margin', type=int, default=256)
    args = p.parse_args()
    raw = subprocess.check_output(
        ['ssh', '-T', '-oBatchMode=yes', '-oConnectTimeout=10', '--', args.host, 'python3 -B -'],
        input=(ROOT/'probe.py').read_bytes(), timeout=40)
    result = report(json.loads(raw), args.margin)
    print(json.dumps(result, indent=2))
