#!/usr/bin/env python3
"""Reproducible single-slot throughput samples using the managed capacity loader."""
import argparse
import hashlib
import json
from pathlib import Path
import signal
import time
import uuid

from native_slot_capacity import parse_gpus
from capacity_run import card_details, load_args, post, rigctl

ROOT = Path(__file__).resolve().parents[2]


def measure(port, case, trial):
    # Raw token IDs avoid model-specific chat template length and padding drift.
    text = f"Benchmark trial {trial}. " + "".join(
        f"Section {i}. A database index stores keys and references to records. "
        f"The page has {i % 71} entries. Describe cache locality and disk reads.\n"
        for i in range(case["prompt"] // 16 + 20))
    tokens = post(port, "/tokenize", {"content": text, "add_special": True}, 120)["tokens"]
    prompt = tokens[:case["prompt"]]
    if len(prompt) != case["prompt"]:
        raise ValueError("insufficient prompt tokens")
    start = time.monotonic()
    result = post(port, "/completion", dict(prompt=prompt, n_predict=case["output_cap"],
                  temperature=0, cache_prompt=False, ignore_eos=True, seed=trial), 7200)
    elapsed = time.monotonic() - start
    t = result["timings"]
    return dict(trial=trial, wall_s=elapsed, prompt_sha256=hashlib.sha256(
        json.dumps(prompt).encode()).hexdigest(), truncated=result.get("truncated"),
        **{k: t[k] for k in ("prompt_n", "prompt_ms", "predicted_n", "predicted_ms")})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("out", type=Path)
    parser.add_argument("--profile", default="default")
    parser.add_argument("--gpus", type=parse_gpus, default=[0])
    parser.add_argument("--repeats", type=int, default=2)
    args = parser.parse_args()
    if args.repeats < 2:
        parser.error("use at least two repetitions")
    cases = json.loads((ROOT / "docs/examples/context_workloads.json").read_text())["cases"]
    case = next(c for c in cases if c["name"] == "window-64k-fixed")
    owner = "speed64-" + uuid.uuid4().hex[:16]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.touch(exist_ok=False)
    record = dict(schema="runtime-speed/1", model=args.model, profile=args.profile, case=case,
                  owner=owner, samples=[], started=time.time(), gpus=args.gpus)
    def save():
        args.out.write_text(json.dumps(record, indent=2, allow_nan=False) + "\n")
    def stop(*_):
        raise SystemExit(143)
    signal.signal(signal.SIGTERM, stop)
    loaded = {}
    try:
        command = load_args(args.model, args.gpus, case["window"], owner, None)
        command[command.index("--profile")+1] = args.profile
        rc, loaded = rigctl(*command)
        record.update(load=loaded, load_s=time.time()-record["started"])
        save()
        if (rc or loaded.get("state") != "ready" or loaded["ctx"] != case["window"]
                or loaded["model"] != args.model or loaded["gpus"] != args.gpus
                or loaded["estimate"]["parallel"] != 1):
            raise RuntimeError("wrong load or failed admission")
        record["devices"] = [card["name"] for card in card_details(args.gpus)]
        for i in range(args.repeats):
            sample = measure(int(loaded["port"]), case, i)
            record["samples"].append(sample)
            save()
            print(args.model, sample, flush=True)
    except BaseException as exc:
        record["error"] = type(exc).__name__
        raise
    finally:
        rc, cleanup = rigctl("cancel-owner", owner, "--reason", "throughput test finished", timeout=900)
        record.update(cleanup=cleanup, cleanup_rc=rc, finished=time.time())
        save()
        if rc or cleanup.get("errors") or loaded.get("lease") not in cleanup.get("leases_released", []):
            raise RuntimeError("inspect managed release")


if __name__ == "__main__":
    main()
