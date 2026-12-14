"""Reduce the Pi campaign without publishing private logs or inventory."""
import json
from pathlib import Path
import sys


def extract(base):
    queue = json.loads((base / 'queue.json').read_text())
    terminal = json.loads((base / 'terminal.json').read_text())
    assert terminal['exit'] == 0 and terminal['restoration'] == 'restored'
    rows = []
    for name, cfg in queue.items():
        d = base / 'raw' / name
        assert (d/'exit').read_text().strip() == '0' and not (d/'STOP').exists()
        run = json.loads((d/'result.json').read_text())
        assert run['cfg'] == cfg and run['status'] == terminal['results'][name] == 'pass'
        assert set(run['exits'].values()) == {0}
        steps = {step['label']:step for step in run['steps']}
        assert len(steps) == 19
        for k, plan in cfg['plans'].items():
            def reply(label):
                data = steps[label]['replies'][k]
                assert data['ok']
                return data
            peer = cfg['targets'][k]
            index = int(peer.removeprefix('CUDA'))
            def used(label):
                return steps[label]['mem'][index]
            def answer(data):
                return data['text'].split('<|',1)[0].strip()
            assert reply('load-'+k)['extra_used'] == cfg['depth']
            control = reply('control')
            row = dict(case=name, model=plan[0], depth=cfg['depth'], pos=cfg['pos'],
                       target=peer, marker=cfg['markers'][k], control=control['tokens'],
                       answer=answer(control), cleanup_mib=max(abs(x-y) for x,y in
                       zip(run['cold'],run['after'],strict=True)), windows=[])
            for j in range(2):
                saved = reply('save'+str(j))
                window = dict(snapshot=saved['state_bytes'], save_ms=saved['ms'])
                for tier in ('ram','peer'):
                    key = str(j)+'-'+tier
                    restore = reply('restore'+key)
                    decode = reply('decode'+key)
                    assert restore['device'] == ('CPU' if tier=='ram' else peer)
                    assert restore['state_bytes'] == saved['state_bytes']
                    assert restore['extra_used'] == cfg['depth']+16*j
                    assert decode['extra_used'] == cfg['depth']+16*(j+1)
                    window[tier] = dict(restore_ms=restore['ms'], decode_ms=decode['ms'],
                        park_ms=reply('park'+key)['ms'], tokens=decode['tokens'],
                        active_mib=used('decode'+key), parked_mib=used('park'+key))
                    if not j:
                        window[tier]['answer'] = answer(decode)
                row['windows'].append(window)
            rows.append(row)
    return rows


if __name__ == '__main__':
    print(json.dumps(extract(Path(sys.argv[1])),indent=2))
