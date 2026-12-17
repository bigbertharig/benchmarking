#!/usr/bin/env python3
"""Time identical warm requests on managed single-card CUDA placements.

The local command must implement rigctl's load-model, cancel-owner and status
operations. --rig-host is a configured SSH alias or 'local' for the GPU host.
Only request hashes, output hashes, timing and hashed device IDs enter the receipt.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.request
import uuid


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'))


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def body(label):
    return dict(messages=[
        dict(role='system', content='You are a strict worker assistant. Follow instructions exactly and keep output minimal.'),
        dict(role='user', content='Return exactly this single uppercase word without punctuation: ' + label)],
        temperature=0, top_p=1, max_tokens=32, cache_prompt=False, seed=42)


def probe(spec):
    """Run on the rig. Verify a managed lease and the actual serving container."""
    obs = json.loads(subprocess.check_output(['rig', 'observe'], timeout=30))
    scan = obs['gpu_scan']
    require(scan['ok'] is True, 'invalid rig inventory')
    if not spec:
        return scan
    require(scan['generation'] == spec['generation'], 'inventory changed during trial')
    gpu, lease, port = spec['gpu'], spec['lease'], spec['port']
    require(any(item['lease_id'] == lease and item['gpu_ids'] == [gpu]
                for item in obs['leases']), 'missing trial lease')
    profile = obs['profiles'][spec['profile']]
    require(profile['state'] == 'ready' and profile['lease'] == lease
            and profile['port'] == port and profile['gpus'] == [gpu], 'foreign runtime')
    image = subprocess.check_output(
        ['docker', 'inspect', '--format', '{{.Config.Image}}', profile['container']],
        text=True, timeout=15).strip()
    require(image == spec['image'], 'unexpected image')
    base = 'http://127.0.0.1:' + str(port)
    with urllib.request.urlopen(base + '/v1/models', timeout=10) as response:
        model = json.load(response)['data'][0]['id']
    require(Path(model).name == spec['gguf'], 'unexpected GGUF')
    samples = []
    for label in ['WARM', 'ORANGE', 'SAPPHIRE', 'PINE', 'MARBLE', 'QUARTZ']:
        payload = body(label)
        request = urllib.request.Request(base + '/v1/chat/completions',
                                         json.dumps(dict(payload, model=model)).encode(),
                                         {'Content-Type': 'application/json'})
        start = time.perf_counter()
        with urllib.request.urlopen(request, timeout=30) as response:
            answer = json.load(response)
        elapsed = (time.perf_counter() - start) * 1000
        choice = answer['choices'][0]
        text = choice['message']['content'].strip()
        if label != 'WARM':
            samples.append(dict(input_sha256=digest(canonical(payload)), output_sha256=digest(text),
                                elapsed_ms=round(elapsed, 3),
                                quality=text == label and choice['finish_reason'] == 'stop'))
    return samples


def on_rig(host, spec):
    if host == 'local':
        return probe(spec)
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.@-]*', host), 'invalid SSH alias')
    # SSH receives a fixed argv. JSON data stays off the remote shell command line.
    code = Path(__file__).read_text().split('\n# END RIG PROBE\n', 1)[0]
    script = code + '\nprint(json.dumps(probe(json.loads(' + repr(canonical(spec)) + '))))\n'
    return json.loads(subprocess.check_output(
        ['ssh', '-o', 'BatchMode=yes', host, 'python3', '-'], input=script.encode(), timeout=260))


# END RIG PROBE

def run(args):
    command = json.loads(args.control_json)
    require(isinstance(command, list) and command and all(
        isinstance(v, str) and v and '\x00' not in v for v in command), 'expected command argv')
    require(len(set(args.gpus)) == len(args.gpus) >= 2 and min(args.gpus) >= 0,
            'provide at least two distinct GPU IDs')
    require(re.fullmatch(r'[A-Za-z0-9_.-]{1,128}', args.comparison_id), 'invalid comparison ID')
    snapshot = json.loads(args.library.read_bytes())
    require(snapshot['schema'] == 'gpu-rig-model-library/2' and snapshot['source_sha256'] ==
            digest(canonical({k: v for k, v in snapshot.items() if k != 'source_sha256'})),
            'unverified model library')
    config = snapshot['resolved_profiles'][args.model][args.profile]
    runtime = config['runtime']
    ctx = args.ctx if args.ctx is not None else runtime['ctx_size']
    require(ctx > 0 and runtime.get('parallel', 1) == 1, 'requires a single interactive slot')
    scan = on_rig(args.rig_host, {})
    pins = {card['index']: card for card in scan['cards']}
    for gpu in args.gpus:
        pin = pins[gpu]
        require(pin['identity_stable'] is True and pin['device_uid']
                and 'cuda' in pin['runtime_backends'], 'unverified CUDA device')
    args.output.mkdir(parents=True, exist_ok=False)
    receipt = dict(schema='placement-trials/1', model=args.model, profile=args.profile,
                   workload='interactive', comparison_id=args.comparison_id,
                   gguf=Path(config['gguf_path']).name, profile_sha256=digest(canonical(config)),
                   runtime_image=snapshot['registry']['runtime_image'],
                   inventory_generation=scan['generation'], ctx=ctx,
                   ubatch=min(runtime.get('batch_size', 64), 512), parallel=1, layouts=[])

    def cli(*parts):
        return json.loads(subprocess.check_output([*command, *parts], timeout=240))

    for gpu in args.gpus:
        owner = 'matched-' + uuid.uuid4().hex
        print(f'GPU {gpu}, trial owner {owner}', flush=True)
        try:
            result = cli('load-model', args.model, '--gpus', str(gpu), '--use', 'chat',
                         '--profile', args.profile, '--ctx', str(ctx), '--owner', owner, '--json')
            fit = result['estimate']
            require(result['state'] == 'ready' and result['gpus'] == [gpu]
                    and result['ctx'] == ctx and result['model'] == args.model
                    and result.get('tensor_split') is None and fit.get('placement', 'gpu') == 'gpu'
                    and fit['registry_profile'] == args.profile and fit['parallel'] == 1 and fit['ubatch'] == receipt['ubatch']
                    and fit['source_sha256'] == snapshot['source_sha256'], 'unexpected load')
            rows = on_rig(args.rig_host, dict(
                gpu=gpu, generation=scan['generation'], lease=result['lease'], port=result['port'],
                gguf=receipt['gguf'], image=receipt['runtime_image'], profile=result['profile']))
        finally:
            released = cli('cancel-owner', owner, '--reason', 'Matched interactive placement trial complete')
            require(not released['errors'], 'owner cancellation failed: ' + owner)
        post = cli('status', '--fresh', '--json')
        require(result['lease'] in released['leases_released'] and result['profile'] not in post['profiles']
                and not any(row['lease_id'] == result['lease'] for row in post['leases'])
                and on_rig(args.rig_host, {})['generation'] == scan['generation'],
                'release or inventory check failed: ' + owner)
        for row in rows:
            row['cleanup'] = True
        receipt['layouts'].append(dict(backend='cuda', tensor_split=None, samples=rows,
                                       device_uids=['sha256:' + digest(pins[gpu]['device_uid'])]))
        tmp = args.output / '.placement.tmp'
        tmp.write_text(json.dumps(receipt, indent=2) + '\n')
        tmp.replace(args.output / 'placement.json')
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--control-json', required=True, help='JSON array with rigctl-compatible command')
    parser.add_argument('--rig-host', required=True, help='SSH alias or local')
    parser.add_argument('--library', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='New experiment directory')
    parser.add_argument('--model', required=True)
    parser.add_argument('--profile', default='interactive', help='registered single-slot profile')
    parser.add_argument('--comparison-id', required=True)
    parser.add_argument('--ctx', type=int)
    parser.add_argument('--gpus', nargs='+', required=True, type=int)
    receipt = run(parser.parse_args())
    if not all(s['quality'] for layout in receipt['layouts'] for s in layout['samples']):
        sys.exit('Quality failed. See placement.json for diagnostic results.')


if __name__ == '__main__':
    main()
