"""Shared workload dimensions for prospective Benchmarking comparisons."""
import hashlib
import json
from pathlib import Path

PLAN = Path(__file__).resolve().parents[2] / "docs/examples/context_workloads.json"


def load(path=PLAN):
    raw = path.read_bytes()
    data = json.loads(raw)
    if (data.get("schema") != "context-workloads/1" or data.get("unit") != "tokens"
            or data.get("context_includes_output") is not True):
        raise ValueError("invalid context workload units")
    cases = {}
    for row in data["cases"]:
        name = row["name"]
        if (name in cases or not name or any(type(row[k]) is not int or row[k] <= 0
                for k in ("window", "prompt", "output_cap"))
                or row["window"] != row["prompt"] + row["output_cap"]):
            raise ValueError(f"invalid context workload: {name}")
        cases[name] = row
    if not cases:
        raise ValueError("empty workload ladder")
    return cases, hashlib.sha256(raw).hexdigest()


def capacity_windows(limit):
    cases, _ = load()
    windows = sorted({r["window"] for r in cases.values()
                      if r["group"] in {"screen", "routine", "extended", "capacity"} and r["window"] <= limit})
    if not windows:
        raise ValueError("context cap below the smallest standard window")
    return windows


def parameters(name, cases, digest):
    if not isinstance(name, str) or name not in cases:
        raise ValueError(f"unknown context workload: {name}")
    row = cases[name]
    return dict(workload=name, window=row["window"], prompt=row["prompt"],
                output_cap=row["output_cap"], workload_sha256=digest)
