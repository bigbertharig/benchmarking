"""Reduce raw SSH campaign files to timing, state and synthetic correctness evidence."""
from pathlib import Path
import json
import sys


def read(path):
    return json.loads(path.read_text())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def extract_case(root, name, cfg):
    base = root / "raw" / name
    run = read(base / "result.json")
    require(run["status"] == "pass" and run["cfg"] == cfg, name)
    require((base / "exit").read_text().strip() == "0" and not (base / "STOP").exists(), name)
    require(run["exits"] == dict.fromkeys(cfg["plans"], 0), name)
    steps = {s["label"]: s["replies"] for s in run["steps"]}
    require(len(steps) == len(run["steps"]), "duplicate steps")
    cleanup = max(abs(x-y) for x,y in zip(run["after"], run["cold"], strict=True))
    for k, plan in cfg["plans"].items():
        def get(label):
            v = steps[label][k]
            require(v["ok"], label)
            return v
        seed = get("seed")
        control = get("control")
        require(get("load-"+k)["trained"] >= cfg["ctx"] and seed["state_used"] == cfg["depth"], name)
        paths = {}
        for tag, tier, chunks in cfg["tests"]:
            target = {"local":"DEFAULT", "peer":cfg["targets"][k], "ram":"CPU"}[tier]
            snapshot = seed["state_bytes"]
            offset = 0
            paths[tag] = []
            for j, size in enumerate(chunks):
                step = tag + "-" + str(j)
                restored = get(step+"-restore")
                decoded = get(step+"-decode")
                detached = get(step+"-detach")
                require(restored["slot"] == (cfg.get("slot", 1) if j else 0), step)
                require(restored["device"] == target and restored["extra_used"] == cfg["depth"]+offset, step)
                require(restored["state_bytes"] == snapshot > 0 and detached["extra_used"] == 0, step)
                offset += size
                require(decoded["extra_used"] == cfg["depth"]+offset and len(decoded["tokens"]) == size, step)
                row = dict(restore_ms=restored["ms"], decode_ms=decoded["ms"], park_ms=detached["ms"],
                           tokens=decoded["tokens"], text=decoded["text"], state_bytes=snapshot)
                if j+1 < len(chunks):
                    advanced = get(step+"-save")
                    require(advanced["state_used"] == cfg["depth"]+offset, step)
                    row["save_ms"] = advanced["ms"]
                    snapshot = advanced["state_bytes"]
                paths[tag].append(row)
        yield dict(case=name, key=k, model=plan[0], cleanup_mib=cleanup,
                   control=control["tokens"], text=control["text"], paths=paths)


def extract(root):
    queue = read(root/"queue.json")
    terminal = read(root/"terminal.json")
    require(terminal["exit"] == 0 and terminal["restoration"] == "restored"
            and terminal["results"] == dict.fromkeys(queue, "pass"), "incomplete run")
    return dict(terminal=terminal, rows=[r for n,c in queue.items() for r in extract_case(root,n,c)])


if __name__ == "__main__":
    print(json.dumps(extract(Path(sys.argv[1])), separators=(",", ":")))
