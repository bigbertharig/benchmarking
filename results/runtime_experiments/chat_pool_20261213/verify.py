"""Offline check of exported evidence. Requires only the standard library."""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT / name).read_text())


def rows(name):
    with (ROOT / name).open(newline='') as stream:
        return list(csv.DictReader(stream))


def check(condition, label):
    if not condition:
        raise ValueError(label)


def verify():
    manifest = read('provenance.json')
    count = 0
    for tag, files in manifest['campaigns'].items():
        for name, digest in files.items():
            if name == 'source_manifest_sha256':
                continue
            check(Path(name).name == name, 'unexpected file path')
            check(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, name)
            count += 1
        if tag == 'discovery':
            check(read('discovery-checks.json')['status'] == 'pass', tag)
            continue
        t = read(tag + '-terminal.json')
        expected = set(read(tag + '-queue.json'))
        if tag == 'depth':
            expected.add('http')
            check(read('depth-validation.json')['validation_exit'] == 0, 'offline audit')
        check(expected and t['results'] == dict.fromkeys(expected, 'pass'), tag)
        check(t['exit'] == {'paired': 1, 'depth': 2}.get(tag, 0), tag)
        check(t['restoration'] == ('held' if tag == 'paired' else 'restored'), tag)
    h = read('depth-http.json')
    check(h['status'] == 'pass' and h['overlap'] == [2, 2, 2], 'HTTP overlap')
    check(len(h['requests']) == 9 and sum(x['cancel'] for x in h['requests']) == 1, 'HTTP count')
    check(all(x['correct'] and not x['foreign'] for x in h['requests']), 'labels')
    depth = rows('depth-comparison.csv')
    check(len(depth) == 16 and all(x['recall'] == 'True' for x in depth), 'recall')
    pool = rows('pool-trials.csv')
    check(len(pool) == 30 and all(x['match'] == 'True' for x in pool), 'pool')
    placements = rows('portability-comparison.csv')
    check(len(placements) == 10 and all(float(x['delta_MiB']) == 0 for x in placements), 'memory')
    print(f'{count} files verified against {manifest["revision"]}. Seven GPU campaigns and one discovery screen.')


if __name__ == '__main__':
    verify()
