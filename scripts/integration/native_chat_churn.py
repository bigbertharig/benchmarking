"""Exercise a dedicated preloaded Qwen4 bench lease without changing its weights."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import secrets
import time
import threading

from rig_control.benchmark_slots import BASE, exclusive, request, session_for


def probe(session, filler_tokens=0):
    if not 0 <= filler_tokens <= 14000:
        raise ValueError("filler_tokens must be in 0..14000")
    metrics = []
    lock = threading.Lock()
    labels = [secrets.token_hex(6) for _ in range(5)]
    observed = set()

    def turn(handle, label):
        prompt = 'Copy only this identifier exactly, with no explanation: ' + label
        if filler_tokens:
            prompt = ('The identifier for this request is ' + label + '. Ignore filler until END.\n'
                      + ' filler' * filler_tokens + '\nEND. Return just the identifier from the beginning.')
        start = time.monotonic()
        response = handle(BASE, session.model, [{'role': 'user', 'content': prompt}], 640, 240)
        answer = response['choices'][0]['message']['content'] or ''
        with lock:
            metrics.append(dict(slot=handle.slot, elapsed_ms=round(1000*(time.monotonic()-start), 1),
                                prompt_tokens=response['usage']['prompt_tokens'],
                                output_tokens=response['usage']['completion_tokens']))
        return label in answer and not any(other in answer for other in labels if other != label)

    def refused(action):
        try:
            action()
        except RuntimeError as exc:
            if str(exc) in ('slot unavailable', 'expired slot handle'):
                return True
            raise
        return False

    with ExitStack() as stack, ThreadPoolExecutor(max_workers=4) as pool:
        siblings = [stack.enter_context(session.claim(context=16384)) for _ in range(3)]
        with session.claim(context=16384) as last:
            saturated = refused(lambda: stack.enter_context(session.claim()))
            jobs = [pool.submit(turn, handle, label)
                    for handle, label in zip([*siblings, last], labels)]
            while not all(job.done() for job in jobs):
                observed.add(tuple(sorted(row['id'] for row in request('/slots') if row['is_processing'])))
                time.sleep(.05)
            passed = [job.result() for job in jobs]
        with session.claim() as replacement:
            stale = refused(lambda: turn(last, labels[3]))
            reused = replacement.slot == last.slot
            passed.extend([turn(replacement, labels[4]), turn(siblings[0], labels[0])])
    session.check()
    depth_ok = all(r["prompt_tokens"] >= filler_tokens for r in metrics)
    return dict(metrics=metrics, filler_tokens=filler_tokens, capacity=session.capacity, observed=sorted(observed), canaries=passed,
                refused_extra=saturated, refused_stale=stale, replaced=reused,
                cleanup=session.erased, released=not session.claims and not session.fenced,
                passed=depth_ok and all(passed) and saturated and stale and reused and not session.claims
                and not session.fenced and tuple(sorted(session.capacity)) in observed)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--owner', required=True)
    parser.add_argument('--lease', required=True)
    parser.add_argument('--filler-tokens', type=int, default=0)
    args = parser.parse_args()
    with exclusive():
        receipt = probe(session_for(args.owner, args.lease), args.filler_tokens)
    print(json.dumps(receipt, indent=2))
    raise SystemExit(0 if receipt['passed'] else 1)
