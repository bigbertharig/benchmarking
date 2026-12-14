"""Rebuild the reviewed CPU table from private local events and worker logs."""
import csv
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root / 'tools/opt07/pipeline'))
from summarize_tp import events, summarize

cases = {
    'seq4': '4', 'pair4': '4', 'four4': '4', 'four4replay': '4', 'safe4': '4', 'threads21':'4', 'threads22':'4', 'threads44':'4', 'ram4':'4',
    'seq8': '8', 'pair8': '8', 'four8': '8', 'four8replay': '8', 'four8cool': '8', 'safe8':'8',
    'seq14': '14', 'mixed14': '14', 'sixdisk':'14',
}


def collect(folder):
    old = folder.parent / '20261213-wide-ratio'
    binary = None
    for name, size in cases.items():
        directory = folder / name
        baseline = old / ('cpu8-disk' if size == '8' else 'cpu'+size)
        result = summarize(directory, baseline)
        log = events(directory)
        start = log[0]
        binary = binary or start['sha']
        expected = tuple(map(int,name[-2:])) if name.startswith('threads') else ((4,4) if name=='ram4' else (2,4))
        if (binary != start['sha'] or start['cap']!=512 or (start['threads'], start['decode_threads']) != expected
                or not result['consistent'] or len(result['rates']) != 3):
            raise ValueError('Unexpected setup or inconsistent replies in '+name)
        gpu = json.loads((old / ('q'+size+'-tokens.json')).read_text())
        answers = [r['ids'] for r in log if r['event']=='reply' and 'decode_s' in r]
        if name=='sixdisk':
            if not any(r['event']=='chat_check' and r.get('passed') for r in log):
                raise ValueError('Missing correct follow-up')
        peer = result['peer_s_per_token']
        yield dict(run=name, model_B=size, prompt_threads=start['threads'], decode_threads=start['decode_threads'],
                   shared=start.get('shared',False), ram=start.get('ram',False), roster='/'.join(h.split('-')[1] for h in start['hosts']), ceiling_MHz=start['mhz'],
                   mode='replay' if result['replay'] else 'greedy',
                   setup_s=result['setup_s'], **{'first_token_s'+str(i):t for i,t in enumerate(result['ttft_s'],1)},
                   **{'tps'+str(i):t for i,t in enumerate(result['rates'],1)},
                   median_tps=result['median'], peak_C=result['peak'], pauses=result['pauses'],
                   min_available_MiB=result['min_mib'], peer_s_per_token=peer,
                   cpu_matches=result['matched'], gpu_matches=sum(a==gpu for a in answers),
                   max_winning_score_delta=result['max_logit_delta'], binary_sha256=binary)


if __name__=='__main__':
    rows = list(collect(Path(sys.argv[1])))
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
