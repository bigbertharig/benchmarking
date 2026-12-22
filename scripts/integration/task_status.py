"""Serve one bounded task-status/1 request on a local systemd connection."""
import json
import os
from pathlib import Path
import re
import sys

if __package__:
    from .wait_for_campaign_completion import TERMINAL
else:
    from wait_for_campaign_completion import TERMINAL

HISTORY = Path(os.environ.get("CAMPAIGN_SHARED_ROOT", "/mnt/shared")) / "logs/benchmarks/campaigns/history"
FIELDS = {"schema", "producer", "group", "task_id"}
LIMIT = 1024


def snapshot(request, history=HISTORY):
    if (not isinstance(request, dict) or set(request) != FIELDS
            or request["schema"] != "task-status-request/1" or request["producer"] != "benchmarking"
            or not all(isinstance(request[k], str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", request[k])
                       for k in ("group", "task_id"))):
        raise ValueError("invalid request")
    reply = {**request, "schema": "task-status/1", "state": "pending", "completed": 0, "total": 0}
    group, run = request["group"], request["task_id"]
    path = history / group / run / "status.json"
    try:
        if path.resolve() != history.resolve() / group / run / "status.json":
            raise ValueError("redirected path")
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
            raw = f.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError("oversized status")
        data = json.loads(raw)
    except FileNotFoundError:
        return reply
    if not isinstance(data, dict) or data.get("campaign") != group or data.get("run_id") != run:
        raise ValueError("wrong task")
    if data.get("status") not in TERMINAL:
        return reply
    blocks = data["blocks"]
    if not isinstance(blocks, dict) or not all(isinstance(b, dict) and isinstance(b.get("status"), str)
                                               for b in blocks.values()):
        raise ValueError("invalid blocks")
    done = sum(b["status"] == "completed" for b in blocks.values())
    state = {"completed": "completed", "completed_with_failures": "partial",
             "interrupted": "interrupted"}.get(data["status"], "failed")
    if state == "completed" and (not blocks or done != len(blocks)):
        raise ValueError("inconsistent success")
    return dict(reply, state=state, completed=done, total=len(blocks))


def respond(request, history=HISTORY, records=None):
    if isinstance(request, dict) and request.get("schema") == "task-result-request/1":
        status = snapshot(dict(request, schema="task-status-request/1"), history)
        if status["state"] == "completed":
            if __package__:
                from .task_result import result
            else:
                from task_result import result
            return result(request, history, records)
        return None
    return snapshot(request, history)


def serve(source, sink):
    line = source.readline(LIMIT + 1)
    if len(line) > LIMIT or not line.endswith(b"\n"):
        return
    try:
        reply = respond(json.loads(line), records=os.getenv("BENCHMARK_PUBLICATION_RECORDS"))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, RuntimeError):
        return  # No receipt contents or exception text on the wire.
    if reply:
        data = json.dumps(reply, separators=(",", ":")).encode() + b"\n"
        if len(data) <= LIMIT:
            sink.write(data)


if __name__ == "__main__":
    serve(sys.stdin.buffer, sys.stdout.buffer)
