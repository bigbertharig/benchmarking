#!/usr/bin/env python3
"""Measure fixed native llama.cpp chat slots through the managed rig loader.

This is Phase 9B evidence for one fixed startup placement.  It is deliberately
separate from the detachable shared-KV worker topology: every case loads the
model once with ``--parallel N``, gives every slot an independent near-depth
prompt, records aggregate latency and GPU memory, then releases the owner.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import random
import shlex
import string
import subprocess
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HOST = "pi"
RIGCTL = "~/llm-gateway/tools/rigctl.py"
FILLER = ("The capacity record contains routine measurements for this chat. "
          "This sentence only fills the context and does not change the code. ")


def stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def rigctl(*args: str, timeout: float = 7200) -> tuple[int, dict]:
    cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", HOST,
           "python3", RIGCTL, *[shlex.quote(str(arg)) for arg in args]]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    try:
        return proc.returncode, json.loads(proc.stdout or "{}")
    except ValueError:
        return proc.returncode, {"error": (proc.stderr or proc.stdout).strip()[-1000:]}


def post(port: int, path: str, body: dict, timeout: float = 3600) -> dict:
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}", json.dumps(body).encode(),
        {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def gpu_memory(gpus: list[int]) -> dict[str, dict[str, int]]:
    proc = subprocess.run([
        "nvidia-smi", "--query-gpu=index,memory.total,memory.used,memory.free",
        "--format=csv,noheader,nounits"], capture_output=True, text=True, check=True)
    wanted = set(gpus)
    rows: dict[str, dict[str, int]] = {}
    for line in proc.stdout.splitlines():
        gpu, total, used, free = (int(part.strip()) for part in line.split(","))
        if gpu in wanted:
            rows[str(gpu)] = {"total_mib": total, "used_mib": used, "free_mib": free}
    return rows


def parse_case(value: str) -> tuple[int, int]:
    try:
        parallel, slot_context = (int(part) for part in value.lower().split("x", 1))
    except (ValueError, TypeError) as exc:
        raise argparse.ArgumentTypeError("case must be PARALLELxSLOT_CONTEXT") from exc
    if parallel < 1 or slot_context < 4096:
        raise argparse.ArgumentTypeError("parallel must be >=1 and slot context >=4096")
    return parallel, slot_context


def parse_gpus(value: str) -> list[int]:
    try:
        result = [int(part) for part in value.split(",")]
    except ValueError as exc:
        raise argparse.ArgumentTypeError("GPUs must be comma-separated integers") from exc
    if not result or len(result) != len(set(result)) or any(gpu < 0 for gpu in result):
        raise argparse.ArgumentTypeError("GPUs must be unique nonnegative integers")
    return result


def token_count(port: int, content: str) -> int:
    return len(post(port, "/tokenize", {"content": content}, 120)["tokens"])


def depth_prompt(port: int, code: str, target: int) -> tuple[str, int]:
    head = f"Remember this code: {code}.\n"
    tail = "\nReply with only the code from the start."
    chunk_tokens = max(1, token_count(port, FILLER))
    fixed = token_count(port, head + tail)
    repeats = max(1, (target - fixed) // chunk_tokens)
    prompt = head + FILLER * repeats + tail
    return prompt, token_count(port, prompt)


def one_chat(port: int, index: int, slot_context: int, depth_fraction: float,
             max_tokens: int) -> dict:
    code = f"SLOT{index:02d}" + "".join(random.choice(string.ascii_uppercase) for _ in range(5))
    prompt, prompt_tokens = depth_prompt(port, code, int(slot_context * depth_fraction))
    started = time.monotonic()
    response = post(port, "/v1/chat/completions", {
        "messages": [
            {"role": "system", "content": "Reply with only the requested code. Do not show reasoning."},
            {"role": "user", "content": prompt}],
        "temperature": 0, "max_tokens": max_tokens, "cache_prompt": False}, 7200)
    wall = time.monotonic() - started
    choice = response["choices"][0]["message"]
    content = (choice.get("content") or "").strip()
    reasoning = (choice.get("reasoning_content") or "").strip()
    timings = response.get("timings") or {}
    usage = response.get("usage") or {}
    return {"slot": index, "code": code, "answer": content[:200],
            "label_ok": code == content, "prompt_tokens": usage.get("prompt_tokens", prompt_tokens),
            "completion_tokens": usage.get("completion_tokens"), "wall_seconds": round(wall, 3),
            "reasoning_tokens_visible": bool(reasoning), "reasoning_characters": len(reasoning),
            "prompt_tokens_per_second": timings.get("prompt_per_second"),
            "generation_tokens_per_second": timings.get("predicted_per_second")}


def run_case(model: str, gpus: list[int], parallel: int, slot_context: int,
             depth_fraction: float, max_tokens: int, extra_args: str, run_id: str, profile: str = "default") -> dict:
    total_context = parallel * slot_context
    owner = f"{run_id}-{parallel}x{slot_context}"[:64]
    row = {"parallel": parallel, "slot_context": slot_context,
           "total_context": total_context, "started_at": stamp()}
    args = ["load-model", model, "--gpus", ",".join(map(str, gpus)),
            "--ctx", str(total_context), "--use", "benchmark", "--profile", profile,
            "--args", " ".join(part for part in (f"--parallel {parallel}", extra_args) if part),
            "--wait", "forever", "--owner", owner, "--json"]
    try:
        started = time.monotonic()
        rc, loaded = rigctl(*args, timeout=24 * 3600)
        row.update(load_seconds=round(time.monotonic() - started, 3), load_response=loaded)
        if rc or loaded.get("state") != "ready":
            raise RuntimeError(f"managed load failed ({rc}): {loaded}")
        port = int(loaded["port"])
        row["memory_loaded"] = gpu_memory(gpus)
        try:
            slots = urllib.request.urlopen(f"http://127.0.0.1:{port}/slots", timeout=30)
            row["observed_slots"] = len(json.load(slots))
        except Exception as exc:
            row["slot_observation_error"] = f"{type(exc).__name__}: {exc}"
            raise
        if row["observed_slots"] != parallel:
            raise RuntimeError("server slot count differs from requested parallelism")
        started = time.monotonic()
        with concurrent.futures.ThreadPoolExecutor(max_workers=parallel) as pool:
            replies = list(pool.map(
                lambda index: one_chat(port, index, slot_context, depth_fraction, max_tokens),
                range(parallel)))
        row["concurrent_wall_seconds"] = round(time.monotonic() - started, 3)
        row["replies"] = replies
        row["all_labels_ok"] = all(reply["label_ok"] for reply in replies)
        row["memory_after"] = gpu_memory(gpus)
        row["status"] = "passed" if row["all_labels_ok"] else "failed"
        if not row["all_labels_ok"]:
            row["error"] = "one or more independent slot labels were not recalled"
    except Exception as exc:
        row["status"] = "failed"
        row["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        cleanup_rc, cleanup = rigctl("cancel-owner", owner, "--reason", "native slot probe complete", timeout=900)
        row["cleanup"] = {"exit_code": cleanup_rc, "response": cleanup}
        if cleanup_rc or cleanup.get("errors"):
            row["status"] = "failed"
            row["cleanup_error"] = cleanup.get("errors") or cleanup.get("error") or cleanup
        row["finished_at"] = stamp()
    return row


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("--profile", default="default", help="registered runtime profile")
    parser.add_argument("--gpus", type=parse_gpus, required=True)
    parser.add_argument("--case", type=parse_case, action="append", required=True,
                        help="repeatable PARALLELxSLOT_CONTEXT, for example 4x16384")
    parser.add_argument("--depth-fraction", type=float, default=0.8)
    parser.add_argument("--max-tokens", type=int, default=256,
                        help="per-chat output allowance; thinking models may need 512 or more")
    parser.add_argument("--extra-args", default="", help="additional reviewed llama-server arguments")
    parser.add_argument("--phase", choices=("9B", "9C"), default="9B")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 0.1 <= args.depth_fraction <= 0.9:
        parser.error("--depth-fraction must be between 0.1 and 0.9")
    if args.max_tokens < 1:
        parser.error("--max-tokens must be positive")
    if args.output.exists():
        parser.error("use a new output path to preserve prior evidence")
    if len({count for count, _ in args.case}) != len(args.case):
        parser.error("use a separate receipt per context when repeating a slot count")
    receipt = {"profile": args.profile, "schema": "native-slot-capacity/1", "phase": args.phase,
               "topology": "fixed-startup-native-slots", "model": args.model,
               "gpus": args.gpus, "run_id": args.run_id, "started_at": stamp(), "cases": []}
    receipt["settings"] = {"depth_fraction": args.depth_fraction, "max_tokens": args.max_tokens,
                           "extra_args": args.extra_args}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for parallel, slot_context in args.case:
        row = run_case(args.model, args.gpus, parallel, slot_context,
                       args.depth_fraction, args.max_tokens, args.extra_args, args.run_id, args.profile)
        receipt["cases"].append(row)
        args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        if row["status"] != "passed":
            break
    receipt["finished_at"] = stamp()
    receipt["status"] = "passed" if len(receipt["cases"]) == len(args.case) and all(
        row["status"] == "passed" for row in receipt["cases"]) else "failed"
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "status": receipt["status"],
                      "cases": len(receipt["cases"])}), flush=True)
    return 0 if receipt["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
