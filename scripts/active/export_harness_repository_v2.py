#!/usr/bin/env python3
"""Export a sanitized, policy-pinned Harness repository-review receipt.

Run this beside the private frozen fixtures after the managed model load has
been cleaned up. The scorer and research adapter are imported from the
operator-supplied PYTHONPATH; their actual file digests are recorded.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import research_review as review
import score_research_review as score
from harness_review_timing import timing_details


POLICY_V2 = {
    "rounds": 24,
    "batch_size": 3,
    "page_chars": 19200,
    "max_pages": 2,
    "max_calls": 96,
    "evidence_chars": 65536,
    "max_tokens": 8192,
    "final_tokens": 8192,
    "repair_attempts": 1,
    "stall_rounds": 3,
    "timeout_s": 3600,
    "context_tokens": 65536,
    "round_chars": 19200,
    "policy_version": 2,
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--metrics", type=Path, help="Export sanitized task and per-turn timing details")
    parser.add_argument("--profile", default="default")
    parser.add_argument("--fixture-root", type=Path, default=Path("/data/bench-staging/harness64-1217b"))
    parser.add_argument(
        "--answer-key",
        type=Path,
        default=Path("/mnt/shared/analyzer-runs/brokers-26930d3-DLRBuU/cases.json"),
    )
    args = parser.parse_args()

    fixture = args.fixture_root.resolve()
    task_file = fixture.parent / "blind64-1217" / "tasks.json"
    if digest(args.answer_key) != "4969222ddc2e949ac427ed065d79a171da3ace7548affae2c3be9a58863051c2":
        raise SystemExit("answer-key identity mismatch")
    keys = {item["id"]: item for item in json.loads(args.answer_key.read_text(encoding="utf-8"))}
    tasks = {
        task["id"]: dict(task, domain="repository" if task["id"].startswith("G") else "privacy")
        for task in json.loads(task_file.read_text(encoding="utf-8"))
        if task["type"] == "claim"
    }
    expected = {f"{prefix}{number:02d}" for prefix in "GS" for number in range(1, 13)}
    if set(tasks) != expected:
        raise SystemExit("frozen task identity mismatch")

    index = review.Tools(fixture)
    index.wide = True
    if index.files != json.loads((fixture / "paths.json").read_text(encoding="utf-8")):
        raise SystemExit("fixture path identity mismatch")
    review.FINALISTS[args.model] = 512
    review.PROFILES[args.model] = {"max_tokens": 8192, "final_tokens": 8192}

    loads = []
    for path in sorted(args.folder.glob("*-load.json")):
        load = json.loads(path.read_text(encoding="utf-8"))
        cleanup_path = path.with_name(path.name.replace("-load", "-cleanup"))
        cleanup = json.loads(cleanup_path.read_text(encoding="utf-8"))
        if not (
            load["state"] == "ready"
            and load["model"] == args.model
            and load["estimate"]["registry_profile"] == args.profile
            and load["ctx"] == 65536
            and load["estimate"]["use"] == "benchmark"
            and not cleanup["errors"]
            and load["lease"] in cleanup["leases_released"]
            and load["profile"] in cleanup["profiles_unloaded"]
        ):
            raise SystemExit("unverified load or cleanup")
        loads.append(
            {
                "profile": args.profile,
                "gpus": load["gpus"],
                "context": load["ctx"],
                "released": True,
                "unloaded": True,
                "errors": [],
            }
        )
    if not loads:
        raise SystemExit("missing managed load receipt")

    grades: dict[str, dict[str, object]] = {}
    details = []
    policy = dict(POLICY_V2, model=args.model)
    try:
        for path in sorted(args.folder.glob("[GS][0-9][0-9].json")):
            record = json.loads(path.read_text(encoding="utf-8"))
            task = tasks[path.stem]
            if record["task"] != task or record["model"] != args.model or record["policy"] != policy:
                raise SystemExit(f"receipt identity or policy mismatch: {path.name}")
            score.replay(index, task, args.model, record)
            row = score.row_for(index, args.model, task, record, keys, "64k")
            grades[path.stem] = {
                key: row[key]
                for key in "accepted correct covered seen_evidence grounded peak_total cutoffs".split()
            }
            grades[path.stem]["receipt_sha256"] = digest(path)
            details.append(
                {
                    key: row[key]
                    for key in "task domain calls searches seconds correct found grounded cutoffs peak_total accepted reason".split()
                }
            )
            if args.metrics:
                details[-1].update(timing_details(record))
    finally:
        index.corpus.close()
    if set(grades) != expected:
        raise SystemExit("incomplete repository review")

    data = {
        "schema": "harness-repository/2",
        "model": args.model,
        "context": 65536,
        "fixture": "26930d3",
        "tasks_sha256": digest(task_file),
        "corpus_sha256": digest(fixture / "corpus.sqlite"),
        "research_sha256": digest(Path(review.__file__).resolve()),
        "scorer_sha256": digest(Path(score.__file__).resolve()),
        "policy": policy,
        "grades": grades,
        "loads": loads,
    }
    save(args.output, data)
    if args.metrics:
        save(args.metrics, details)
    totals = {
        key: round(sum(item[key] for item in details), 2)
        for key in ("accepted", "correct", "found", "grounded", "seconds", "cutoffs")
    }
    print(json.dumps({"model": args.model, "tasks": len(grades), "totals": totals}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
