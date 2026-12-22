"""The producer has no dependency on a Gateway install or chat database."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from scripts.integration.task_status import snapshot

QUERY = {"schema": "task-status-request/1", "producer": "benchmarking", "group": "test", "task_id": "r1"}


@pytest.mark.parametrize("status,expected", [
    ("completed", "completed"), ("completed_with_failures", "partial"), ("interrupted", "interrupted"),
    ("thermal_aborted", "failed"), ("telemetry_aborted", "failed"), ("running", "pending")])
def test_only_status_and_counts_leave_the_producer(tmp_path, status, expected):
    path = tmp_path / "logs/benchmarks/campaigns/history/test/r1/status.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"campaign": "test", "run_id": "r1", "status": status,
                                "blocks": {"private": {"status": "completed", "log_path": "/private"}},
                                "error": "untrusted free text"}))
    program = Path(__file__).resolve().parents[1] / "scripts/integration/task_status.py"
    output = subprocess.check_output([sys.executable, str(program)], cwd=tmp_path,
                                     env={**os.environ, "CAMPAIGN_SHARED_ROOT": str(tmp_path)},
                                     input=(json.dumps(QUERY) + "\n").encode())
    count = 0 if expected == "pending" else 1
    assert json.loads(output) == dict(QUERY, schema="task-status/1", state=expected, completed=count, total=count)
    assert len(output) <= 1024


@pytest.mark.parametrize("change", [{"group": ".."}, {"task_id": "/private"}, {"schema": "bad"},
                                    {"producer": "other"}, {"path": "invalid"}, {"group": None}])
def test_closed_request(tmp_path, change):
    with pytest.raises(ValueError):
        snapshot({**QUERY, **change}, tmp_path)


def test_missing_mismatched_and_redirected(tmp_path):
    assert snapshot(QUERY, tmp_path)["state"] == "pending"
    path = tmp_path / "test/r1/status.json"
    path.parent.mkdir(parents=True)
    path.write_text('{"campaign":"test","run_id":"wrong"}')
    with pytest.raises(ValueError):
        snapshot(QUERY, tmp_path)
    path.rename(tmp_path / "private")
    path.symlink_to(tmp_path / "private")
    with pytest.raises(ValueError):
        snapshot(QUERY, tmp_path)


def test_scored_bundle_with_matched_baseline(tmp_path):
    from scripts.integration.task_status import respond
    q = dict(QUERY, schema="task-result-request/1")
    records = tmp_path / "records.jsonl"
    rows = []
    for i, run in enumerate(["old", "r1"]):
        folder = tmp_path / "test" / run
        folder.mkdir(parents=True)
        identity = dict(observed="model", gpus=[0], ctx=65536, backend="llama", image="v1", profile="p")
        (folder / "status.json").write_text(json.dumps(dict(
            campaign="test", run_id=run, status="completed",
            blocks={"block": dict(status="completed", runtime_identity=identity)})))
        rows.append(dict(schema_version=3, suite="campaign_block_" + run, model="demo:27b",
                         test_id="mmlu_pro_flexible", score=[.8, .75][i], sample_count=280,
                         run_class="validated", run_at=f"2026-12-2{i}T00:00:00Z", run_id=run,
                         metric="exact_match,flexible-extract", format_compatibility="compatible",
                         extractor_failure_count=0, status="success",
                         methodology=dict(id="lm-eval", version="2", comparison_group="extract-v2"),
                         runtime=dict(config=dict(enable_thinking=False)),
                         efficiency=dict(failed_request_count=0, timeout_count=0)))

    def get():
        records.write_text("\n".join(map(json.dumps, rows)))
        return respond(q, tmp_path, records)

    assert get() == dict(q, schema="task-result/1", model="demo:27b", benchmark="MMLU-Pro",
                         metric="flexible-extract", methodology="extract-v2", samples=280, score=.75,
                         thinking="off", qualification="not_assessed", validation="validated", previous_score=.8)
    rows[0]["runtime"]["config"]["enable_thinking"] = True
    assert get()["previous_score"] is None
    rows[1]["efficiency"]["timeout_count"] = 1
    assert get() is None
    rows[1]["efficiency"]["timeout_count"] = 0
    rows.append(rows[1])
    assert get() is None
