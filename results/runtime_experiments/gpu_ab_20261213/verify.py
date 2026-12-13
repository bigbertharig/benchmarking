"""Audit native evidence independently of the SSH harness and optional ranking code."""
import json
import math
from pathlib import Path
from statistics import median
import sys

from extract import read, require

ROOT = Path(__file__).resolve().parent
TIERS = ("ram", "peer")
PHASES = ("restore_ms", "decode_ms", "save_ms", "park_ms")


def first_difference(control, replay):
    return next((i for i,(a,b) in enumerate(zip(control,replay),1) if a != b), None)


def pattern(text, marker, repeat, minimum=2):
    if not repeat:
        return text.split("<|")[0].strip() == marker
    # Ignore separator style and a final label cut short by the token limit.
    content = "".join(text.split())
    return len(content) >= minimum*len(marker) and (marker*60).startswith(content)


def audit(row, cfg):
    k = row["key"]
    require(row["model"] == cfg["plans"][k][0] and 0 <= row["cleanup_mib"] <= 32, "model or cleanup")
    require(len(row["control"]) == cfg["tokens"], "incomplete control")
    require(set(row["paths"]) == {x[0] for x in cfg["tests"]}, "missing path")
    marker = cfg["markers"][k]
    result = {}
    for name, tier, chunks in cfg["tests"]:
        tokens, text = [], ""
        prior = 0
        for j,(size,window) in enumerate(zip(chunks,row["paths"][name],strict=True)):
            require(len(window["tokens"]) == size and window["state_bytes"] > prior, "length or state")
            prior = window["state_bytes"]
            phases = PHASES if j < len(chunks)-1 else ("restore_ms","decode_ms","park_ms")
            require(all(math.isfinite(window[p]) and window[p]>0 for p in phases), "bad timing")
            tokens.extend(window["tokens"])
            text += window["text"]
        diff = first_difference(row["control"], tokens)
        # Qwen can emit just one complete six-digit label in an 8-token window.
        correct = (pattern(row["text"], marker, cfg["repeat"])
                   and pattern(text, marker, cfg["repeat"], 1 if len(tokens)==8 else 2))
        result[name] = (diff, correct)
    return result


def report(rows, queue, rank=None):
    seen = set()
    groups = {}
    for row in rows:
        case, k = row["case"], row["key"]
        require((case,k) not in seen, "duplicate")
        seen.add((case,k))
        cfg = queue[case]
        gates = audit(row, cfg)
        for path,(difference,matched) in gates.items():
            # Verify the frozen historical observations, including known failures.
            expected = 29 if (case=="isolate-original" and k=="b" and path.startswith("peer")) else None
            require(difference==expected, f"unexpected token result: {case} {k} {path}")
            require(matched==(case!="extend64"), f"unexpected pattern result: {case} {k} {path}")
        require(cfg["markers"][k] in row["text"].split("<|")[0],"missing code")
        if not case.startswith("cost"):
            print(case, row["model"], "first_diff_and_pattern", gates, "marker_in_control", cfg["markers"][k] in row["text"].split("<|")[0])
            continue
        for name,tier,chunks in cfg["tests"]:
            if tier != "ram":
                continue
            count = chunks[0]
            key = f"ab13:{row['model']}:{cfg['targets'][k]}:{cfg['depth']}:{count}"
            arms = {t:t+str(count) for t in TIERS}
            pair = dict(profile=key, sample=case, cleanup=True,
                        parity=all(gates[tag][0] is None for tag in arms.values()),
                        recall=all(gates[tag][1] for tag in arms.values()))
            for t,tag in arms.items():
                pair[t] = {p:row["paths"][tag][0][p] for p in PHASES}
            groups.setdefault(key,[]).append(pair)
    require(seen == {(n,k) for n,c in queue.items() for k in c["plans"]}, "coverage")
    require(len(groups)==18, "expected 18 matched cost groups")
    for key, pairs in sorted(groups.items()):
        require(len(pairs) == 2, "expected two orders")
        print(key, "quality", all(p["parity"] and p["recall"] for p in pairs),
              "cycle_ms", *[round(median(sum(p[t].values()) for p in pairs)) for t in TIERS],
              end=" ")
        if rank:
            for repark in (False,True):
                decision = rank(pairs,profile=key,repark=repark)
                require(decision["authorized"] is False, "unexpected live authorization")
                print(decision["preference"] or decision["reason"], end=" ")
        print()


if __name__ == "__main__":
    rank = None
    if len(sys.argv)>1:
        sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
        from tier_replay import recommend as rank
    data = read(ROOT/"observations.json")
    queue = read(ROOT/"queue.json")
    terminal = data["terminal"]
    require(terminal["exit"]==0 and terminal["restoration"]=="restored"
            and terminal["results"]==dict.fromkeys(queue,"pass"), "campaign incomplete")
    report(data["rows"], queue, rank)
