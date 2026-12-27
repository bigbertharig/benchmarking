#!/usr/bin/env python3
"""Wait for a managed benchmark campaign's terminal status without polling the rig.

The campaign writes status.json with an atomic rename. Linux inotify wakes this
process on that rename; a bounded fallback read covers filesystems that do not
forward inotify events. Exit 0 only when every campaign block completed.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import select
import time
import sys
from datetime import datetime, timezone
from pathlib import Path

IN_CLOSE_WRITE = 0x00000008
IN_MOVED_TO = 0x00000080
IN_CREATE = 0x00000100
TERMINAL = {"completed", "completed_with_failures", "failed", "interrupted", "thermal_aborted", "telemetry_aborted"}


def read_status(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def campaign_counts(state):
    blocks = state.get("blocks")
    if not isinstance(blocks, dict) or not all(
            isinstance(row, dict) and isinstance(row.get("status"), str) for row in blocks.values()):
        raise ValueError("invalid blocks")
    done = sum(row["status"] == "completed" for row in blocks.values())
    if state.get("status") == "completed" and (not blocks or done != len(blocks)):
        raise ValueError("inconsistent success")
    return done, len(blocks)


def alert(path: Path, state: dict) -> int:
    done, total = campaign_counts(state)
    blocks = state["blocks"]
    result = {
        "event": "CAMPAIGN_COMPLETION_ALERT",
        "campaign": state.get("campaign"),
        "run_id": state.get("run_id"),
        "status": state.get("status"),
        "completed_blocks": done,
        "total_blocks": total,
        "failed_blocks": [name for name, x in blocks.items() if x.get("status") == "failed"],
        "observed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "receipt": str(path),
    }
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0 if state.get("status") == "completed" else 1



def alert_capacity(path: Path, state: dict) -> int:
    ok = not state.get("error") and state.get("fits") is not False and bool(state.get("load")) and bool(state.get("short_probe"))
    result = {
        "event": "CAPACITY_COMPLETION_ALERT",
        "model": state.get("model"),
        "status": "completed" if ok else "failed",
        "context": (state.get("plan") or {}).get("ctx"),
        "gpus": state.get("cards"),
        "depth_probes": len(state.get("depth_probes") or []),
        "error": state.get("error"),
        "observed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "receipt": str(path),
    }
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0 if ok else 1

def alert_terminal(path: Path, state: dict) -> int:
    ok = state.get("status") == "passed"
    result = {"event": "BENCHMARK_TERMINAL_ALERT", "status": state.get("status"),
              "model": state.get("model"), "modes": {name: row.get("status")
              for name, row in (state.get("modes") or {}).items()},
              "observed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "receipt": str(path)}
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("status", type=Path, help="campaign history/<name>/<run-id>/status.json")
    ap.add_argument("--kind", choices=("campaign", "capacity", "terminal", "flash"), default="campaign")
    ap.add_argument("--run-id", help="Require a matching receipt ID. Mandatory for flash.")
    ap.add_argument("--legacy-depth", action="store_true", help="Audit old Flash fixtures within 128 tokens")
    ap.add_argument("--timeout", type=int, default=86400, help="Wall seconds before exit 124")
    ap.add_argument("--fallback-seconds", type=int, default=60)
    args = ap.parse_args()
    if min(args.fallback_seconds, args.timeout) < 1:
        ap.error("intervals must be positive")
    if args.kind == "flash" and not args.run_id:
        ap.error("flash requires --run-id")
    if args.legacy_depth and args.kind != "flash":
        ap.error("--legacy-depth requires flash")
    path = args.status.resolve()
    deadline = time.monotonic() + args.timeout
    fd = -1
    try:
        while True:
            if fd < 0 and sys.platform.startswith("linux") and path.parent.is_dir():
                libc = ctypes.CDLL(None, use_errno=True)
                fd = libc.inotify_init1(os.O_CLOEXEC | os.O_NONBLOCK)
                if fd >= 0 and libc.inotify_add_watch(fd, os.fsencode(path.parent),
                                                       IN_CLOSE_WRITE | IN_MOVED_TO | IN_CREATE) < 0:
                    os.close(fd)
                    fd = -1
            state = read_status(path)
            if state is not None:
                try:
                    if not isinstance(state, dict) or (args.run_id and state.get("run_id") != args.run_id):
                        raise ValueError("invalid run")
                    if args.kind == "campaign" and state.get("status") in TERMINAL:
                        return alert(path, state)
                    if args.kind == "capacity" and state.get("kind") == "capacity":
                        return alert_capacity(path, state)
                    if args.kind == "terminal" and state.get("status") in ("passed", "failed"):
                        return alert_terminal(path, state)
                    if args.kind == "flash" and state.get("state") in TERMINAL:
                        if __package__:
                            from .flash_summary import summarize
                        else:
                            from flash_summary import summarize
                        result = summarize(state, args.run_id, tolerance=128 if args.legacy_depth else 16)
                        print(json.dumps(result), flush=True)
                        return {"completed": 0, "review": 2, "failed": 1}[result["status"]]
                except (ValueError, TypeError, KeyError, AttributeError):
                    print("Invalid or mismatched benchmark receipt", file=sys.stderr)
                    return 1
            left = deadline - time.monotonic()
            if left <= 0:
                print("Wait expired. Worker outcome unknown.", file=sys.stderr)
                return 124
            interval = min(left, args.fallback_seconds)
            if fd < 0:
                time.sleep(interval)
            elif select.select([fd], [], [], interval)[0]:
                try:
                    os.read(fd, 65536)
                except BlockingIOError:
                    pass
    finally:
        if fd >= 0:
            os.close(fd)


if __name__ == "__main__":
    raise SystemExit(main())
