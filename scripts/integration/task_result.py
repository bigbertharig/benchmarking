"""Publish one unambiguous scored measurement for a completed campaign."""
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "active"))
from benchmark_records import validate_record

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9:._-]{0,95}")
METRICS = {
    "mmlu_pro_flexible": ("MMLU-Pro", "exact_match,flexible-extract", "flexible-extract"),
    "gsm8k_flexible": ("GSM8K", "exact_match,flexible-extract", "flexible-extract"),
    "bbh_flexible": ("BBH", "exact_match,flexible-extract", "flexible-extract"),
    "drop_flexible": ("DROP", "answer_contained", "answer_contained"),
}


def valid(row):
    validate_record(row)
    return (row["status"] == "success" and row["run_class"] in ("validated", "full")
            and row["format_compatibility"] == "compatible"
            and row.get("extractor_failure_count") == 0
            and row["efficiency"].get("failed_request_count") == 0
            and row["efficiency"].get("timeout_count") == 0
            and row["metric"] == METRICS[row["test_id"]][1]
            and type(row["sample_count"]) is int and 0 < row["sample_count"] <= 1000000
            and type(row["score"]) in (int, float) and 0 <= row["score"] <= 1)


def comparable(row):
    rt = row["runtime"]
    return (row["model"], row["test_id"], row["sample_count"], row["metric"], row["methodology"],
            rt["config"], rt.get("hardware_id"), rt.get("image"))


def runtime_key(block):
    runtime = block.get("runtime_identity") or {}
    values = tuple(runtime.get(k) for k in ("observed", "gpus", "ctx", "backend", "image", "profile"))
    return values if all(values) else None


def result(query, history, records):
    group, run = query["group"], query["task_id"]
    folder = history / group / run
    status = json.loads((folder / "status.json").read_text())
    if (len(status["blocks"]) != 1 or status["status"] != "completed"
            or status["campaign"] != group or status["run_id"] != run):
        return None
    block = next(iter(status["blocks"]))
    prefix = f"campaign_{block}_"
    local = folder / "model_benchmark_records.jsonl"
    source = local if local.is_file() else records
    if not source:
        return None
    found, prior = [], []
    with Path(source).open() as rows:
        for line in rows:
            if prefix not in line:
                continue
            row = json.loads(line)
            if row.get("test_id") not in METRICS or not row.get("suite", "").startswith(prefix):
                continue
            if row["suite"] == prefix + run:
                found.append(row)
            else:
                prior.append(row)
    if len(found) != 1 or not valid(found[0]):
        return None
    row = found[0]
    method = row["methodology"]
    label = method["comparison_group"]
    if not all(ID.fullmatch(v) for v in (row["model"], label)):
        return None
    previous = None
    current_key = runtime_key(status["blocks"][block])
    for other in sorted(prior, key=lambda r: r["run_at"], reverse=True):
        old_id = other["suite"][len(prefix):]
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", old_id):
            continue
        if (other["run_at"] >= row["run_at"] or not valid(other)
                or comparable(other) != comparable(row)):
            continue
        old = history / group / old_id / "status.json"
        if current_key and old.is_file() and old.resolve() == history.resolve() / group / old_id / "status.json":
            past = json.loads(old.read_text())
            if (past.get("status") == "completed" and past.get("run_id") == old_id
                    and past.get("campaign") == group and set(past["blocks"]) == {block}
                    and runtime_key(past["blocks"][block]) == current_key):
                previous = other["score"]
                break
    thinking = row["runtime"]["config"].get("enable_thinking")
    name, _, metric = METRICS[row["test_id"]]
    return dict(query, schema="task-result/1", model=row["model"], benchmark=name,
                metric=metric, methodology=label, samples=row["sample_count"], score=row["score"],
                thinking="off" if thinking is False else "on" if thinking is True else "default",
                validation="validated", qualification="not_assessed", previous_score=previous)
