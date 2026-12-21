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
