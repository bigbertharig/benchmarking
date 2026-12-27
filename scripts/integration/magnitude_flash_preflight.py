#!/usr/bin/env python3
"""Run a pinned Magnitude admission and inference probe under a rig lease."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import time


IMAGE = 'magnitudedev/magnitude@sha256:18230dabe2d48a85607a5927b841c2a6f3319629cfd9a5a7c0114454c5f02638'
STATE_DIR = Path('/data/bench-staging/magnitude-18230dab-gpu0-state')
GPU = 'GPU-409c0fe8-38ef-14ad-dbc6-a0437261e9cb'
REMOTE_LIMIT = 2700
LEASE_TTL = 3000


@dataclass(frozen=True)
class Probe:
    model: str
    folder: str
    files: tuple[tuple[str, int], ...]
    context: int
    retrieval: tuple[tuple[int, int], ...]
    host_floor_gib: int
    ram_cap_gib: int
    startup_timeout: int = 600
    prefix_target: int = 10000


FLASH_FILES = (
    ('Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00001-of-00002.gguf', 37623740192),
    ('Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00002-of-00002.gguf', 28800138432),
)
PROBES = {
    'control': Probe('gemma-4:e2b', 'gemma-4-e2b', (('gemma-4-e2b-it-Q8_0.gguf', 4967490208),),
                     8192, ((4096, 3500),), 27, 23),
    'flash-8k': Probe('qwen3.8-flash-next:q2_0', 'qwen3.8-flash-next-q2_0', FLASH_FILES,
                      8192, ((4096, 3500),), 27, 23),
    'flash-64k': Probe('qwen3.8-flash-next:q2_0', 'qwen3.8-flash-next-q2_0', FLASH_FILES,
                       65536, ((16000, 14000), (48000, 45000)), 27, 23, startup_timeout=1500),
    'qwen38-64k': Probe('qwen3.8:27b', 'qwen3.8-27b',
                        (('Qwen3.8-27B-UD-Q4_K_M.gguf', 16464440224),),
                        65536, ((16000, 14000), (48000, 45000)), 27, 23, startup_timeout=1500),
    'flash-shared-prefix': Probe('qwen3.8-flash-next:q2_0', 'qwen3.8-flash-next-q2_0', FLASH_FILES,
                                16384, (), 27, 23, startup_timeout=1500),
    'qwen4-shared-prefix': Probe('qwen4:35b-a3b', 'qwen4-35b-a3b',
                                (('Qwen4-35B-A3B-Q4_K_M.gguf', 36007915136),),
                                16384, (), 27, 23, startup_timeout=1500),
}


class MagnitudeHTTPError(RuntimeError):
    def __init__(self, status, code, shortage=None):
        self.status = status
        self.code = code
        suffix = f' ({code})' if isinstance(code, str) and re.fullmatch(r'[a-z][a-z_]{0,63}', code) else ''
        self.shortage = shortage
        super().__init__(f'Magnitude HTTP {status}{suffix}')


def stream_refusal(data, event):
    error = event.get('error') or {}
    if error.get('code'):
        return completion_error(data, 200)
    error_type = error.get('type')
    if not isinstance(error_type, str) or not re.fullmatch(r'[a-z_]{1,48}', error_type):
        error_type = 'unknown_error'
    message = str(error.get('message') or '').lower()
    if any(term in message for term in ('out of memory', 'oom-kill', 'cuda_error_out_of_memory')):
        return RuntimeError(f'engine stream refused ({error_type}, out of memory)')
    if any(term in message for term in ('engine died', 'engine exited', 'engine is unavailable')):
        return RuntimeError(f'engine stream refused ({error_type}, engine unavailable)')
    return RuntimeError(f'engine stream refused ({error_type})')


def decode_completion(payload):
    body, _, status = payload.rpartition('\n')
    if not re.fullmatch(r'[1-5]\d\d', status):
        raise RuntimeError('Magnitude did not return a valid HTTP status')
    if status == '200':
        return json.loads(body)
    raise completion_error(body, int(status))


def completion_error(body, status):
    try:
        error = json.loads(body).get('error', {})
        code = error.get('code') if isinstance(error, dict) else None
        message = error.get('message', '') if isinstance(error, dict) else ''
    except (ValueError, AttributeError):
        code = None
        message = ''
    shortage = None
    if code == 'memory_shortage' and isinstance(message, str):
        amount = r'\d+(?:\.\d+)? [KMGT]?i?B'
        match = re.search(rf'This model needs ({amount}) of (system memory|GPU memory \(VRAM\)|storage) '
                          rf'and ({amount}) is available\.', message)
        if match:
            required, domain, available = match.groups()
            shortage = {'domain': domain, 'required': required, 'available': available}
    return MagnitudeHTTPError(status, code, shortage)


def decode_startup_stream(payload, returncode, result, request_timeout):
    body, _, status = payload.rpartition('\n')
    if status != '200' and returncode == 0:
        return decode_completion(payload)
    content = []
    usage = None
    done = False
    for line in body.splitlines():
        if not line.startswith('data: '):
            continue
        data = line.removeprefix('data: ')
        if data == '[DONE]':
            done = True
            continue
        try:
            event = json.loads(data)
        except ValueError:
            if returncode == 28:
                break
            raise
        if 'error' in event:
            raise completion_error(data, 200)
        progress = event.get('progress') or {}
        if progress.get('phase') and progress['phase'] != result.get('last_startup_progress', {}).get('phase'):
            result['last_startup_progress'] = {}
        for field in ('phase', 'stage'):
            value = progress.get(field)
            if isinstance(value, str) and re.fullmatch(r'[a-z][a-z_]{0,47}', value):
                result.setdefault('last_startup_progress', {})[field] = value
                if field == 'stage':
                    stages = result.setdefault('startup_stages', [])
                    if value not in stages and len(stages) < 32:
                        stages.append(value)
        if type(progress.get('fraction')) in (float, int) and 0 <= progress['fraction'] <= 1:
            result.setdefault('last_startup_progress', {})['fraction'] = progress['fraction']
        for choice in event.get('choices', []):
            content.append(choice.get('delta', {}).get('content') or '')
        if event.get('usage'):
            usage = event['usage']
    if returncode == 28:
        raise RuntimeError(f'Magnitude startup request exceeded its {request_timeout}-second deadline')
    if returncode or not done or usage is None:
        raise RuntimeError('Magnitude startup stream ended without a complete answer and usage')
    return {'usage': usage, 'choices': [{'message': {'content': ''.join(content)}}]}


def first_completion(request, readiness_timeout=480):
    deadline = time.monotonic() + readiness_timeout
    while True:
        try:
            return request()
        except MagnitudeHTTPError as exc:
            # Magnitude can still be measuring the hardware or loading the
            # model after CUDA allocation. Other conflicts fail immediately.
            retryable = (exc.status, exc.code) in {
                (409, 'model_not_ready'), (409, 'prices_pending'), (503, 'prices_pending'),
                (200, 'model_not_ready'), (200, 'prices_pending'),
            }
            if not retryable or time.monotonic() + 5 >= deadline:
                raise
            time.sleep(5)


def command(*args, timeout=45, stdin=None, env=None):
    proc = subprocess.run(args, input=stdin, capture_output=True, text=True, timeout=timeout, env=env)
    if proc.returncode:
        # Container output can contain its generated API key. Keep only the stage.
        raise RuntimeError(f'{args[0]} {args[1]} exited {proc.returncode}')
    return proc.stdout


def wait_for(probe, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            value = probe()
        except RuntimeError:
            value = None
        if value:
            return value
        time.sleep(3)
    raise RuntimeError('timed out waiting for readiness')


def container_name(run_id):
    return f'bench-{run_id}'


def nvme_bytes():
    # Linux block statistics report sectors in 512-byte units.
    return int(Path('/sys/class/block/nvme0n1/stat').read_text().split()[2]) * 512


def request_payload(model, prompt, max_tokens, *, magnitude=False):
    request = {'model': model, 'temperature': 0, 'max_tokens': max_tokens,
               'messages': [{'role': 'user', 'content': prompt}]}
    if magnitude:
        request['reasoning_effort'] = 'none'
    else:
        request['chat_template_kwargs'] = {'enable_thinking': False}
    return request


def marker_prompt(filler, marker):
    return f'Reference code is {marker}.\n{filler}\nReturn only the reference code.'


DECODE_PROMPT = 'Write the integers from 1 through 128, in order, separated by spaces. Output only the integers.'
INDEPENDENT_WORDS = (' oak', ' pine', ' maple', ' cedar', ' birch', ' elm', ' willow', ' ash')
DEPTH_CURVE_TOKENS = (4000, 16000, 32000, 64000, 128000, 250000)


def workload(request, probe, result, start_phase, *, compare=False):
    result['retrieval'] = []
    for index, (repeats, minimum) in enumerate(probe.retrieval, start=1):
        label = f'retrieval at {minimum}+ prompt tokens'
        start_phase(label)
        marker = f'LANTERN-{921 + index}'
        item, answer = request(marker_prompt(' oak' * repeats, marker), 128, max(210, repeats // 80))
        item['correct'] = marker in answer
        result['retrieval'].append(item)
        if not item['correct'] or not minimum <= item['usage']['prompt_tokens'] <= probe.context:
            raise RuntimeError('answer omitted the marker or did not occupy the intended context')
    if compare:
        start_phase('bounded decode fixture')
        item, answer = request(DECODE_PROMPT, 512, 300)
        item['correct'] = [int(value) for value in re.findall(r'\d+', answer)] == list(range(1, 129))
        result['decode'] = item
        if not item['correct']:
            raise RuntimeError('decode fixture did not return the expected sequence')


def measured_response(response, started, disk_before):
    choice = response['choices'][0]
    finish = choice.get('finish_reason')
    return ({'seconds': round(time.monotonic() - started, 3), 'usage': response['usage'],
             'finish_reason': finish if finish in ('stop', 'length', 'content_filter', 'tool_calls') else None,
             'nvme_read_bytes': nvme_bytes() - disk_before},
            choice['message'].get('content') or '')


def timed_stream(args, request, timeout):
    """Observe visible output arrival on the client clock."""
    request = dict(request, stream=True, stream_options={'include_usage': True})
    started = time.monotonic()
    first = last = None
    finish = usage = None
    timings = None
    completed = False
    content = []
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True) as proc:
        assert proc.stdin is not None and proc.stdout is not None
        try:
            proc.stdin.write(json.dumps(request))
            proc.stdin.close()
            for line in proc.stdout:
                if not line.startswith('data: '):
                    continue
                data = line[6:].strip()
                if data == '[DONE]':
                    completed = True
                    continue
                event = json.loads(data)
                if 'error' in event:
                    raise stream_refusal(data, event)
                if event.get('usage'):
                    usage = event['usage']
                if isinstance(event.get('timings'), dict):
                    timings = {key: value for key, value in event['timings'].items()
                               if key in {'prompt_n', 'prompt_ms', 'prompt_per_second', 'predicted_n',
                                          'predicted_ms', 'predicted_per_second'}
                               and type(value) in (int, float) and 0 <= value < float('inf')}
                for choice in event.get('choices', []):
                    finish = choice.get('finish_reason') or finish
                    delta = choice.get('delta', {}).get('content') or ''
                    if delta:
                        last = time.monotonic()
                        if first is None:
                            first = last
                        content.append(delta)
            code = proc.wait(timeout=10)
        except BaseException:
            proc.kill()
            raise
    if code or not completed or usage is None:
        raise RuntimeError(f'stream ended without completion and usage (curl {code}, limit {timeout}s)')
    metrics = {'seconds': round(time.monotonic() - started, 3), 'usage': usage, 'finish_reason': finish}
    if timings:
        metrics['engine_timings'] = timings
    if first is not None and last is not None:
        metrics.update(first_visible_seconds=round(first - started, 3), first_visible_at=first, last_visible_at=last)
    return metrics, ''.join(content)


def peak_visible_overlap(chats):
    events = []
    for chat_result in chats:
        start = chat_result.pop('first_visible_at', None)
        end = chat_result.pop('last_visible_at', None)
        if start is not None and end is not None and end > start:
            events.extend(((start, 1), (end, -1)))
    active = peak = 0
    for _, change in sorted(events):
        active += change
        peak = max(peak, active)
    return peak if events else None


def repository_prefix(width, target=10000):
    modules = []
    # The 135-module fixture measured 10,045 tokens with Flash Next. Keep
    # filename and function indices three digits as the fixture scales.
    for module in range(round(135 * target / 10000)):
        section, index = divmod(module, 900)
        if index == 0 and section:
            modules.append(f'# Repository section {section}\n')
        modules.append(f'# services/worker_{index:03d}.py\n'
                       f'def admit_worker_{index:03d}(queue, worker, logger):\n'
                       '    if worker.state != "ready" or not queue.pending:\n'
                       '        return None\n'
                       '    task = queue.claim(worker.name)\n'
                       '    logger.info("assigned %s to %s", task.name, worker.name)\n'
                       '    return task\n')
    return f'Repository snapshot for the {width}-chat trial. Use only the scope record at the end.\n\n' + '\n'.join(modules)


def shared_prefix_workload(request, widths, result, *, target=10000, context=16384, cache_off=False):
    minimum = 7000 if target == 10000 else target * 97 // 100
    maximum = min(context - 64, target * 103 // 100) if target != 10000 else context - 64
    timeout = max(450, target // 100)
    result['waves'] = []
    result['prefix_seeds'] = []
    for width in widths:
        prefix = repository_prefix(width, target)
        markers = [f'PRIVATE-{width}-{92037 + 163 * index}' for index in range(width)]

        def chat(marker):
            prompt = f'{prefix}\nScope record for this chat: {marker}\nReturn only this chat\'s scope record.'
            try:
                metrics, answer = request(prompt, 64, timeout)
                metrics.pop('nvme_read_bytes', None)  # The requests overlap on the same device.
                usage = metrics['usage']
                if cache_off and usage.get('prompt_tokens_details', {}).get('cached_tokens') != 0:
                    raise RuntimeError('engine did not confirm zero cached prompt tokens')
                occupied = minimum <= usage['prompt_tokens'] <= maximum
                return dict(metrics, correct=answer.strip() == marker and occupied, occupied_target=occupied,
                            marker_present=marker in answer, marker_occurrences=answer.count(marker),
                            foreign_marker=any(other in answer for other in markers if other != marker))
            except (RuntimeError, ValueError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
                return {'correct': False, 'error': str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__}

        # A seed session prepares the exact shared bytes without reusing any
        # of the scored chat markers.
        seed = f'SEED-{width}-91302'
        metrics, answer = request(f'{prefix}\nScope record for this chat: {seed}\nReturn only this chat\'s scope record.',
                                  64, timeout)
        # A completed seed pre-fills the prefix even if its generated answer
        # fails the marker check. Keep that failure visible and score the
        # distinct concurrent requests independently.
        result['prefix_seeds'].append(dict(metrics, width=width, correct=answer.strip() == seed,
                                           marker_present=seed in answer))
        peak_visible_overlap(result['prefix_seeds'][-1:])
        if not minimum <= metrics['usage']['prompt_tokens'] <= maximum:
            raise RuntimeError(f'{width}-chat prefix warmup missed the occupied token range {minimum}–{maximum}')
        for wave in ('shared_prefix', 'repeat'):
            if wave == 'repeat':
                markers = [f'PRIVATE-{width}-{33017 + 179 * index}' for index in range(width)]
            disk_before = nvme_bytes()
            started = time.monotonic()
            with ThreadPoolExecutor(width) as pool:
                chats = list(pool.map(chat, markers))
            seconds = time.monotonic() - started
            complete = sum(chat_result['correct'] and not chat_result.get('foreign_marker') for chat_result in chats)
            tokens = sum(item.get('usage', {}).get('completion_tokens', 0) for item in chats)
            result['waves'].append({'width': width, 'wave': wave, 'passed': complete,
                                    'prefix_sha256': hashlib.sha256(prefix.encode()).hexdigest(),
                                    'wall_seconds': round(seconds, 3), 'completed_chats_per_second': complete / seconds,
                                    'aggregate_output_tok_s': tokens / seconds,
                                    'peak_visible_stream_overlap': peak_visible_overlap(chats),
                                    'slowest_request_seconds': max((item['seconds'] for item in chats if 'seconds' in item),
                                                                   default=None),
                                    'nvme_read_bytes': nvme_bytes() - disk_before, 'chats': chats})


def independent_prompt(index, repetitions, *, filler=None):
    word = INDEPENDENT_WORDS[index] if filler is None else filler
    early = f'ALPHA-{84183 + index * 193}'
    late = f'OMEGA-{25963 + index * 181}'
    first, middle = repetitions // 10, repetitions * 8 // 10
    prompt = (f'Private history for channel {index + 1}. Remember its two records.\n'
              + word * first + f'\nEarly record: {early}\n' + word * middle
              + f'\nLate record: {late}\n' + word * (repetitions - first - middle)
              + '\nReturn the early record and then the late record, separated by one space. Output only those records.')
    return prompt, f'{early} {late}'


def fit_chat_prompt(make_prompt, count_prompt, target, context, output_limit):
    """Fit the complete rendered prompt before spending inference time on it."""
    if target <= 0 or target + output_limit > context:
        raise ValueError('requested prompt and output do not fit the configured context')
    repetitions = target
    previous = None
    for _ in range(4):
        prompt, expected_answer = make_prompt(repetitions)
        tokens = count_prompt(prompt, output_limit)
        if type(tokens) is not int or tokens <= 0:
            raise RuntimeError('tokenizer returned an invalid chat token count')
        if abs(tokens - target) <= 16 and tokens + output_limit <= context:
            return prompt, expected_answer, tokens
        slope = tokens / repetitions
        if previous is not None:
            previous_repetitions, previous_tokens = previous
            measured = (tokens - previous_tokens) / (repetitions - previous_repetitions)
            if measured > 0:
                slope = measured
        next_repetitions = max(1, min(2 * context, round(repetitions + (target - tokens) / slope)))
        if next_repetitions == repetitions:
            break
        previous = (repetitions, tokens)
        repetitions = next_repetitions
    raise RuntimeError(f'chat token preflight could not reach {target} tokens within the output reserve; last count {tokens}')


def independent_request_deadline(target, slots):
    # The measured two-chat 250K wave took 1,787 seconds, with only one
    # visible stream at a time. Keep enough room for serialized prefill.
    return max(450, slots * (target // 225) + 300)


def independent_workload(request, count_prompt, slots, target, context, result):
    cases = [fit_chat_prompt(lambda n: independent_prompt(index, n), count_prompt, target, context, 64)
             for index in range(slots)]
    deadline = independent_request_deadline(target, slots)

    def chat(case):
        prompt, expected, predicted = case
        try:
            metrics, answer = request(prompt, 64, deadline)
            usage = metrics['usage']
            occupied = usage['prompt_tokens'] == predicted
            foreign = any(marker in answer for _, other, _ in cases if other != expected for marker in other.split())
            return dict(metrics, preflight_prompt_tokens=predicted, token_count_matches=occupied,
                        occupied_target=occupied, foreign_marker=foreign,
                        early_present=expected.split()[0] in answer, late_present=expected.split()[1] in answer,
                        correct=occupied and not foreign and answer.strip() == expected)
        except (RuntimeError, ValueError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
            return {'correct': False, 'preflight_prompt_tokens': predicted,
                    'error': str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__}

    disk_before = nvme_bytes()
    started = time.monotonic()
    with ThreadPoolExecutor(slots) as pool:
        chats = list(pool.map(chat, cases))
    result['capacity_trial'] = {'target_prompt_tokens_per_chat': target, 'configured_slots': slots,
                                'passed': sum(item['correct'] for item in chats), 'chats': chats,
                                'wall_seconds': round(time.monotonic() - started, 3),
                                'peak_visible_stream_overlap': peak_visible_overlap(chats),
                                'nvme_read_bytes': nvme_bytes() - disk_before}


def speed_at_depth(request, count_prompt, context, result):
    result['depth_curve'] = []
    expected_sequence = list(range(1, 129))
    # Alternate ascending/descending depth to make order visible while using
    # a fresh conversation prefix for every measured request.
    for repeat, depths in enumerate((DEPTH_CURVE_TOKENS, reversed(DEPTH_CURVE_TOKENS)), 1):
        for index, target in enumerate(depths):
            def build(repetitions):
                prompt, records = independent_prompt((index + repeat) % len(INDEPENDENT_WORDS), repetitions,
                                                     filler=' oak')
                prompt = f'Trial {repeat}-{target}.\n' + prompt.rsplit('\n', 1)[0] + (
                    '\nReturn the early and late records on the first line. On the second line write '
                    'the integers from 1 through 128 in order, separated by spaces. Do not add commentary.')
                return prompt, records

            row = {'target_prompt_tokens': target, 'repeat': repeat, 'correct': False}
            result['depth_curve'].append(row)
            try:
                prompt, records, predicted = fit_chat_prompt(build, count_prompt, target, context, 512)
                row['preflight_prompt_tokens'] = predicted
                disk_before = nvme_bytes()
                metrics, answer = request(prompt, 512, independent_request_deadline(target, 1))
                peak_visible_overlap([metrics])
                row.update(metrics, nvme_read_bytes=nvme_bytes() - disk_before)
                lines = answer.strip().splitlines()
                actual = metrics['usage']['prompt_tokens']
                cached = metrics['usage'].get('prompt_tokens_details', {}).get('cached_tokens')
                row['token_count_matches'] = predicted == actual
                row['correct'] = (row['token_count_matches']
                                  and cached is not None and cached <= 64 and len(lines) == 2
                                  and lines[0].strip() == records
                                  and [int(n) for n in re.findall(r'\d+', lines[1])] == expected_sequence)
            except (RuntimeError, ValueError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
                row['error'] = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
    result['valid_depth_samples'] = sum(row['correct'] for row in result['depth_curve'])


def rig_probe(run_id, probe, *, compare=False, widths=(2, 4), cache_off=False, width_sweep=False,
              harness_smoke=False, harness_pilot=False, harness_panel='baseline'):
    phase = 'verify local model artifacts'
    name = container_name(run_id)
    created = False
    folder = Path('/data/model-hotset') / probe.folder
    result = {'state': 'failed', 'image': IMAGE, 'context': probe.context, 'model': probe.model,
              'container_ram_cap_gib': probe.ram_cap_gib, 'runtime_ram_cap_gib': probe.ram_cap_gib - 3,
              'startup_timeout_seconds': probe.startup_timeout}
    try:
        if any((folder / filename).stat().st_size != size for filename, size in probe.files):
            raise RuntimeError('local artifact sizes differ from the pinned inputs')
        phase = 'verify GPU and host headroom'
        query = ('nvidia-smi', '-i', GPU, '--query-gpu=memory.used', '--format=csv,noheader,nounits')
        before = int(command(*query).strip())
        available = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
                         if line.startswith('MemAvailable:'))
        if before > 768 or available < probe.host_floor_gib * 1024 * 1024:
            raise RuntimeError(f'requires an idle 3090 Ti and {probe.host_floor_gib} GiB available host memory')
        phase = 'locate pinned Magnitude image'
        try:
            command('docker', 'image', 'inspect', IMAGE)
        except RuntimeError:
            command('docker', 'pull', IMAGE, timeout=540)
        phase = 'prepare writable runtime data and calibration cache'
        STATE_DIR.mkdir(mode=0o700, exist_ok=True)
        state_stat = STATE_DIR.stat()
        if STATE_DIR.is_symlink() or state_stat.st_uid != 1000 or state_stat.st_mode & 0o077:
            raise RuntimeError('unexpected Magnitude data directory ownership or permissions')
        phase = 'start isolated container'
        env = dict(os.environ, MAGNITUDE_NETWORK_KEY=secrets.token_hex(32))
        memory_limit = f'{probe.ram_cap_gib}g'
        command('docker', 'run', '-d', '--name', name, '--network', 'none', '--log-driver', 'none',
                '--gpus', f'device={GPU}', '--memory', memory_limit, '--memory-swap', memory_limit,
                '--mount', f'type=bind,source={STATE_DIR},target=/data/.magnitude',
                '--env', 'MAGNITUDE_NETWORK_KEY', '--mount',
                f'type=bind,source={folder},target=/weights,readonly', IMAGE, env=env)
        created = True

        def cli(*args, timeout=45):
            return json.loads(command('docker', 'exec', name, 'magnitude', *args, '--json', timeout=timeout))

        phase = 'wait for local API'
        base = 'http://127.0.0.1:10100'

        def health():
            state, exit_code = command('docker', 'inspect', '--format',
                                       '{{.State.Status}} {{.State.ExitCode}}', name).split()
            if state in {'exited', 'dead'}:
                raise ValueError(f'Magnitude container stopped during startup (exit {int(exit_code)})')
            return command('docker', 'exec', name, 'curl', '-fsS', '--max-time', '3', f'{base}/health') or True

        wait_for(health, 120)
        phase = 'configure memory and register local model folder'
        cli('memory', 'set', '--ram-max', f'{probe.ram_cap_gib - 3}GiB',
            '--ram-reserve', '4GiB', '--vram-max', '22GiB')
        cli('models', 'folders', 'add', '/weights')

        def local_model():
            catalog = cli('models', 'list', '--all')
            matches = [item['modelId'] for item in catalog['models'] if item['modelId'].startswith('local:')]
            if len(matches) > 1:
                raise ValueError('local model discovery is ambiguous')
            return matches[0] if matches else None

        phase = 'discover the supported local model'
        model_id = wait_for(local_model, 150)
        result['model_id'] = model_id
        phase = 'set context and disable drafting'
        cli('models', 'context', model_id, str(probe.context))
        cli('models', 'drafter', model_id, 'none')

        def completion(prompt, max_tokens, request_timeout, startup=False):
            request = request_payload(model_id, prompt, max_tokens, magnitude=True)
            if cache_off:
                request['cache_prompt'] = False
            if startup:
                request.update(stream=True, stream_options={'include_usage': True})
            start = time.monotonic()
            disk_before = nvme_bytes()
            args = ('docker', 'exec', '-i', name, 'sh', '-c',
                    'exec curl -sS -N --max-time "$2" -w "\\n%{http_code}" '
                    '-H "Authorization: Bearer $MAGNITUDE_NETWORK_KEY" '
                    '-H "Content-Type: application/json" -H "Magnitude-Include-Progress: $3" '
                    '--data-binary @- "$1"', 'magnitude-probe', f'{base}/inference/v1/chat/completions',
                    str(request_timeout), 'true' if startup else 'false')
            data = json.dumps(request)
            if width_sweep and not startup:
                return timed_stream(args, request, request_timeout)
            if startup:
                proc = subprocess.run(args, input=data, capture_output=True, text=True, timeout=request_timeout + 10)
                response = decode_startup_stream(proc.stdout, proc.returncode, result, request_timeout)
            else:
                response = decode_completion(command(*args, stdin=data, timeout=request_timeout + 10))
            return measured_response(response, start, disk_before)

        # Inference drives on-demand loading and returns a typed admission
        # error. GPU memory can be flat before that request, or briefly rise
        # during calibration, so it is not a serving-readiness signal.
        phase = 'short inference and on-demand load'
        start = time.monotonic()
        item, answer = first_completion(lambda: completion(marker_prompt('', 'CEDAR-742'), 128,
                                                           probe.startup_timeout, startup=True))
        result['short'] = dict(item, correct='CEDAR-742' in answer)
        result['short']['startup_and_request_seconds'] = round(time.monotonic() - start, 3)
        if not result['short']['correct']:
            raise RuntimeError('short answer omitted the marker')
        phase = 'confirm inference used GPU memory'
        after = int(command(*query).strip())
        result['gpu_memory_after_short_mib'] = after
        if after - before < 1024:
            raise RuntimeError('GPU memory after the first answer did not meet the preflight floor')
        def start_phase(label):
            nonlocal phase
            phase = label

        if harness_smoke or harness_pilot:
            phase = 'frozen Harness tasks with structured streaming'
            sys.path[:0] = [
                '/mnt/shared/plans/shoulders/benchmarking/scripts/active',
                '/data/bench-staging/matrix64-1219/research-v2',
                '/data/bench-staging/harness64-1217b/scripts',
                '/data/bench-staging/harness64-1217b/src',
            ]
            from run_magnitude_harness_smoke import run_harness

            endpoint = f'{base}/inference/v1/chat/completions'
            if harness_pilot:
                result['harness'] = {}
                run_harness(name, endpoint, probe.model, model_id, pilot=result['harness'],
                            run_id=run_id, panel=harness_panel)
            else:
                result['harness'] = run_harness(name, endpoint, probe.model, model_id)
                if not result['harness']['accepted'] or not result['harness']['timing_complete']:
                    raise RuntimeError('smoke task did not produce a valid final answer and complete timing')
        elif not probe.retrieval:
            phase = 'shared-prefix concurrent requests'
            shared_prefix_workload(completion, widths, result, target=probe.prefix_target, context=probe.context,
                                   cache_off=cache_off)
        else:
            workload(completion, probe, result, start_phase, compare=compare)
        result.update(state='completed', gpu_memory_mib=int(command(*query).strip()), phase='complete')
    except Exception as exc:
        result.update(phase=phase, error=str(exc) if isinstance(exc, (RuntimeError, ValueError)) else type(exc).__name__)
        if isinstance(exc, MagnitudeHTTPError) and exc.shortage:
            result['memory_shortage'] = exc.shortage
    finally:
        if created:
            try:
                command('docker', 'rm', '-f', '-v', name)
            except Exception:
                result.update(state='failed', phase='container cleanup', error='container removal failed')
    return result


def pin_repository_prefix(payload, prompt):
    prefix, boundary, _ = prompt.partition('\nScope record for this chat: ')
    if boundary and prefix.startswith('Repository snapshot for the '):
        payload['strata_prefix'] = {'message': 0, 'chars': len(prefix)}


def strata_slots_snapshot(base):
    data = json.loads(command('curl', '-fsS', '--max-time', '10', f'{base}/slots'))
    return [{key: row.get(key) for key in ('id', 'n_ctx', 'is_processing', 'n_prompt_tokens')} for row in data]


def strata_count_chat(base, payload):
    data = command('curl', '-fsS', '--max-time', '120', '-H', 'Content-Type: application/json',
                   '--data-binary', '@-', f'{base}/tokenize', stdin=json.dumps(payload), timeout=130)
    count = json.loads(data).get('count')
    if type(count) is not int or count <= 0:
        raise RuntimeError('Strata did not report a valid rendered chat token count')
    return count


def strata_probe(port, slots=None, target=10000, context=16384, *, width=None, width_sweep=False,
                 prefix_pin=False, independent=False, depth_curve=False):
    base = f'http://127.0.0.1:{port}'
    result = {'state': 'failed', 'context': context if slots else 65536, 'phase': 'discover Strata endpoint model'}
    try:
        catalog = json.loads(command('curl', '-fsS', '--max-time', '10', f'{base}/v1/models'))
        models = catalog['data']
        if len(models) != 1:
            raise RuntimeError('Strata endpoint did not expose exactly one model')
        model = models[0]['id']
        result['model_id'] = model

        def count_prompt(prompt, max_tokens):
            return strata_count_chat(base, request_payload(model, prompt, max_tokens))

        def request(prompt, max_tokens, timeout):
            payload_request = request_payload(model, prompt, max_tokens)
            if prefix_pin:
                pin_repository_prefix(payload_request, prompt)
            if width_sweep or independent or depth_curve:
                return timed_stream(('curl', '-fsS', '-N', '--max-time', str(timeout),
                                     '-H', 'Content-Type: application/json', '--data-binary', '@-',
                                     f'{base}/v1/chat/completions'), payload_request, timeout)
            data = json.dumps(payload_request)
            started = time.monotonic()
            disk_before = nvme_bytes()
            payload = command('curl', '-sS', '--max-time', str(timeout), '-w', '\n%{http_code}',
                              '-H', 'Content-Type: application/json', '--data-binary', '@-',
                              f'{base}/v1/chat/completions', timeout=timeout + 10, stdin=data)
            return measured_response(decode_completion(payload), started, disk_before)

        result['phase'] = 'short inference'
        item, answer = request(marker_prompt('', 'CEDAR-742'), 128, 210)
        result['short'] = dict(item, correct='CEDAR-742' in answer)
        if not result['short']['correct']:
            raise RuntimeError('short answer omitted the marker')
        if depth_curve:
            result['phase'] = 'matched depth curve'
            before = strata_slots_snapshot(base)
            if len(before) != 1 or before[0]['n_ctx'] != context:
                raise RuntimeError('observed slot or context differs from the depth curve configuration')
            speed_at_depth(request, count_prompt, context, result)
        elif independent:
            result['phase'] = 'verify configured Strata slots'
            before = strata_slots_snapshot(base)
            result['slots_before'] = before
            if len(before) != slots or any(entry['n_ctx'] != context for entry in before):
                raise RuntimeError('observed slots or context differ from the requested configuration')
            result['phase'] = 'independent occupied-context trial'
            independent_workload(request, count_prompt, slots, target, context, result)
            result['slots_after'] = strata_slots_snapshot(base)
            if len(result['slots_after']) != slots:
                raise RuntimeError('engine no longer exposed the requested slots after the workload')
        elif slots:
            result['phase'] = 'shared-prefix concurrent requests'
            shared_prefix_workload(request, (width or slots,), result, target=target, context=context)
        else:
            workload(request, PROBES['flash-64k'], result, lambda label: result.update(phase=label), compare=True)
        result.update(state='completed', phase='complete')
    except Exception as exc:
        result['error'] = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
    return result


def strata_scope(run_id, slots):
    return f'bench-{run_id}-strata-{slots}.scope'


def strata_scope_memory(scope):
    try:
        group = command('systemctl', '--user', 'show', '-p', 'ControlGroup', '--value', scope).strip()
        if not group.startswith('/user.slice/') or '..' in Path(group).parts:
            return None
        cgroup = Path('/sys/fs/cgroup') / group.lstrip('/')
        counters = dict(line.split() for line in (cgroup / 'memory.events').read_text().splitlines())
        result = {key: int(counters[key]) for key in ('oom', 'oom_kill') if key in counters}
        try:
            result['peak_bytes'] = int((cgroup / 'memory.peak').read_text())
        except (OSError, ValueError):
            pass
        return result
    except (OSError, ValueError, RuntimeError):
        return None


def strata_concurrent(run_id, slots, probe, *, width=None, width_sweep=False, prefix_pin=False,
                      independent=False, depth_curve=False):
    root = Path('/data/bench-staging/strata-v0.2.10')
    control = str(root / 'control/bin/strata')
    scope = strata_scope(run_id, slots)
    result = {'state': 'failed', 'phase': 'Strata scoped launch', 'slots': slots}
    with tempfile.TemporaryDirectory(prefix=f'{run_id}-') as home:
        env = dict(os.environ, STRATA_HOME=home, STRATA_COMPONENTS_DIR=str(root / 'components'),
                   CUDA_DEVICE_ORDER='PCI_BUS_ID', CUDA_VISIBLE_DEVICES=GPU)
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            port = listener.getsockname()[1]
        args = (control, 'launch', '--family', 'qwen', '--model', 'q2_0', '--model-path',
                '/data/model-hotset/qwen3.8-flash-next-q2_0', '--gpu', '0', '--backend', 'nvidia',
                '--vision', 'off', '--context', str(probe.context), '--kv', 'int8', '--parallel', str(slots),
                '--drafting', 'off', '--mtp', 'off', '--port', str(port), '--access', 'local',
                '--no-api-key', '--tune', 'skip', '--no-tui', '--yes', '--output', 'json',
                '--data-dir', str(root / 'data'), '--set', 'resident-budget-gib=8')
        try:
            result['launcher_version'] = command(control, '--version', env=env).strip()[:180]
            command(*args, '--plan', env=env, timeout=60)
            started = time.monotonic()
            command('systemd-run', '--user', '--scope', '--quiet', f'--unit={scope}',
                    '--property=MemoryMax=23G', '--property=MemorySwapMax=0', *args, env=env, timeout=550)
            command('systemctl', '--user', 'is-active', '--quiet', scope)
            ready_seconds = time.monotonic() - started
            result = dict(strata_probe(port, slots, probe.prefix_target, probe.context,
                                       width=width, width_sweep=width_sweep, prefix_pin=prefix_pin,
                                       independent=independent, depth_curve=depth_curve), slots=slots,
                          prefix_pin_requested=prefix_pin,
                          ready_seconds=round(ready_seconds, 3), launcher_version=result['launcher_version'],
                          resident_expert_budget_gib=8, host_cap_gib=23)
            if independent or depth_curve:
                result['cgroup_memory_events'] = strata_scope_memory(scope)
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            result['error'] = str(exc) if isinstance(exc, RuntimeError) else 'Strata launch timed out'
        finally:
            subprocess.run([control, 'launch', '--stop', '--output', 'json'], capture_output=True,
                           env=env, timeout=90, check=False)
            subprocess.run(['systemctl', '--user', 'stop', scope], capture_output=True, timeout=45, check=False)
            active = subprocess.run(['systemctl', '--user', 'is-active', '--quiet', scope], timeout=10).returncode
            if active == 0:
                result.update(state='failed', phase='Strata cleanup', error='benchmark scope still active')
    return result


def pi_worker(args):
    gateway = Path(os.getenv('GATEWAY_REPO', Path.home() / 'llm-gateway'))
    rigctl = ('python3', str(gateway / 'tools/rigctl.py'))
    ssh = ('ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=8', os.getenv('RIG_SSH_TARGET', 'gpu'))
    callback = ('python3', str(gateway / 'src/llm_gateway/dashboard/task_watches.py'),
                '--root', os.getenv('CHAT_DATA_ROOT', f'/media/{Path.home().name}/shared/llm-gateway/chat'), 'finish', args.watch)
    lease = None
    cleanup_safe = True
    probe = selected_probe(args)
    remote_limit = (REMOTE_LIMIT if args.prefix_k == 10
                    else 2100 + 3 * max(450, probe.prefix_target // 100))
    if args.harness_smoke:
        remote_limit = 6100
    if args.harness_pilot:
        # Reserve for the number of batches at the frozen per-task deadline.
        remote_limit = {'hard': 2 * (3600 + 1500), 'audit': 4 * (3600 + 1500),
                        'baseline': 6 * 3600}[args.harness_panel] + 2400
    lease_ttl = max(LEASE_TTL, remote_limit + 300)
    widths = requested_widths(args)
    independent = args.independent_depth is not None
    strata_only = args.strata_prefix_pin or independent or args.depth_curve
    if independent:
        remote_limit = max(remote_limit, 1150 + independent_request_deadline(probe.prefix_target, max(widths)))
        lease_ttl = remote_limit + 300
    if args.width_sweep:
        remote_limit = max(remote_limit, 1900 + 1350 * len(widths))
        lease_ttl = remote_limit + 300
    if args.depth_curve:
        remote_limit = 1150 + 2 * sum(independent_request_deadline(depth, 1) for depth in DEPTH_CURVE_TOKENS)
        lease_ttl = remote_limit + 300
    result = {'state': 'failed', 'phase': 'rig admission'}
    try:
        grant = json.loads(command(*rigctl, 'acquire', '--controller', 'benchmarks', '--owner', args.run,
                                   '--run-id', args.run, '--gpus', '0', '--ttl', str(lease_ttl),
                                   '--model', probe.model, '--purpose',
                                   'magnitude-harness-pilot' if args.harness_pilot else
                                   'magnitude-harness-smoke' if args.harness_smoke else 'magnitude-runtime-preflight'))
        lease = grant['lease']['lease_id']
        cleanup_safe = False
        if not strata_only:
            data = command(*ssh, 'timeout', '--kill-after=50', str(remote_limit), 'python3', '-', args.run,
                           '--rig', '--profile', args.profile, '--prefix-k', str(args.prefix_k),
                           '--prefix-cache', args.prefix_cache,
                           *(['--width-sweep'] if args.width_sweep else []),
                           *(['--chat-count', str(args.chat_count)] if args.chat_count else []),
                           *(['--compare'] if args.compare else []),
                           *(['--harness-smoke'] if args.harness_smoke else []),
                           *(['--harness-pilot', '--harness-panel', args.harness_panel]
                             if args.harness_pilot else []), stdin=Path(__file__).read_text(),
                           timeout=remote_limit + 70)
            result = json.loads(data)
        if args.profile == 'flash-shared-prefix' and (strata_only or result['state'] == 'completed'):
            magnitude = None if strata_only else result
            order = [] if strata_only else ['magnitude']
            result = {'state': 'failed', 'phase': 'Strata concurrent workload', 'magnitude': magnitude, 'strata': [],
                      'design': {'order': [*order, *(f'strata-{slots}' for slots in widths)],
                                 'context_cap': probe.context, 'target_tokens': probe.prefix_target,
                                 'host_cgroup_cap_gib': 23, 'drafting': 'off',
                                 'strata_prefix_pin': args.strata_prefix_pin,
                                 'prefix': ('independent private histories with early and late markers'
                                            if independent or args.depth_curve
                                            else 'synthetic repository, one seed request before each width'),
                                 'depth_curve_tokens': list(DEPTH_CURVE_TOKENS) if args.depth_curve else [],
                                 'cache': 'OS cache intact; engine resident memory policies differ'}}
            for width in widths:
                slots = min(width, 8)  # The installed Strata launcher exposes at most eight slots.
                command(*rigctl, 'renew', lease, '--owner', args.run, '--ttl', str(lease_ttl))
                data = command(*ssh, 'timeout', '--kill-after=50', str(remote_limit), 'python3', '-', args.run,
                               '--rig', '--strata-slots', str(slots), '--profile', args.profile,
                               '--prefix-k', str(args.prefix_k), '--chat-count', str(width),
                               *(['--independent-depth', str(args.independent_depth)] if independent else []),
                               *(['--depth-curve'] if args.depth_curve else []),
                               *(['--width-sweep'] if args.width_sweep else []),
                               *(['--strata-prefix-pin'] if args.strata_prefix_pin else []),
                               stdin=Path(__file__).read_text(), timeout=remote_limit + 70)
                arm = json.loads(data)
                result['strata'].append(arm)
                if arm['phase'] == 'Strata cleanup':
                    break
                if independent and arm.get('capacity_trial', {}).get('passed') != width:
                    break
            if independent:
                outcomes = [(arm['slots'], arm.get('capacity_trial', {}).get('passed') == arm['slots'])
                            for arm in result['strata']]
                result['capacity_boundary'] = {'highest_passed': max((slots for slots, good in outcomes if good), default=None),
                                               'first_nonpassing': next((slots for slots, good in outcomes if not good), None)}
            if len(result['strata']) == len(widths) and all(arm['state'] == 'completed' for arm in result['strata']):
                result.update(state='completed', phase='complete')
    except Exception as exc:
        result.update(state='failed', phase=result['phase'] if 'strata' in result else (
            'remote execution' if lease else 'rig admission'), error=type(exc).__name__)
    finally:
        if lease:
            try:
                names = command(*ssh, 'docker', 'ps', '-a', '--format', "'{{.Names}}'").splitlines()
                if container_name(args.run) in names:
                    command(*ssh, 'docker', 'rm', '-f', '-v', container_name(args.run))
                if args.profile == 'flash-shared-prefix':
                    for slots in sorted({min(width, 8) for width in widths}):
                        scope = strata_scope(args.run, slots)
                        state = command(*ssh, 'systemctl', '--user', 'show', '-p', 'ActiveState', '--value', scope).strip()
                        if state not in ('inactive', 'failed'):
                            command(*ssh, 'systemctl', '--user', 'stop', scope)
                cleanup_safe = True
                command(*rigctl, 'release', lease, '--owner', args.run)
            except Exception:
                result.update(state='failed', phase='cleanup', lease_released=False,
                              container_cleanup_confirmed=cleanup_safe)
        if args.compare and result['state'] == 'completed':
            result = compare_strata(args, rigctl, ssh, result)
        outcome = 'failed'
        try:
            with args.summary.open('x') as stream:
                json.dump(dict(result, run_id=args.run, profile=args.profile, prefix_k=args.prefix_k,
                               prefix_cache=args.prefix_cache, width_sweep=args.width_sweep,
                               phase_9c_depth_curve=args.depth_curve,
                               phase_9b_depth=args.independent_depth,
                               chat_counts=list(widths) if not probe.retrieval else []), stream, indent=2)
                stream.write('\n')
            outcome = result['state']
        finally:
            command(*callback, outcome)


def compare_strata(args, rigctl, ssh, magnitude):
    result = {'state': 'failed', 'phase': 'load matched Strata configuration', 'magnitude': magnitude,
              'design': {'order': ['magnitude', 'strata'], 'context': 65536, 'drafting': 'off',
                         'cache': 'OS page cache left intact; first arm can warm the second',
                         'memory': 'engine defaults differ; Magnitude cap and Strata resident budget recorded',
                         'io': 'device-wide physical reads during each request'}}
    owner = f'{args.run}-strata'
    started = time.monotonic()
    try:
        loaded = json.loads(command(*rigctl, 'load-model', PROBES['flash-64k'].model, '--gpus', '0', '--ctx',
                                    '65536', '--use', 'benchmark', '--owner', owner, '--json', timeout=950))
        port = loaded['port']
        if loaded['gpus'] != [0] or loaded['ctx'] != 65536 or type(port) is not int or not 0 < port < 65536:
            raise RuntimeError('managed Strata did not start with the requested GPU and context')
        load_seconds = round(time.monotonic() - started, 3)
        result['phase'] = 'matched Strata workload'
        data = command(*ssh, 'timeout', '--kill-after=50', '1500', 'python3', '-', args.run,
                       '--rig', '--strata-port', str(port), stdin=Path(__file__).read_text(), timeout=1570)
        strata = json.loads(data)
        result['strata'] = dict(strata, ready_seconds=load_seconds, resident_expert_budget_gib=8)
        result.update(state=strata['state'], phase=strata['phase'])
    except Exception as exc:
        result['error'] = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
    finally:
        try:
            command(*rigctl, 'cancel-owner', owner, '--reason', 'Magnitude comparison Strata arm ended', timeout=160)
        except Exception:
            result.update(state='failed', phase='Strata cleanup', error='managed Strata owner cleanup failed')
    return result


def selected_probe(args):
    probe = PROBES[args.profile]
    if args.depth_curve:
        return replace(probe, prefix_target=250000, context=262144)
    if args.independent_depth is not None:
        target, context = {64: (64000, 65536), 250: (250000, 262144)}[args.independent_depth]
        return replace(probe, prefix_target=target, context=context)
    if args.prefix_k == 10:
        return probe
    return replace(probe, prefix_target=args.prefix_k * 1000, context=args.prefix_k * 1024)


def requested_widths(args):
    if args.depth_curve:
        return (1,)
    if args.chat_count:
        return (args.chat_count,)
    if args.independent_depth is not None:
        return (1, 2)
    return (4, 8, 12) if args.width_sweep else (2, 4)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run')
    parser.add_argument('--rig', action='store_true')
    parser.add_argument('--profile', choices=tuple(PROBES), default='flash-64k')
    parser.add_argument('--compare', action='store_true')
    harness = parser.add_mutually_exclusive_group()
    harness.add_argument('--harness-smoke', action='store_true',
                        help='run one frozen Harness task with structured streaming on Magnitude')
    harness.add_argument('--harness-pilot', action='store_true',
                         help='replay a frozen panel of Harness tasks')
    parser.add_argument('--harness-panel', choices=('baseline', 'hard', 'audit'), default='baseline',
                        help='select the baseline sweep, harder pilot, or paired evidence audit')
    parser.add_argument('--strata-port', type=int)
    parser.add_argument('--strata-slots', type=int, choices=range(1, 9))
    parser.add_argument('--prefix-k', type=int, choices=(10, 32, 64, 128), default=10)
    parser.add_argument('--chat-count', type=int, choices=(*range(1, 9), 12))
    parser.add_argument('--independent-depth', type=int, choices=(64, 250),
                        help='run a Strata-only Phase 9B occupied-context capacity trial')
    parser.add_argument('--depth-curve', action='store_true',
                        help='run the Strata-only Phase 9C single-slot speed-versus-depth baseline')
    parser.add_argument('--width-sweep', action='store_true')
    parser.add_argument('--strata-prefix-pin', action='store_true',
                        help='run the Strata arm with the common repository prefix explicitly pinned')
    parser.add_argument('--prefix-cache', choices=('auto', 'off'), default='auto')
    parser.add_argument('--watch')
    parser.add_argument('--summary', type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,45}', args.run):
        parser.error('invalid run ID')
    if args.compare and args.profile != 'flash-64k':
        parser.error('the matched comparison requires the flash-64k profile')
    if (args.harness_smoke or args.harness_pilot) and (
        args.profile not in ('qwen38-64k', 'flash-64k') or args.compare
        or args.strata_port is not None or args.strata_slots is not None
    ):
        parser.error('Harness tests require a standalone 64K Magnitude profile')
    if args.harness_panel != 'baseline' and not args.harness_pilot:
        parser.error('the selected panel requires --harness-pilot')
    if (args.prefix_k != 10 or args.chat_count) and PROBES[args.profile].retrieval:
        parser.error('prefix size and chat count require a shared-prefix profile')
    if args.prefix_k != 10 and not args.chat_count:
        parser.error('run each longer prefix with one chat count per lease')
    if args.prefix_cache == 'off' and args.profile != 'qwen4-shared-prefix':
        parser.error('the cache-off diagnostic is supported for Qwen4 on Magnitude')
    if args.strata_prefix_pin and args.profile != 'flash-shared-prefix':
        parser.error('the Strata prefix-pin experiment requires the Flash Next shared-prefix profile')
    if args.width_sweep and (PROBES[args.profile].retrieval or args.prefix_k != 10 or args.chat_count == 2):
        parser.error('width saturation requires a 10K shared-prefix workload at 4, 8, or 12 chats')
    if args.independent_depth is not None:
        if (args.profile != 'flash-shared-prefix' or args.width_sweep or args.prefix_k != 10
                or args.strata_prefix_pin or args.chat_count == 12):
            parser.error('9B uses the Flash Next profile, up to eight slots, and no shared-prefix options')
    elif args.depth_curve:
        if (args.profile != 'flash-shared-prefix' or args.width_sweep or args.prefix_k != 10
                or args.strata_prefix_pin or args.chat_count not in (None, 1) or args.strata_slots not in (None, 1)):
            parser.error('the 9C depth curve uses one Flash Next slot and no shared-prefix options')
    elif args.chat_count not in ((None, 4, 8, 12) if args.width_sweep else (None, 2, 4)):
        parser.error('invalid chat count for the selected workload')
    if args.rig:
        def stop(*_):
            raise RuntimeError('remote worker reached its execution deadline')

        signal.signal(signal.SIGTERM, stop)
        probe = selected_probe(args)
        if args.strata_slots is not None:
            result = strata_concurrent(args.run, args.strata_slots, probe, width=args.chat_count,
                                       width_sweep=args.width_sweep, prefix_pin=args.strata_prefix_pin,
                                       independent=args.independent_depth is not None, depth_curve=args.depth_curve)
        elif args.strata_port is not None:
            result = strata_probe(args.strata_port)
        else:
            result = rig_probe(args.run, probe, compare=args.compare,
                               widths=requested_widths(args), cache_off=args.prefix_cache == 'off',
                               width_sweep=args.width_sweep, harness_smoke=args.harness_smoke,
                               harness_pilot=args.harness_pilot, harness_panel=args.harness_panel)
        print(json.dumps(result))
    else:
        if not args.watch or not args.summary or args.summary.exists():
            parser.error('provide a callback watch and a fresh public summary path')
        pi_worker(args)


if __name__ == '__main__':
    main()
