#!/usr/bin/env python3
"""Wait for one verified sequence result. Stage updates are opt-in."""
from __future__ import annotations

import argparse
from pathlib import Path
import json
import re

if __package__:
    from . import wait_for_campaign_completion as waiter
else:
    import wait_for_campaign_completion as waiter

ROOT = Path('/mnt/shared/plans/shoulders/benchmarking/results/runtime_experiments/model_loading_sequences')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_id")
    ap.add_argument("--stages", action="store_true", help="also print local per-stage progress")
    ap.add_argument("--timeout", type=int, default=86400)
    ap.add_argument("--after", type=float, help="resume launch time in Unix seconds")
    ap.add_argument("--root", type=Path, default=ROOT)
    args = ap.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", args.run_id):
        ap.error("invalid run ID")
    folder = args.root / args.run_id
    seen = set()

    def progress():
        for path in sorted(folder.glob("*.json")):
            if path.name in {"manifest.json", "terminal.json", "comparison.json", "session_hardware.json"}:
                continue
            try:
                if args.after is not None and path.stat().st_mtime < args.after:
                    continue
            except FileNotFoundError:
                continue
            row = waiter.read_status(path)
            if not isinstance(row, dict) or row.get("status") not in ("passed", "failed"):
                continue
            key = (path.name, row.get("finished_at"))
            if key not in seen:
                seen.add(key)
                print(json.dumps(dict(event="STAGE_FINISHED", run_id=args.run_id,
                                      stage=row.get("id"), status=row["status"])), flush=True)

    command = [str(folder / "terminal.json"), "--kind", "sequence", "--run-id", args.run_id,
               "--timeout", str(args.timeout)]
    if args.after is not None:
        command.extend(["--after", str(args.after)])
    return waiter.main(command, observe=progress if args.stages else None)


if __name__ == "__main__":
    raise SystemExit(main())
