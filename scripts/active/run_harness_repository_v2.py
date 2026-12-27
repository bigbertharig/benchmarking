#!/usr/bin/env python3
"""Run the pinned high-freedom 64K repository investigation arm.

The private frozen fixture and research modules are operator inputs. This
runner writes private per-task receipts to an explicitly selected folder;
`export_harness_repository_v2.py` performs replay, grading, and sanitization.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import urllib.request
import uuid

import research_review as review
import score_research_review as score
from harness_review_timing import timed_review


CORPUS_SHA256 = "6acb597bd74fe2e61282ac12928e0884e4d4da430cf54ebe392ef88ba3ab4adb"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("gpu")
    parser.add_argument("output", type=Path)
    parser.add_argument("--profile", default="default")
    parser.add_argument("--stream-timing", action="store_true", help="Use structured streaming and record turn timings")
    parser.add_argument("--fixture-root", type=Path, default=Path("/data/bench-staging/harness64-1217b"))
    args = parser.parse_args()

    root = args.fixture_root.resolve()
    index = review.Tools(root)
    index.wide = True
    if index.files != json.loads((root / "paths.json").read_text(encoding="utf-8")):
        raise SystemExit("fixture path identity mismatch")
    if hashlib.sha256((root / "corpus.sqlite").read_bytes()).hexdigest() != CORPUS_SHA256:
        raise SystemExit("fixture corpus identity mismatch")
    tasks = [
        dict(task, domain="repository" if task["id"].startswith("G") else "privacy")
        for task in json.loads((root.parent / "blind64-1217" / "tasks.json").read_text(encoding="utf-8"))
        if task["type"] == "claim"
    ]
    expected = {f"{prefix}{number:02d}" for prefix in "GS" for number in range(1, 13)}
    if {task["id"] for task in tasks} != expected:
        raise SystemExit("frozen task identity mismatch")

    args.output.mkdir(parents=True, exist_ok=True)
    owner = "review64-v2-" + uuid.uuid4().hex[:12]
    review.FINALISTS[args.model] = 512
    review.PROFILES[args.model] = {"max_tokens": 8192, "final_tokens": 8192}
    load = None
    try:
        load = review.base.rigctl(
            "load-model", args.model, "--gpus", args.gpu, "--ctx", "65536",
            "--use", "benchmark", "--profile", args.profile, "--owner", owner,
            "--wait", "900", "--json",
        )
        review.base.save(args.output / f"{owner}-load.json", load)
        expected_gpus = [int(gpu) for gpu in args.gpu.split(",")]
        if not (load["state"] == "ready" and load["model"] == args.model
                and load["ctx"] == 65536 and load["gpus"] == expected_gpus):
            raise RuntimeError("unexpected managed load")
        port = int(load["port"])
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/models", timeout=15) as response:
            runtime_model = json.load(response)["data"][0]["id"]
        def open_stream(body):
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/chat/completions",
                data=json.dumps(body).encode(), headers={"Content-Type": "application/json"},
            )
            return urllib.request.urlopen(request, timeout=600)

        print(args.model, runtime_model, flush=True)
        for task in tasks:
            destination = args.output / f"{task['id']}.json"
            if destination.exists():
                record = json.loads(destination.read_text(encoding="utf-8"))
                if record["model"] != args.model or record["task"] != task:
                    raise RuntimeError(f"stale receipt identity: {destination}")
                if any(("benchmark_timing" in event["usage"]) != args.stream_timing
                       for event in record["events"]):
                    raise RuntimeError(f"timing mode mismatch: {destination}")
            else:
                if args.stream_timing:
                    result = timed_review(review, index, task, args.model, runtime_model, open_stream)
                else:
                    result = review.worker(index, task, port, runtime_model, args.model)
                record = dict(model=args.model, **result)
                review.base.save(destination, record)
            score.replay(index, task, args.model, record)
            print(args.model, task["id"], len(record["events"]), bool(record["final"]), flush=True)
    finally:
        cleanup = review.base.rigctl("cancel-owner", owner, "--reason", "64K repository-v2 trial ended")
        review.base.save(args.output / f"{owner}-cleanup.json", cleanup)
        index.corpus.close()
        if cleanup["errors"] or (load and load["lease"] not in cleanup["leases_released"]):
            raise RuntimeError("managed cleanup failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
