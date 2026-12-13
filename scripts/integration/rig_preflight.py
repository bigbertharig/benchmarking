"""Read-only new rig preflight. Never starts inference or reserves hardware."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone

import gpu_qualification as qualification

ROOT = Path(__file__).resolve().parents[2]
ENGINE_TREE = "dad032fe30ca6731e64be3f1f9209bbebc309f74"


def git(path, *args):
    p = subprocess.run(["git", "-C", str(path), *args], capture_output=True,
                       text=True, timeout=30)
    if p.returncode:
        raise ValueError(f"Cannot verify {path.name} checkout ({args[0]})")
    return p.stdout.strip()


def checkout(path, required):
    if Path(git(path, "rev-parse", "--show-toplevel")).resolve() != path.resolve():
        raise ValueError(f"{path.name} needs its own checkout")
    for name in required:
        if not (path / name).is_file():
            raise ValueError(f"{path.name} missing {name}")
        git(path, "ls-files", "--error-unmatch", "--", name)
    dirty = git(path, "status", "--porcelain", "--untracked-files=no")
    if dirty:
        raise ValueError(f"{path.name} has tracked changes. Use a clean checkout.")
    return git(path, "rev-parse", "HEAD")


def inventory(data):
    devices = data.get("devices")
    if data.get("schema") != "accelerator-telemetry/1" or not isinstance(devices, list) or not devices:
        raise ValueError("No usable telemetry. Run on the GPU node and check the driver.")
    ids = set()
    for card in devices:
        uid = card.get("id")
        if not isinstance(uid, str) or not uid.strip() or uid in ids:
            raise ValueError("Missing or duplicate device identity")
        ids.add(uid)
        total, used = card.get("memory_total_bytes"), card.get("memory_used_bytes")
        if type(total) is not int or type(used) is not int or not 0 <= used <= total or not total:
            raise ValueError("Missing or inconsistent device memory readings")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", action="store_true", help="query the local GPU host")
    parser.add_argument("--native-source", type=Path, help="check the private prototype tree")
    parser.add_argument("--output", type=Path, help="new private JSON receipt, never overwritten")
    args = parser.parse_args()
    result = dict(schema="gpu-rig-preflight/1", authorized=False, status="failed",
                  started=datetime.now(timezone.utc).isoformat())
    try:
        if sys.version_info < (3, 11):
            raise ValueError("Use Python 3.11 or newer")
        owner = ROOT.parent / "llm_orchestration"
        result["benchmarking"] = checkout(ROOT, ["scripts/integration/rig_preflight.py",
            "scripts/integration/gpu_qualification.py", "docs/examples/gpu_qualification_plan.example.json"])
        result["llm_orchestration"] = checkout(owner, ["scripts/accelerator_telemetry.py",
            "shared/scripts/rig/rig.py", "shared/scripts/rig/experiments/chat_pool/tier_replay.py"])
        qualification.validate(json.loads((ROOT / "docs/examples/gpu_qualification_plan.example.json").read_text()))
        result["example_plan"] = "syntax_only"
        if args.native_source:
            source = args.native_source.resolve()
            result["native_revision"] = checkout(source, ["include/llama.h", "src/llama-context.cpp"])
            if git(source, "rev-parse", "HEAD^{tree}") != ENGINE_TREE:
                raise ValueError("Wrong prototype source tree. See docs/NEW_GPU_RIG.md")
        if args.inventory:
            # Use the checked-out owner's local command, never a remote override.
            raw = subprocess.run([sys.executable, "-B", str(owner/"scripts/accelerator_telemetry.py"),
                                  "--selection", "all"], check=True, timeout=25,
                                 capture_output=True, text=True)
            result["telemetry"] = inventory(json.loads(raw.stdout))
        result["status"] = "inventory_checked" if args.inventory else "checkout_checked"
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        result["error"] = str(exc)
    result["finished"] = datetime.now(timezone.utc).isoformat()
    body = json.dumps(result, indent=2) + "\n"
    if args.output:
        try:
            with args.output.open("x") as output:
                output.write(body)
        except OSError as exc:
            parser.error(str(exc))
        print(result["status"], result.get("error", ""), args.output)
    else:
        print(body, end="")
    return int(result["status"] == "failed")


if __name__ == "__main__":
    raise SystemExit(main())
