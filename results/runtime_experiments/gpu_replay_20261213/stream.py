"""Replay solo and overlapping requests on two already admitted benchmark servers."""
import concurrent.futures as futures
import hashlib
import json
import sys
import threading
import time
import urllib.request

ports = tuple(map(int, sys.argv[1:3]))
expected = sys.argv[3:5]
depth = int(sys.argv[5])
rounds = int(sys.argv[6])
assert len(set(ports)) == len(expected) == 2 and 0 < depth <= 4096 and 1 <= rounds <= 5


def call(i, route, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{ports[i]}/{route}",
        None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as response:
        return json.load(response)


def emit(**data):
    print(json.dumps(dict(time=time.time(), **data)), flush=True)


def check(i):
    props = call(i, "props")
    assert props["model_path"].split("/")[-1] == expected[i]
    slots = call(i, "slots")
    assert len(slots) == 1 and slots[0]["is_processing"] is False
    return props["build_info"]


def run(i, phase, rep, barrier):
    build = check(i)
    # Use identical prompts per repetition and verify cache counters.
    tag = hashlib.sha256(f"{rep}-{depth}-{i}".encode()).hexdigest()[:12]
    marker = ["MANGO", "CEDAR"][i]
    prompt = f"{tag} Record label: {marker}. Ignore the following notes." + " blue" * depth
    prompt += " Repeat the original record label in uppercase separated by spaces 120 times. No explanation."
    body = dict(model="local", messages=[dict(role="user", content=prompt)],
                max_tokens=[192,96][i], stream=True, temperature=0, seed=17, cache_prompt=False,
                chat_template_kwargs={"enable_thinking": False})
    barrier.wait(15)
    start = time.monotonic()
    req = urllib.request.Request(f"http://127.0.0.1:{ports[i]}/v1/chat/completions",
        json.dumps(body).encode(), {"Content-Type": "application/json"})
    chunks = []
    with urllib.request.urlopen(req, timeout=90) as stream:
        for line in stream:
            if not line.startswith(b"data: "):
                continue
            if line.strip() == b"data: [DONE]":
                break
            result = json.loads(line[6:])
            text = result["choices"][0]["delta"].get("content") or ""
            if text:
                if not chunks:
                    first = time.monotonic()
                last = time.monotonic()
                chunks.append(text)
        else:
            raise RuntimeError("missing stream terminator")
    end = time.monotonic()
    timings = result["timings"]
    answer = "".join(chunks)
    emit(event="trial", model=expected[i], build=build, lane=i, phase=phase, rep=rep,
         start=start, first=first, last=last, end=end, elapsed=end-start, depth=depth, timings=timings,
         prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
         exact_prefix=answer.strip().split()[:5] == [marker]*5,
         other_label=["CEDAR", "MANGO"][i] in answer,
         output_sha256=hashlib.sha256(answer.encode()).hexdigest())


emit(event="start", builds=[check(i) for i in range(2)], depth=depth, rounds=rounds)
with futures.ThreadPoolExecutor(2) as pool:
    for rep in range(rounds):
        groups = [(0,), (1,), (0, 1)]
        for group in (groups if rep % 2 == 0 else groups[::-1]):
            barrier = threading.Barrier(len(group))
            phase = "solo" if len(group) == 1 else "paired"
            jobs = [pool.submit(run, i, phase, rep, barrier) for i in group]
            for job in jobs:
                job.result()
emit(event="done", builds=[check(i) for i in range(2)])
