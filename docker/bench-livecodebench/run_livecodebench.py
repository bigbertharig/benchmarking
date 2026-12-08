#!/usr/bin/env python3
"""Official LiveCodeBench v6-lite code generation, local endpoint and checker."""
import argparse
from collections import Counter, defaultdict
import hashlib
import os
import json
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SUITE = "bench-livecodebench"
ROOT = Path("/mnt/shared/plans/shoulders/benchmarking")
SOURCE = ROOT / "repos/livecodebench"
DATA = ROOT / "datasets/livecodebench_code_generation_lite/test6.jsonl"
SHA = "28fef95ea8c9f7a547c8329f2cd3d32b92c1fa24"
REV = "0fe84c3912ea0c4d4a78037083943e8f0c4dd505"
METHODOLOGY = ("bench-livecodebench/official-v6-lite", "1.1.0", "lcb-v6-lite-stratified-pass1-v2")
SELECTION = "platform-difficulty-balanced-v1"

def select_rows(rows, limit):
    """Stable nested panel spanning platform and difficulty strata."""
    if limit is None or limit >= len(rows):
        return list(rows)
    groups = defaultdict(list)
    for row in rows:
        groups[(row["platform"], row["difficulty"])].append(row)
    for group in groups.values():
        group.sort(key=lambda row: hashlib.sha256(
            f"{SELECTION}:42:{row['question_id']}".encode()).hexdigest())
    strata = sorted(groups)
    chosen = []
    counts = Counter()
    if limit >= len(strata):
        for stratum in strata:
            chosen.append(groups[stratum][0])
            counts[stratum] += 1
    while len(chosen) < limit:
        step = len(chosen) + 1
        available = [stratum for stratum in strata if counts[stratum] < len(groups[stratum])]
        stratum = max(available, key=lambda key: (
            step * len(groups[key]) / len(rows) - counts[key], key))
        chosen.append(groups[stratum][counts[stratum]])
        counts[stratum] += 1
    return chosen

def save(path, value): path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")

def call_endpoint(base, model, messages, max_tokens, timeout):
    payload={"model":model,"messages":messages,"temperature":0,"seed":42,
             "max_tokens":max_tokens,"stream":False}
    req=urllib.request.Request(base.rstrip("/")+"/v1/chat/completions",
            data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=timeout) as response: data=json.load(response)
    msg=data["choices"][0]["message"]
    answer=msg.get("content") or ""
    if not answer.strip(): raise RuntimeError("empty visible code response")
    return answer,data.get("usage",{})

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

def record(args, score, count, ids, elapsed, data_sha):
    config={"source_sha":SHA,"hf_revision":REV,"dataset_sha256":data_sha,"sample_ids":ids,
            "selection":SELECTION if args.limit else "official-source-order",
            "prompt_style":"official-OpenAIChat","extractor":"official-OpenAIChat",
            "temperature":0,"seed":42,"max_tokens":args.max_tokens,"test_timeout":args.test_timeout}
    if already_recorded(args, "livecodebench_v6_lite_v1", count, config, score): return
    cmd=[sys.executable,str(Path(args.scripts_dir)/"scripts/active/record_benchmark_result.py"),
         "--model",args.model,"--test-id","livecodebench_v6_lite_v1","--score",str(score),
         "--raw-harness-score",str(score),"--normalized-answer-score",str(score),
         "--metric","pass@1","--run-class",args.run_class,"--sample-count",str(count),
         "--harness",SUITE,"--suite",args.run_name,"--methodology-id",METHODOLOGY[0],
         "--methodology-version",METHODOLOGY[1],"--comparison-group",METHODOLOGY[2],
         "--config-id","livecodebench_v6_lite_v1","--config-json",json.dumps(config,sort_keys=True),
         "--wall-time-seconds",str(elapsed),"--records",args.records,
         "--reference-output",args.reference_output,"--scoreboard-output",args.scoreboard_output]
    subprocess.run(cmd,check=True)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model",required=True);ap.add_argument("--runtime-base",required=True)
    ap.add_argument("--run-name",required=True);ap.add_argument("--run-class",required=True,
         choices=["smoke","provisional","validated","full"])
    ap.add_argument("--results-dir",default="/results");ap.add_argument("--limit",type=int)
    ap.add_argument("--max-tokens",type=int,default=2048);ap.add_argument("--timeout",type=int,default=300)
    ap.add_argument("--test-timeout",type=int,default=6)
    ap.add_argument("--scripts-dir",default="/benchmark-scripts")
    ap.add_argument("--records",default=str(ROOT/"results/model_benchmark_records.jsonl"))
    ap.add_argument("--reference-output",default=str(ROOT/"results/MODEL_BENCHMARK_REFERENCE.md"))
    ap.add_argument("--scoreboard-output",default=str(ROOT/"results/model_library_scoreboard.json"))
    args=ap.parse_args()
    if args.limit is not None and args.limit<1:ap.error("--limit must be positive")
    if not DATA.is_file():raise SystemExit(f"missing dataset {DATA}")
    actual=subprocess.check_output(["git","-C",str(SOURCE),"rev-parse","HEAD"],text=True).strip()
    if actual!=SHA:raise SystemExit(f"source drift: {actual}")
    sys.path.insert(0,str(SOURCE))
    os.chdir(SOURCE)  # upstream prompt module loads examples relative to its repository
    from lcb_runner.benchmarks.code_generation import CodeGenerationProblem
    from lcb_runner.lm_styles import LMStyle
    from lcb_runner.prompts.code_generation import format_prompt_generation
    from lcb_runner.utils.extraction_utils import extract_code
    from lcb_runner.evaluation.compute_code_generation_metrics import evaluate_generations_by_problem
    rows=[json.loads(x) for x in DATA.read_text(encoding="utf-8").splitlines()]
    if len({x["question_id"] for x in rows})!=175:raise SystemExit("v6 slice drift")
    rows=select_rows(rows,args.limit)
    ids=[str(x["question_id"]) for x in rows]
    name=re.sub(r"[^A-Za-z0-9_.-]+","_",args.model)
    run_dir=Path(args.results_dir)/f"{SUITE}_{name}_{args.run_name}"
    run_dir.mkdir(parents=True,exist_ok=True)
    status_path=run_dir/"status.json";start=time.time()
    if status_path.exists() and json.loads(status_path.read_text()).get("sample_ids") != ids:
        raise RuntimeError("run-name already has different LiveCodeBench case IDs; use a new run-name")
    status={"state":"running","suite":SUITE,"model":args.model,"run_name":args.run_name,
            "run_class":args.run_class,"sample_ids":ids,
            "selection":SELECTION if args.limit else "official-source-order",
            "strata":{f"{platform}/{difficulty}":count for (platform,difficulty),count in
                      sorted(Counter((row["platform"],row["difficulty"]) for row in rows).items())},
            "completed":0,"total":len(rows),
            "source_sha":SHA,"dataset_revision":REV,"updated_at":datetime.now(timezone.utc).isoformat()}
    save(status_path,status)
    try:
        for row in rows:
            qid=str(row["question_id"]);out=run_dir/f"case_{re.sub('[^A-Za-z0-9_.-]+','_',qid)}.json"
            if out.is_file() and json.loads(out.read_text()).get("state")=="completed":
                status["completed"]+=1;continue
            question=CodeGenerationProblem(**row)
            messages=format_prompt_generation(question,LMStyle.OpenAIChat)
            raw,usage=call_endpoint(args.runtime_base,args.model,messages,args.max_tokens,args.timeout)
            code=extract_code(raw,LMStyle.OpenAIChat)
            if not code.strip():
                passed=False;tests=[];metadata={"error":"no fenced Python code"}
            else:
                tests_list,metadata_list=evaluate_generations_by_problem(([code],question.get_evaluation_sample(),False,args.test_timeout))
                tests=tests_list[0];metadata=metadata_list[0]
                if metadata.get("error_code")==-5:raise RuntimeError(f"official checker failed for {qid}: {metadata}")
                passed=bool(tests) and all(x is True for x in tests)
            save(out,{"state":"completed","question_id":qid,"prompt":messages,"raw_response":raw,
                      "extracted_code":code,"usage":usage,"passed":passed,"test_results":tests,"checker_metadata":metadata})
            status["completed"]+=1;status["updated_at"]=datetime.now(timezone.utc).isoformat();save(status_path,status)
        details=[json.loads((run_dir/f"case_{re.sub('[^A-Za-z0-9_.-]+','_',qid)}.json").read_text()) for qid in ids]
        score=sum(x["passed"] for x in details)/len(details)
        summary={**status,"state":"completed","pass@1":score,"passed":sum(x["passed"] for x in details),
                 "dataset_sha256":hashlib.sha256(DATA.read_bytes()).hexdigest(),"elapsed_seconds":time.time()-start}
        save(run_dir/"summary.json",summary)
        if args.run_class!="smoke":record(args,score,len(rows),ids,time.time()-start,summary["dataset_sha256"])
        save(status_path,summary);print(json.dumps({"score":score,"samples":len(rows),"run_dir":str(run_dir)}));return 0
    except Exception as e:
        status.update(state="failed",error=repr(e),updated_at=datetime.now(timezone.utc).isoformat());save(status_path,status);raise
if __name__=="__main__":raise SystemExit(main())
