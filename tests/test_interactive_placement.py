"""Offline checks only. No rig, SSH session or model server is needed."""
from pathlib import Path
from types import SimpleNamespace
import json
import sys
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/integration'))
sys.path.insert(0, str(ROOT / 'scripts/active'))
import interactive_placement as trial
import placement_evidence as evidence


def test_recorded_five_words_are_reproducible():
    src = ROOT / 'results/runtime_experiments/interactive_placement_20261217/placement.json'
    data = json.loads(src.read_bytes())
    words = ['ORANGE', 'SAPPHIRE', 'PINE', 'MARBLE', 'QUARTZ']
    for layout in data['layouts']:
        assert len(layout['samples']) == len(words)
        for sample, word in zip(layout['samples'], words):
            assert sample['input_sha256'] == trial.digest(trial.canonical(trial.body(word)))
            assert sample['output_sha256'] == trial.digest(word)
            assert sample['quality'] is True and sample['cleanup'] is True


def test_remote_argv_and_payload():
    value = {"tag": "hello' \n # with space"}
    with patch.object(trial.subprocess, 'check_output', return_value=b'{}') as call:
        trial.on_rig('gpu-test', value)
        source = call.call_args.kwargs['input']
        compile(source, 'probe', 'exec')
        assert b'def run(args)' not in source
        assert call.call_args.args[0][-3:] == ['gpu-test', 'python3', '-']
    with pytest.raises(RuntimeError):
        trial.on_rig('-oProxyCommand=invalid', {})


@pytest.mark.parametrize('fault', [None, 'timeout', 'missing_cleanup', 'changed_pin'])
@pytest.mark.parametrize('profile', ['interactive', 'tools_thinking'])
def test_owner_cleanup_and_export(tmp_path, fault, profile):
    config = dict(gguf_path='/test/m.gguf', runtime=dict(parallel=1, ctx_size=16384, batch_size=64))
    registry = dict(runtime_image='runtime', models={'m': {'status': 'active'}})
    lib = dict(schema='gpu-rig-model-library/2', registry=registry,
               resolved_profiles={'m': {profile: config}})
    lib['source_sha256'] = trial.digest(trial.canonical(lib))
    library = tmp_path / 'model_library_export.json'
    library.write_text(json.dumps(lib))
    args = SimpleNamespace(model='m', profile=profile, comparison_id='test', control_json='["fixture"]',
                           rig_host='test', gpus=[0, 3], ctx=None, library=library,
                           output=tmp_path/'results/runtime_experiments/test')
    owners, cancelled = [], []
    scan = dict(generation='sha256:'+'0'*64, cards=[
        dict(index=i, identity_stable=True, device_uid=f'nvidia:GPU-test-{i}',
             runtime_backends=['cuda']) for i in args.gpus])

    def rig(host, spec):
        if not spec:
            return dict(scan, generation='other') if fault == 'changed_pin' and owners else scan
        if fault == 'timeout':
            raise TimeoutError('simulated failure')
        return [dict(input_sha256=trial.digest(k), output_sha256=trial.digest(k),
                     elapsed_ms=10, quality=True) for k in ['a', 'b', 'c']]

    def cli(argv, **kwargs):
        if argv[1] == 'load-model':
            assert argv[argv.index('--profile')+1] == profile
            owners.append(argv[argv.index('--owner')+1])
            return json.dumps(dict(state='ready', lease='L', profile='p', port=11000,
                                   model='m', ctx=16384, gpus=[int(argv[4])],
                                   estimate=dict(registry_profile=profile, parallel=1, ubatch=64,
                                                 source_sha256=lib['source_sha256'])))
        if argv[1] == 'cancel-owner':
            cancelled.append(argv[2])
            return json.dumps(dict(errors=[], leases_released=['L']))
        assert argv[1] == 'status'
        return json.dumps(dict(profiles={}, leases=[dict(lease_id='L')] if fault == 'missing_cleanup' else []))

    with patch.object(trial, 'on_rig', side_effect=rig), patch.object(
            trial.subprocess, 'check_output', side_effect=cli):
        if fault:
            with pytest.raises((RuntimeError, TimeoutError)):
                trial.run(args)
            assert not (args.output / 'placement.json').exists()
        else:
            trial.run(args)
            (args.output / 'README.md').write_text('fixture')
            rows = evidence.qualify(tmp_path, 'results/runtime_experiments/test/placement.json',
                                    registry, lib['resolved_profiles'])
            assert len(rows) == 2 and all(r['device_uids'][0].startswith('sha256:') for r in rows)
            assert len(set(owners)) == 2
        assert owners and owners == cancelled
