#!/usr/bin/env python3
"""Inventory experiment manifests locally. No GPU discovery or execution."""
import argparse
from collections import Counter
import json
from pathlib import Path

if __package__:
    from .compile_experiment import compile_experiment
    from .experiment_identity import missing_scripts
else:
    from compile_experiment import compile_experiment
    from experiment_identity import missing_scripts


def audit(root):
    rows = []
    for path in sorted((root / "campaigns").rglob("*.json")):
        raw = path.read_bytes()
        data = json.loads(raw)
        if not isinstance(data, dict):
            continue
        version = data.get("schema")
        if version == 3 and "cases" in data:
            data = compile_experiment(data, raw)
        elif not ((version == 1 and "stages" in data) or (version == 2 and "cases" in data)):
            continue
        stages = [{**data.get("defaults", {}), **case}
                  for case in data.get("stages", data.get("cases", []))]
        ready = [s for s in stages if s.get("state") == "ready"]
        missing = sorted({p for stage in ready for p in missing_scripts(root, stage)})
        rows.append(dict(path=path.relative_to(root).as_posix(), schema=version, cases=len(stages),
                         ready=len(ready), traced=sum(bool(s.get("trace")) for s in ready),
                         pinned=sum(bool(s.get("provenance", {}).get("inputs")) for s in ready),
                         missing_scripts=missing))
    return dict(schema="experiment-inventory/1", manifests=len(rows),
                cases=sum(r["cases"] for r in rows), ready=sum(r["ready"] for r in rows),
                traced=sum(r["traced"] for r in rows), pinned=sum(r["pinned"] for r in rows),
                missing_launchers=sum(bool(r["missing_scripts"]) for r in rows),
                by_schema=dict(Counter(r["schema"] for r in rows)), rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    report = audit(Path(__file__).resolve().parents[2])
    if not args.details:
        del report["rows"]
    print(json.dumps(report, indent=2))
