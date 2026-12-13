"""Compare the same four requests at three arrival widths per single-slot server."""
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


LABELS = ["MANGO", "CEDAR", "RIVER", "PANDA", "LEMON", "CORAL", "TIGER", "PLUTO"]


def run(i, phase, rep, barrier, number, build):
    # Use identical prompts per repetition and verify cache counters.
    tag = hashlib.sha256(f"{rep}-{depth}-{i}-{number}".encode()).hexdigest()[:12]
    marker = LABELS[4*i+number]
    prompt = f"{tag} Record label: {marker}. Ignore the following notes." + " blue" * depth
    prompt += " Repeat the original record label in uppercase separated by spaces 60 times. No explanation."
    body = dict(model="local", messages=[dict(role="user", content=prompt)],
                max_tokens=32, stream=True, temperature=0, seed=17, cache_prompt=False,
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
    return dict(event="trial", number=number, model=expected[i], build=build, lane=i, phase=phase, rep=rep,
         start=start, first=first, last=last, end=end, elapsed=end-start, depth=depth, timings=timings,
         prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
         exact_prefix=answer.strip().split()[:5] == [marker]*5,
         other_label=any(m in answer for m in LABELS if m != marker),
         output_sha256=hashlib.sha256(answer.encode()).hexdigest())


emit(event="start", builds=[check(i) for i in range(2)], depth=depth, rounds=rounds)
with futures.ThreadPoolExecutor(8) as pool:
    for rep in range(rounds):
        for width in ([1,2,4] if rep%2==0 else [4,2,1]):
            for base in range(0,4,width):
                builds = [check(i) for i in range(2)]
                barrier = threading.Barrier(width*2)
                jobs = [pool.submit(run,i,width,rep,barrier,n,builds[i])
                        for i in range(2) for n in range(base,base+width)]
                for job in jobs:
                    emit(**job.result())
emit(event="done", builds=[check(i) for i in range(2)])
