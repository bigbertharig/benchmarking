"""Recover the pre-portable Qwen4 campaign from its frozen suite outputs."""
import json
import sys
import subprocess
from pathlib import Path
from hashlib import sha256

root = Path(__file__).resolve().parents[3]
scripts = root / 'scripts/active'
sys.path.insert(0, str(scripts))
from import_quality import merge, KEY_TESTS

logs = Path(sys.argv[1])
run = 'qwen4-35b-phase9a-full-v2-20261204'
state = json.loads((logs/'campaigns/history/qwen4_35b_phase9a_full_20261204'/run/'campaign_state.json').read_text())
if state['status'] != 'completed' or state['run_id'] != run:
    raise ValueError('campaign mismatch')
rows = []
for task in ('gsm8k','bbh','drop','ifeval','mmlu_pro','humaneval','mbpp'):
    code = task in ('humaneval','mbpp')
    suite = 'bench-code' if code else 'bench-reasoning'
    block = 'm1_t3_bench_code' if code else ('m1_t2_bench_reasoning' if task=='mmlu_pro' else 'm1_t1_bench_reasoning')
    receipt = state['blocks'][block]
    identity = receipt['runtime_identity']
    if receipt['exit_code'] != 0 or identity['observed'] != 'Qwen4-35B-A3B-Q4_K_M.gguf':
        raise ValueError('wrong model or incomplete block')
    directory = logs/suite/'history'/f'{suite}_qwen4_35b-a3b_campaign_{block}_{run}'
    status = json.loads((directory/'status.json').read_text())
    if status['model'] != 'qwen4:35b-a3b' or status['tasks'][task]['state'] != ('evaluated' if code else 'completed'):
        raise ValueError('suite mismatch')
    folder = directory/task
    if code:
        source, = folder.glob('*eval_results.json')
        grades = json.loads(source.read_text())['eval']
        n = len(grades)
        if n != {'humaneval':164,'mbpp':378}[task] or any(len(g)!=1 or g[0]['task_id']!=k for k,g in grades.items()):
            raise ValueError('incomplete EvalPlus output')
        score = sum(g[0]['base_status']==g[0]['plus_status']=='pass' for g in grades.values())/n
        test, metric, unreadable, compat = task+'_plus','pass@1',0,'unknown'
    else:
        lines = subprocess.check_output([sys.executable,scripts/'extract_reasoning_results.py',task,folder],text=True)
        fields, = [line.split('\t') for line in lines.splitlines() if line.split('\t')[0] in dict(KEY_TESTS).values()]
        test,score,metric,_,_,compat,unreadable,n = fields[:8]
    digest = sha256()
    for path in sorted(folder.rglob('*.json*')):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    method = 'evalplus-base-and-plus' if code else 'reasoning-extract-v5'
    rows.append(dict(schema_version=3,run_id=run+'-'+task,model=status['model'],run_at=receipt['ended_at'],
        test_id=test,metric=metric,score=float(score),score_pct=float(score)*100,status='success',
        run_class='full' if code else 'validated',sample_count=int(n),harness=suite,suite=directory.name,
        format_compatibility=compat,extractor_failure_count=int(unreadable),
        methodology=dict(id=method,version='1',comparison_group='recovered-'+method),
        runtime=dict(config_id=method,config={k:identity[k] for k in ('observed','gpus','ctx','image','profile')}),
        source_sha256=digest.hexdigest()))
print('Added',merge(root/'results/model_benchmark_records.jsonl',rows))
