import json
from pathlib import Path
import sys
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/active'))
from cohort_matrix import coverage, manifest, TARGET
from import_quality import merge


def test_quality_speed_and_task_are_separate():
    item=dict(model='qwen4:35b-a3b', status='active',
              scores={k:dict(n=n,run_class='validated') for k,n in TARGET.items()})
    item['scores']['mmlu-pro']['run_class']='smoke'
    item['runtime_metrics']=[dict(workload='task',decode_tps=999),
        dict(workload='window-64k-fixed',context=65536,slots=1,samples=2,decode_tps=80)]
    row=dict(model=item['model'],status='qualified',task='repository_review',
             score=0,comparison_group='harness_26930d3_64k_24')
    item['qualification']=q=coverage(item,[row])
    assert q['grounded_of_24']=={'harness_26930d3_64k_24':0}
    assert q['best_measured_64k']['decode_tps']==80
    assert q['slots']=={'65536':None,'131072':None}
    assert q['quality_gaps']==['mmlu-pro']
    block,=manifest([item],[3,4])['blocks']
    assert block['gpus']==[3,4] and 'runtime_group' not in block
    assert block['suite_args']==['--tasks','mmlu_pro']
    item['status']='archived'
    assert not manifest([item],[3,4])['blocks']
    with pytest.raises(ValueError):
        manifest([item],[3,3])


def test_import_idempotent_and_rejects_conflicts(tmp_path):
    path=tmp_path/'ledger'
    path.touch()
    row=json.loads((ROOT/'results/model_benchmark_records.jsonl').read_text().splitlines()[-1])
    assert merge(path,[row,row])==1
    assert merge(path,[row])==0
    old=path.read_bytes()
    with pytest.raises(ValueError):
        merge(path,[dict(row,run_id='new'),dict(row,score=1-row['score'])])
    assert path.read_bytes()==old
