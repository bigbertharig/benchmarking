"""Offline correctness gates and measured latency comparisons."""
from pathlib import Path
from statistics import median
import json


def summarize(rows):
    assert len(rows) == 12
    for depth in (4096, 16384, 32768):
        group = [r for r in rows if r['depth']==depth]
        assert len(group) == 4
        assert {(r['model'],r['pos']) for r in group} == {
            (m,p) for m in ('tiny','ll') for p in (10,90)}
        for r in group:
            assert r['cleanup_mib'] <= 32 and r['answer']==r['marker']
            assert len(r['control']) == 32 and len(r['windows']) == 2
            assert r['windows'][1]['snapshot'] > r['windows'][0]['snapshot'] > 0
            for tier in ('ram','peer'):
                assert r['windows'][0][tier]['answer']==r['marker']
                assert all(len(w[tier]['tokens'])==16 for w in r['windows'])
                assert sum((w[tier]['tokens'] for w in r['windows']),[])==r['control'], (r['case'],r['model'],tier)
        windows = [w for r in group for w in r['windows']]
        print(depth,'MiB saved',round(median(w['snapshot'] for w in windows)/2**20,2))
        for tier in ('ram','peer'):
            samples = [w[tier] for w in windows]
            advance = [r['windows'][1]['save_ms'] for r in group
                       if (r['pos']==10) == (tier=='peer')]
            print(tier, 'restore/decode/combined/save1 ms',
                  *[round(median(x[key] for x in samples)) for key in ('restore_ms','decode_ms')],
                  round(median(x['restore_ms']+x['decode_ms'] for x in samples)),
                  round(median(advance)))
        print('peer release MiB range', min(w['peer']['active_mib']-w['peer']['parked_mib'] for w in windows),
              max(w['peer']['active_mib']-w['peer']['parked_mib'] for w in windows))


if __name__ == '__main__':
    summarize(json.loads(Path(__file__).with_name('tiers.json').read_text()))
