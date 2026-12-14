"""Private, synthetic field-service report workload against one admitted llama server."""
import argparse
import hashlib
import json
import random
import time
import urllib.request
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("port",type=int)
parser.add_argument("model_file")
parser.add_argument("--prepare", action="store_true")
args = parser.parse_args()
url = "http://127.0.0.1:" + str(args.port)
SIZE = 50000
LIMIT = 3000
CODES = ["LARK-7419", "PINE-3826", "REED-6592"]


def request(route, payload=None):
    req = urllib.request.Request(url+"/"+route,
        None if payload is None else json.dumps(payload).encode(), {"Content-Type":"application/json"})
    return urllib.request.urlopen(req, timeout=900)


def call(route, payload=None):
    with request(route,payload) as resp:
        return json.load(resp)


def check():
    p = call("props")
    slots = call("slots")
    if (Path(p["model_path"]).name != args.model_file or len(slots)!=1
            or slots[0]["is_processing"] or slots[0]["n_ctx"] < SIZE+LIMIT):
        raise RuntimeError("Wrong model, busy server or insufficient capacity")
    return p["build_info"]


def tokens(text):
    return call("tokenize", dict(content=text,add_special=False,parse_special=True))["tokens"]


def records():
    rng = random.Random(214)
    systems = [("cold storage","compressor vibration","inspected belt tension"),
               ("receiving","barcode read errors","replaced scanner cable"),
               ("dispatch","late departures","revised dock assignments"),
               ("inventory","stock count drift","reconciled bin counts"),
               ("packing","label jams","removed adhesive residue"),
               ("returns","duplicate intake","checked ticket identifiers"),
               ("facilities","water usage spike","inspected meter calibration"),
               ("warehouse","delayed replenishment","reviewed shift coverage")]
    text = []
    for i in range(1600):
        team,issue,action = rng.choice(systems)
        status = rng.choice(["awaiting parts","resolved","reopened","monitoring","assigned"])
        text.append(f"Ticket {i+1:04d} | week {i//40+1}, site {rng.choice(['West','North','East','South'])}, {team}. "
                    f"Reported {issue}, affected {rng.randint(1,65)} orders. Team {action}. "
                    f"Downtime {rng.randint(0,140)} minutes. Status: {status}.\n")
    return text


def build():
    lead = "Here is the quarterly operations log for a logistics network. Review the entire archive.\n"
    tail = ("\nWrite the quarterly operations review. Start with the three signed audit codes in chronological order. "
            "Then write all eight departmental chapters (cold storage, receiving, dispatch, inventory, packing, returns, facilities and warehouse). "
            "For EACH department write 500 words with specific ticket IDs, cross-site patterns, unresolved cases, likely causes, "
            "recommended follow-ups, a 30-day plan and success measures. Distinguish observed facts from hypotheses. "
            "Conclude with a prioritised investment plan. Write the complete report now.")
    def render(s):
        return call("apply-template",dict(messages=[dict(role="user",content=lead+s+tail)],
                    chat_template_kwargs=dict(enable_thinking=False)))["prompt"]
    stream = tokens("".join(records()))
    segments = []
    cursor = 0
    for mark,pos in zip(CODES,[2500,25000,47500]):
        end = pos
        while end > cursor and stream[end-1] != newline:
            end -= 1
        if end == cursor:
            raise RuntimeError("Missing record boundary")
        segments.extend(stream[cursor:end])
        segments.extend(tokens("Signed audit code: "+mark+"\n"))
        cursor = end
    segments.extend(stream[cursor:SIZE+50])
    prefix, suffix = render("BOUNDARY_SENTINEL").split("BOUNDARY_SENTINEL")
    head = tokens(prefix)
    final = tokens(suffix)
    cut = SIZE-len(head)-len(final)
    while segments[cut-1]!=newline:
        cut -= 1
    ids = head+segments[:cut]+tokens("\nEnd of log.\n")
    if SIZE-len(ids)-len(final) > 100: raise RuntimeError("Unexpected padding")
    ids += tokens(" .")*(SIZE-len(ids)-len(final))
    ids += final
    if len(ids)!=SIZE:
        raise RuntimeError("Wrong input length")
    return ids


def emit(event, **fields):
    print(json.dumps(dict(event=event,time=time.time(),**fields)),flush=True)


build_id = check()
newline = tokens("\n")[0]
prompt = build()
digest = hashlib.sha256(json.dumps(prompt).encode()).hexdigest()
emit("prepared", model=args.model_file, build=build_id, prompt_n=len(prompt), sha256=digest)
if args.prepare:
    raise SystemExit
check()
start = time.monotonic()
first = None
parts = []
progress = start
with request("completion",dict(prompt=prompt,n_predict=LIMIT,temperature=0,seed=17,
                              stream=True,cache_prompt=False,ignore_eos=False)) as response:
    for line in response:
        if not line.startswith(b"data: ") or line.strip()==b"data: [DONE]":
            continue
        packet = json.loads(line[6:])
        if packet.get("content"):
            now = time.monotonic()
            if first is None:
                first = now-start
                emit("first",seconds=first)
            parts.append(packet["content"])
            if now-progress>30:
                emit("progress",seconds=now-start,pieces=len(parts))
                progress=now
        if packet.get("stop"):
            break
elapsed = time.monotonic()-start
timings=packet["timings"]
text="".join(parts)
emit("completed",timings=timings,elapsed=elapsed,first=first,
     stop_type=packet.get("stop_type"),characters=len(text),
     codes=[text.find(c) for c in CODES],answer_sha256=hashlib.sha256(text.encode()).hexdigest(),
     text=text)
