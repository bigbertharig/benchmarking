#!/usr/bin/env python3
"""Run pinned IFBench prompts and score with the official verifier."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SUITE = "bench-ifbench"
SOURCE = Path("/mnt/shared/plans/shoulders/benchmarking/repos/ifbench")
SHA = "36e538d6c7fd293a810c662db36f2e359f87855d"
DATA = SOURCE / "data/IFBench_test.jsonl"
METHODOLOGY = ("bench-ifbench/official-loose", "1.2.0", "ifbench-ood-loose-balanced-v2")
SELECTION = "constraint-balanced-v1"

def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")

def append_jsonl(path, data):
    with path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(data, ensure_ascii=False) + "\n")

def endpoint(base, model, prompt, args):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}],
            "temperature": args.temperature, "seed": args.seed,
            "max_tokens": args.max_tokens, "stream": False}
    if args.top_p is not None: body["top_p"] = args.top_p
    if args.presence_penalty is not None: body["presence_penalty"] = args.presence_penalty
    if args.reasoning_effort is not None: body["reasoning_effort"] = args.reasoning_effort
    req = urllib.request.Request(base.rstrip("/") + "/v1/chat/completions",
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=args.timeout) as res:
        data = json.load(res)
    message = data["choices"][0]["message"]
    answer = message.get("content") or ""
    if not answer.strip():
        raise RuntimeError("empty visible completion; inspect reasoning mode and token budget")
    return answer, data.get("usage", {}), {"finish_reason": data["choices"][0].get("finish_reason"), "reasoning_chars": len(message.get("reasoning_content") or "")}

def load_official_source(run_dir):
    if not DATA.is_file():
        raise RuntimeError(f"missing IFBench data: {DATA}")
    actual = subprocess.check_output(["git", "-C", str(SOURCE), "rev-parse", "HEAD"], text=True).strip()
    if actual != SHA:
        raise RuntimeError(f"IFBench source drift: {actual} != {SHA}")
    vendored = run_dir / "official_source"
    if not vendored.exists():
        vendored.mkdir()
        shutil.copytree(SOURCE / "ifbench", vendored / "ifbench")
        shutil.copy2(SOURCE / "evaluation_lib.py", vendored / "evaluation_lib.py")
    sys.path.insert(0, str(vendored))
    import evaluation_lib
    return evaluation_lib

def select_cases(cases, limit):
    """Pick a reproducible, constraint-balanced subset; retain official order for all 300."""
    if limit is None or limit >= len(cases):
        return list(cases)
    by_type = defaultdict(list)
    for case in cases:
        for instruction in case.instruction_id_list:
            by_type[instruction].append(case)
    by_family = defaultdict(list)
    for instruction in by_type:
        by_family[instruction.split(":", 1)[0]].append(instruction)
    for family in by_family:
        by_family[family].sort()
    families = sorted(by_family)
    type_order = []
    for offset in range(max(map(len, by_family.values()))):
        type_order.extend(by_family[family][offset] for family in families
                          if offset < len(by_family[family]))
    selected = []
    selected_ids = set()
    coverage = Counter()
    def add(case):
        selected.append(case)
        selected_ids.add(str(case.key))
        coverage.update(case.instruction_id_list)
    def tie_key(case):
        return hashlib.sha256(f"{SELECTION}:42:{case.key}".encode()).hexdigest()
    for instruction in type_order:
        if coverage[instruction]:
            continue
        available = [case for case in by_type[instruction]
                     if str(case.key) not in selected_ids]
        if available:
            add(min(available, key=tie_key))
        if len(selected) >= limit:
            return selected
    while len(selected) < limit:
        available = [case for case in cases if str(case.key) not in selected_ids]
        add(min(available, key=lambda case: (
            sum(coverage[instruction] for instruction in case.instruction_id_list)
            / len(case.instruction_id_list), tie_key(case))))
    return selected

def already_recorded(args, test_id, count, config, score):
    ledger = Path(args.records)
    if not ledger.is_file():
        return False
    with ledger.open(encoding="utf-8") as rows:
        for line in rows:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if (row.get("test_id") == test_id and row.get("suite") == args.run_name
                    and row.get("model") == args.model and row.get("run_class") == args.run_class
                    and row.get("sample_count") == count and row.get("raw_harness_score") == score
                    and (row.get("methodology") or {}).get("version") == METHODOLOGY[1]
                    and (row.get("runtime") or {}).get("config") == config):
                return True
    return False

def record(args, run_dir, score, count, elapsed):
    recorder = Path(args.scripts_dir) / "scripts/active/record_benchmark_result.py"
    config = {"dataset_sha256": hashlib.sha256(DATA.read_bytes()).hexdigest(),
              "source_sha": SHA, "selected": count, "max_tokens": args.max_tokens,
              "temperature": args.temperature, "top_p": args.top_p,
               "presence_penalty": args.presence_penalty, "reasoning_effort": args.reasoning_effort,
               "seed": args.seed, "selection": SELECTION if args.limit else "official-source-order",
              "sample_ids": [json.loads(x)["key"] for x in (run_dir / "cases.jsonl").read_text().splitlines()]}
    if already_recorded(args, "ifbench_ood_v1", count, config, score): return
    command = [sys.executable, str(recorder), "--model", args.model,
               "--test-id", "ifbench_ood_v1", "--score", str(score),
               "--raw-harness-score", str(score), "--normalized-answer-score", str(score),
               "--metric", "prompt_level_loose_accuracy", "--run-class", args.run_class,
               "--sample-count", str(count), "--harness", SUITE, "--suite", args.run_name,
               "--methodology-id", METHODOLOGY[0], "--methodology-version", METHODOLOGY[1],
               "--comparison-group", METHODOLOGY[2], "--config-id", "ifbench_v1",
               "--config-json", json.dumps(config, sort_keys=True),
               "--wall-time-seconds", str(elapsed), "--records", args.records,
               "--reference-output", args.reference_output,
               "--scoreboard-output", args.scoreboard_output]
    subprocess.run(command, check=True)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", required=True)
    ap.add_argument("--runtime-base", required=True)
    ap.add_argument("--run-name", required=True)
    ap.add_argument("--run-class", choices=["smoke", "provisional", "validated", "full"], required=True)
    ap.add_argument("--results-dir", default="/results")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--max-tokens", type=int, default=2048)
    ap.add_argument("--temperature", type=float, default=0)
    ap.add_argument("--top-p", type=float)
    ap.add_argument("--presence-penalty", type=float)
    ap.add_argument("--reasoning-effort", choices=["low", "medium", "high", "xhigh"])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--scripts-dir", default="/benchmark-scripts")
    ap.add_argument("--records", default="/mnt/shared/plans/shoulders/benchmarking/results/model_benchmark_records.jsonl")
    ap.add_argument("--reference-output", default="/mnt/shared/plans/shoulders/benchmarking/results/MODEL_BENCHMARK_REFERENCE.md")
    ap.add_argument("--scoreboard-output", default="/mnt/shared/plans/shoulders/benchmarking/results/model_library_scoreboard.json")
    args = ap.parse_args()
    if args.limit is not None and args.limit < 1: ap.error("--limit must be positive")
    if args.max_tokens < 1: ap.error("--max-tokens must be positive")
    if args.temperature < 0: ap.error("--temperature must be nonnegative")
    if args.top_p is not None and not (0 < args.top_p <= 1): ap.error("--top-p must be in (0, 1]")
    if args.presence_penalty is not None and not (-2 <= args.presence_penalty <= 2): ap.error("--presence-penalty must be in [-2, 2]")
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", args.model)
    run_dir = Path(args.results_dir) / f"{SUITE}_{name}_{args.run_name}"
    run_dir.mkdir(parents=True, exist_ok=True)
    start = time.time()
    status_path = run_dir / "status.json"
    responses_path = run_dir / "responses.jsonl"
    try:
        ev = load_official_source(run_dir)
        cases = ev.read_prompt_list(str(DATA))
        if len(cases) != 300: raise RuntimeError("pinned IFBench dataset must contain 300 prompts")
        cases = select_cases(cases, args.limit)
        case_ids = [str(c.key) for c in cases]
        cases_path = run_dir / "cases.jsonl"
        if cases_path.exists():
            previous = [str(json.loads(row)["key"]) for row in cases_path.read_text().splitlines()]
            if previous != case_ids:
                raise RuntimeError("run-name already has different IFBench case IDs; use a new run-name")
        with cases_path.open("w", encoding="utf-8") as out:
            for c in cases:
                out.write(json.dumps({"key": c.key, "prompt": c.prompt,
                                      "instruction_id_list": c.instruction_id_list}) + "\n")
        requested_sampling = {"temperature": args.temperature, "top_p": args.top_p,
                              "presence_penalty": args.presence_penalty, "seed": args.seed,
                              "max_tokens": args.max_tokens, "reasoning_effort": args.reasoning_effort}
        if responses_path.exists() and status_path.exists():
            previous_status = json.loads(status_path.read_text())
            if previous_status.get("sampling") != requested_sampling:
                raise RuntimeError("run-name already has different IFBench sampling settings; use a new run-name")
        old = {}
        if responses_path.exists():
            for line in responses_path.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                if str(row["key"]) in case_ids and row.get("response"):
                    old[str(row["key"])] = row
        status = {"suite": SUITE, "model": args.model, "run_name": args.run_name,
                  "run_class": args.run_class, "source_sha": SHA, "sample_ids": case_ids,
                  "selection": SELECTION if args.limit else "official-source-order",
                  "constraint_types": len({i for c in cases for i in c.instruction_id_list}),
                  "sampling": requested_sampling,
                  "state": "running", "completed": len(old), "total": len(cases),
                  "updated_at": datetime.now(timezone.utc).isoformat()}
        write_json(status_path, status)
        for c in cases:
            if str(c.key) in old: continue
            response, usage, response_meta = endpoint(args.runtime_base, args.model, c.prompt, args)
            row = {"key": c.key, "prompt": c.prompt, "response": response, "usage": usage,
                   "response_meta": response_meta}
            append_jsonl(responses_path, row)
            old[str(c.key)] = row
            status["completed"] = len(old)
            status["updated_at"] = datetime.now(timezone.utc).isoformat()
            write_json(status_path, status)
        answers = {c.prompt: old[str(c.key)]["response"] for c in cases}
        strict = [ev.test_instruction_following_strict(c, answers) for c in cases]
        loose = [ev.test_instruction_following_loose(c, answers) for c in cases]
        score = sum(x.follow_all_instructions for x in loose) / len(loose)
        detail = [{"key": c.key, "loose": l.follow_instruction_list,
                   "strict": s.follow_instruction_list, "instructions": c.instruction_id_list}
                  for c,l,s in zip(cases,loose,strict)]
        write_json(run_dir / "scores.json", {"prompt_level_loose_accuracy": score,
                    "prompt_level_strict_accuracy": sum(x.follow_all_instructions for x in strict)/len(strict),
                    "sample_count": len(cases), "details": detail})
        if args.run_class != "smoke": record(args, run_dir, score, len(cases), time.time()-start)
        status.update(state="completed", score=score, completed=len(cases),
                      updated_at=datetime.now(timezone.utc).isoformat())
        write_json(status_path,status)
        write_json(run_dir / "summary.json", status)
        print(json.dumps({"score":score,"samples":len(cases),"run_dir":str(run_dir)}))
        return 0
    except Exception as exc:
        previous = json.loads(status_path.read_text()) if status_path.exists() else {}
        previous.update(state="failed", error=repr(exc),
                        updated_at=datetime.now(timezone.utc).isoformat())
        write_json(status_path, previous)
        raise

if __name__ == "__main__":
    raise SystemExit(main())
