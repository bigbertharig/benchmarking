"""Extract matched restore, decode, save and detach windows from the Pi run."""
import json
import sys
from pathlib import Path


def read(path):
    return json.loads(path.read_text())


def extract_case(base, name, cfg):
    folder = base / "raw" / name
    run = read(folder / "result.json")
    if (folder / "STOP").exists() or (folder / "exit").read_text().strip() != "0":
        raise ValueError(f"{name}: stopped or failed")
    if run["cfg"] != cfg or run["status"] != "pass" or run["exits"] != {"a": 0, "b": 0}:
        raise ValueError(f"{name}: unexpected inputs or process state")
    delta = max(abs(a-b) for a,b in zip(run["cold"], run["after"], strict=True))
    steps = {s["label"]: s["replies"] for s in run["steps"]}
    if len(steps) != len(run["steps"]) or len(steps) != 24:
        raise ValueError(f"{name}: unexpected step sequence")
    for key, plan in cfg["plans"].items():
        def get(label):
            v = steps[label][key]
            if v["ok"] is not True:
                raise ValueError(f"{name}: failed {label}")
            return v
        def answer(v):
            return v["text"].split("<|", 1)[0].strip()
        seed = get("save0")
        control = get("control")
        row = dict(sample=name, model=plan[0], target=cfg["targets"][key],
                   depth=cfg["depth"], pos=cfg["pos"], cleanup_mib=delta,
                   marker=cfg["markers"][key], answer=answer(control),
                   control=control["tokens"], seed_bytes=seed["state_bytes"])
        for tier in ("ram", "peer"):
            restore, decode, save, park, resume, continuation = [
                get(phase + "-" + tier)
                for phase in ("restore", "decode", "save", "park", "resume", "continue")]
            device = "CPU" if tier == "ram" else row["target"]
            if not (restore["device"] == resume["device"] == device
                    and restore["slot"] == seed["slot"] == 0
                    and save["slot"] == resume["slot"] == 1
                    and restore["state_bytes"] == seed["state_bytes"]
                    and resume["state_bytes"] == save["state_bytes"]
                    and restore["extra_used"] == cfg["depth"]
                    and resume["extra_used"] == save["state_used"] == cfg["depth"] + 16
                    and continuation["extra_used"] == cfg["depth"] + 32
                    and park["extra_used"] == 0):
                raise ValueError(f"{name}: wrong device, slot, depth or size")
            row[tier] = dict(restore_ms=restore["ms"], decode_ms=decode["ms"],
                             save_ms=save["ms"], park_ms=park["ms"],
                             resume_ms=resume["ms"], advanced_bytes=save["state_bytes"],
                             answer=answer(decode), first=decode["tokens"],
                             second=continuation["tokens"])
        yield row


def extract(base):
    terminal = read(base / "terminal.json")
    queue = read(base / "queue.json")
    failed = "d32768p90"
    expected = dict.fromkeys(queue, "pass")
    expected[failed] = "fail"
    if (terminal["exit"] != 2 or terminal["restoration"] != "restored"
            or terminal["results"] != expected or terminal["error"] is not None):
        raise ValueError("Expected this specific partial campaign and successful restoration")
    folder = base / "raw" / failed
    run = read(folder / "result.json")
    if (run.get("error") != "second window" or run["cfg"] != queue[failed]
            or (folder / "exit").read_text().strip() != "1"
            or run["cold"] != run["after"] or (folder / "STOP").exists()):
        raise ValueError("Unexpected failure or cleanup")
    failure = dict(sample=failed, error=run["error"], exits=run["exits"], models={})
    steps = {s["label"]: s["replies"] for s in run["steps"]}
    for k in ("a","b"):
        control = steps["control"][k]
        first = steps["decode-peer"][k]
        second = steps["continue-peer"][k]
        failure["models"][k] = dict(control=control["tokens"],
            replay=first["tokens"]+second["tokens"], used=second["extra_used"],
            answer=first["text"].split("<|",1)[0].strip(),
            control_answer=control["text"].split("<|",1)[0].strip(),
            saved=steps["save-peer"][k]["state_bytes"],
            restored=steps["resume-peer"][k]["state_bytes"])
    rows = [row for name, cfg in queue.items() if name != failed
            for row in extract_case(base, name, cfg)]
    return dict(terminal=terminal, failure=failure, rows=rows)


if __name__ == "__main__":
    print(json.dumps(extract(Path(sys.argv[1])), indent=2))
