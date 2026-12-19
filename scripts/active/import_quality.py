"""Import reviewed Phase 9A results without treating job timings as speed evidence."""
import argparse
import json
import math
from pathlib import Path
from benchmark_records import validate_record, BenchmarkFileLock
from export_model_library import KEY_TESTS, ROOT

def merge(path, records):
    accepted = []
    known = json.loads((ROOT / "model_registry.json").read_text())["models"]
    with BenchmarkFileLock(str(path) + ".lock"):
        seen = {}
        for line in path.read_text().splitlines():
            row = json.loads(line)
            seen[(row.get("run_id"),row.get("model"),row.get("test_id"))] = row
        for row in records:
            if row["test_id"] not in dict(KEY_TESTS).values() or row["status"] != "success":
                continue
            validate_record(row)
            if row["model"] not in known or not 0 <= row["score"] <= 1 or not math.isfinite(row["score"]):
                raise ValueError("unregistered model or invalid quality score")
            key = row["run_id"], row["model"], row["test_id"]
            if key in seen:
                if seen[key] != row:
                    raise ValueError(f"conflicting result {key}")
                continue
            seen[key] = row
            accepted.append(row)
        if accepted:
            with path.open("a") as stream:
                stream.write("".join(json.dumps(r,sort_keys=True)+"\n" for r in accepted))
    return len(accepted)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    args = parser.parse_args()
    state = json.loads((args.campaign / "campaign_state.json").read_text())
    if state["status"] != "completed" or state["run_id"] != args.campaign.name:
        parser.error("requires a completed campaign in its run directory")
    rows = [json.loads(line) for line in (args.campaign / "model_benchmark_records.jsonl").read_text().splitlines()]
    for row in rows:
        if state["run_id"] not in row["suite"]:
            parser.error("ledger contains a different campaign")
    print("Added", merge(ROOT / "results/model_benchmark_records.jsonl", rows))
