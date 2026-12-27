#!/usr/bin/env python3
"""Portable runtime/profile/power campaigns over Orchestration's public lifecycle CLI."""
import argparse
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from uuid import uuid4

SCHEMA = 'rig-lifecycle/1'


def runtime_request(command, operation, controller, **fields):
    request_id = fields.pop('request_id', None) or uuid4().hex
    request = dict(schema=SCHEMA, request_id=request_id, operation=operation, controller=controller, **fields)
    result = subprocess.run([*command, 'api', '--request', json.dumps(request)], capture_output=True, text=True, timeout=1200)
    try: receipt = json.loads(result.stdout)
    except ValueError: raise RuntimeError('runtime returned no valid JSON receipt')
    if receipt.get('schema') != SCHEMA or receipt.get('operation') != operation or not receipt.get('ok') or result.returncode:
        raise RuntimeError('runtime refused operation: ' + json.dumps(receipt))
    return receipt


def sample_batch(sample, repeat, workers, save):
    """At most one in-flight request per worker. Persist finished requests promptly."""
    indices = iter(range(repeat))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = {pool.submit(sample, next(indices)) for _ in range(min(repeat, workers))}
        while pending:
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                save(future.result())
            for _ in done:
                index = next(indices, None)
                if index is not None:
                    pending.add(pool.submit(sample, index))


def validate(config):
    if config.get('schema') != 'benchmark-runtime-campaign/1':
        raise ValueError('unsupported campaign schema')
    command = config.get('runtime_command', ['rig'])
    if not isinstance(command, list) or not command or not all(isinstance(v,str) and v for v in command):
        raise ValueError('runtime_command must be an argv array')
    controller = config['controller']
    cases = config.get('cases')
    if not isinstance(cases,list) or not cases:
        raise ValueError('cases are required')
    seen = {}
    if not isinstance(controller, str) or not controller.strip():
        raise ValueError("missing controller")
    for case in cases:
        if not isinstance(case, dict) or any(not isinstance(case.get(key), str) or not case[key].strip()
                                             for key in ('id', 'profile_id', 'prompt', 'endpoint')):
            raise ValueError('missing case identity, profile, prompt or endpoint')
        if case['id'] in seen:
            raise ValueError('duplicate case ID')
        if 'baseline' in case:
            baseline = seen.get(case['baseline'])
            if baseline is None:
                raise ValueError('baseline must be an earlier case')
            for field, default in [('prompt', None), ('generation', {}), ('max_tokens', 256),
                                   ('workers', 1), ('repeats', 3)]:
                if baseline.get(field, default) != case.get(field, default):
                    raise ValueError('matched workload differs: ' + field)
        seen[case['id']] = case
        if not isinstance(case.get('spec'), dict) or not isinstance(case['spec'].get('model'), str) or not case['spec']['model']:
            raise ValueError('missing model')
        cards = case.get('gpu_ids')
        if (not isinstance(cards, list) or not cards or any(type(v) is not int or v < 0 for v in cards)
                or len(set(cards)) != len(cards)):
            raise ValueError('invalid GPU selection')
        if 'power_watts' in case and (len(cards) != 1 or type(case['power_watts']) is not int or case['power_watts'] <= 0):
            raise ValueError('power case needs one GPU and positive watts')
        for key, default, maximum in [('workers', 1, 64), ('repeats', 3, 10000), ('max_tokens', 256, 2**31-1)]:
            value = case.get(key, default)
            if type(value) is not int or not 1 <= value <= maximum:
                raise ValueError('invalid case ' + key)
        endpoint = urlsplit(case.get('endpoint', ''))
        if endpoint.scheme not in ('http', 'https') or not endpoint.hostname or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment:
            raise ValueError('case endpoint must be HTTP(S) without embedded credentials or query')
        settings = case.get('generation', {})
        if not isinstance(settings, dict) or set(settings) - {'temperature','top_p','top_k','min_p','presence_penalty','frequency_penalty','repeat_penalty','seed'}:
            raise ValueError('case generation contains unsupported settings')
    json.dumps(config, allow_nan=False)
    return command, controller, cases


def runtime_owner(directory):
    from importlib import import_module
    active = str(Path(__file__).resolve().parents[1] / "active")
    if active not in sys.path:
        sys.path.insert(0, active)
    return import_module("benchmark_file_lock").BenchmarkFileLock(directory / ".runtime.lock", timeout=0)


def run(config, output, *, control=runtime_request):
    plan = validate(config)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    with runtime_owner(output):
        return execute(config, output, plan, control)


def execute(config, output, plan, control):
    command, controller, cases = plan
    receipt = {'schema': 'benchmark-runtime-campaign-receipt/1', 'state': 'running',
               'started_at': datetime.now(timezone.utc).isoformat(), 'config': config,
               'config_sha256': hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest(), 'cases': [], 'requests': []}
    def persist():
        receipt['last_progress_at'] = datetime.now(timezone.utc).isoformat()
        temp = output / 'receipt.tmp'; temp.write_text(json.dumps(receipt,indent=2)+'\n')
        os.replace(temp, output/'receipt.json')
    def op(operation, **fields):
        request_id = fields.pop('request_id', None) or uuid4().hex
        row = {'request_id': request_id, 'operation': operation, 'fields': fields, 'state': 'dispatching'}
        receipt['requests'].append(row); persist()
        try:
            result = control(command,operation,controller,request_id=request_id,**fields)
        except BaseException as exc:
            row.update(state='unresolved', error=str(exc)); persist()
            raise
        row.update(state='completed', receipt=result); persist()
        return result
    persist()
    try:
        op('controller.claim')
        for case in cases:
            pid = case['profile_id']
            repeat = case.get('repeats',3); workers = case.get('workers',1)
            row = {'id':case['id'], 'baseline':case.get('baseline'),
                   'prompt_sha256':hashlib.sha256(case['prompt'].encode()).hexdigest(),
                   'request_start':len(receipt['requests']), 'samples':[], 'telemetry':None, 'telemetry_status':'not_collected', 'operations':[]}
            receipt['cases'].append(row); persist()
            row['operations'].append(op('profile.register',profile_id=pid,spec=case['spec']))
            loaded = False; power_id = None
            try:
                row['operations'].append(op('load',profile_id=pid,gpu_ids=case['gpu_ids']))
                loaded = True
                if 'power_watts' in case:
                    power_id = uuid4().hex
                    changed = op('power.set',request_id=power_id,gpu_id=case['gpu_ids'][0],watts=case['power_watts'])
                    row['operations'].append(changed)
                def sample(index):
                    started = time.monotonic()
                    payload={'model':case['spec']['model'],'messages':[{'role':'user','content':case['prompt']}],
                             'max_tokens':case.get('max_tokens',256)}
                    payload.update(case.get('generation',{}))
                    headers={'Content-Type':'application/json'}
                    key=os.getenv(config.get('api_key_env','BENCHMARK_API_KEY'))
                    if key: headers['Authorization']='Bearer '+key
                    with urlopen(Request(case['endpoint'].rstrip('/')+'/chat/completions',data=json.dumps(payload).encode(),headers=headers),timeout=600) as response:
                        packet=json.load(response)
                    if not isinstance(packet, dict) or packet.get('error') or not packet.get('choices'):
                        raise ValueError('provider returned no usable completion')
                    return {'index':index,'duration_seconds':time.monotonic()-started,'usage':packet.get('usage'),
                            'timings':packet.get('timings'),'served_model':packet.get('model'),'provider_request_id':packet.get('id')}
                def save_sample(result):
                    row['samples'].append(result)
                    persist()
                sample_batch(sample, repeat, workers, save_sample)
                row['samples'].sort(key=lambda item: item['index'])
            finally:
                try:
                    if power_id: row['operations'].append(op('power.restore',power_session_id=power_id))
                finally:
                    if loaded: row['operations'].append(op('stop',profile_id=pid))
                persist()
            if case.get('baseline'):
                reference = next(r for r in receipt['cases'] if r['id'] == case['baseline'])
                def depths(trial):
                    return [(s.get('usage') or {}).get('prompt_tokens') for s in trial['samples']]
                actual = depths(row)
                row['matched_depth'] = (all(type(n) is int and n > 0 for n in actual)
                                        and actual == depths(reference))
            row['state']='complete'
            persist()
        receipt['review'] = any(r.get('matched_depth') is False for r in receipt['cases'])
        receipt['state']='complete'
    except BaseException as exc:
        receipt['state']='failed'; receipt['error']=str(exc)
        raise
    finally:
        receipt['finished_at']=datetime.now(timezone.utc).isoformat(); persist()
    return receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',required=True,type=Path)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--check', action='store_true', help='validate all cases without contacting the rig')
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    if args.check:
        _, _, cases = validate(config)
        print(json.dumps({'cases':len(cases), 'samples':sum(c.get('repeats',3) for c in cases)}))
        return
    if args.out is None:
        parser.error('--out is required for execution')
    receipt = run(config, args.out)
    print(json.dumps(dict(status="review" if receipt["review"] else "complete",
                          cases=len(receipt["cases"]),
                          samples=sum(len(r["samples"]) for r in receipt["cases"]))))
    return 2 if receipt["review"] else 0

if __name__=='__main__':
    raise SystemExit(main())
