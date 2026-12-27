"""Submit a preinstalled named campaign. The operator configures both roots."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rigctl", required=True)
    ap.add_argument("--rig-root", required=True)
    ap.add_argument("--local-root", type=Path, required=True)
    ap.add_argument("group")
    ap.add_argument("run")
    a = ap.parse_args()
    if not all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", v) for v in (a.group, a.run)):
        ap.error("invalid campaign or run ID")
    relative = f"campaigns/{a.group}.json"
    manifest = json.loads((a.local_root / relative).read_text())
    if manifest.get("name") != a.group or not manifest.get("blocks"):
        ap.error("manifest identity mismatch")
    proc = subprocess.run([sys.executable, a.rigctl, "run-start", "--run", a.run, "--owner", a.run,
                           "--cwd", a.rig_root, "--", "python3", "scripts/active/run_campaign.py",
                           relative, "--run-id", a.run, "--fresh", "--on-failure", "stop"], capture_output=True)
    if proc.returncode:
        return 1
    print(json.dumps(dict(schema="task-status-request/1", producer="benchmarking", group=a.group, task_id=a.run)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
