#!/usr/bin/env python3
"""BFCL V4 selected single-turn categories with official AST checker."""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
import types
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SUITE="bench-bfcl"
SOURCE=Path("/mnt/shared/plans/shoulders/benchmarking/repos/bfcl_v4")
PACKAGE=SOURCE/"berkeley-function-call-leaderboard"
DATA=PACKAGE/"bfcl_eval/data"
SHA="6ea57973c7a6097fd7c5915698c54c17c5b1b6c8"
CATEGORIES=("simple_python","parallel","irrelevance")
METHODOLOGY=("bench-bfcl/official-ast-selected","1.1.0","bfcl-v4-native-tools-ast-v3")
SELECTION="category-hash-v1"

def save(path,value):path.write_text(json.dumps(value,indent=2,sort_keys=True)+"\n")

def lines(path):
    with path.open(encoding="utf-8") as f:
        for line in f:yield json.loads(line)

def select_prompts(prompts, limit):
    if limit is None or limit >= len(prompts):
        return list(prompts)
    return sorted(prompts, key=lambda row: hashlib.sha256(
        f"{SELECTION}:42:{row['id']}".encode()).hexdigest())[:limit]

def schema(value):
    if isinstance(value,list):return [schema(x) for x in value]
    if isinstance(value,dict):
        out={k:schema(v) for k,v in value.items()}
        if out.get("type")=="dict":out["type"]="object"
        if out.get("type")=="float":out["type"]="number"
        if out.get("type")=="tuple":out["type"]="array"
        return out
    return value

def tool_calls(message):
    calls=[]
    for call in message.get("tool_calls") or []:
        fn=call.get("function") or {}
        args=fn.get("arguments",{})
        if isinstance(args,str):args=json.loads(args)
        if not isinstance(args,dict):raise ValueError("tool arguments are not an object")
        calls.append({str(fn["name"]):args})
    if calls:return calls
    text=message.get("content") or ""
    for match in re.finditer(r"<tool_call>\s*(\{.*?\})\s*</tool_call>",text,re.DOTALL):
        data=json.loads(match.group(1));args=data.get("arguments",{})
        if isinstance(args,str):args=json.loads(args)
        calls.append({str(data["name"]):args})
    return calls

def safe_tool_calls(message):
    try:
        return tool_calls(message), None
    except (ValueError, KeyError, TypeError) as exc:
        return [], f"{type(exc).__name__}: {exc}"

def call_endpoint(base,model,entry,max_tokens,timeout):
    tools=[{"type":"function","function":{"name":f["name"],"description":f.get("description", ""),
            "parameters":schema(f["parameters"])}} for f in entry["function"]]
    payload={"model":model,"messages":entry["question"][0],"tools":tools,"tool_choice":"auto",
             "temperature":0,"seed":42,"max_tokens":max_tokens,"stream":False}
    req=urllib.request.Request(base.rstrip("/")+"/v1/chat/completions",
         data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=timeout) as res:data=json.load(res)
    return data["choices"][0]["message"],data.get("usage",{})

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

def record(args,category,score,count,ids,elapsed):
    config={"source_sha":SHA,"category":category,"sample_ids":ids,
            "selection":SELECTION if args.limit else "official-source-order",
            "temperature":0,"seed":42,
            "max_tokens":args.max_tokens,"tool_mode":"OpenAI-native","scorer":"official-ast-checker"}
    if already_recorded(args, f"bfcl_v4_{category}_v1", count, config, score): return
    cmd=[sys.executable,str(Path(args.scripts_dir)/"scripts/active/record_benchmark_result.py"),
         "--model",args.model,"--test-id",f"bfcl_v4_{category}_v1","--score",str(score),
         "--raw-harness-score",str(score),"--normalized-answer-score",str(score),
         "--metric","official_category_accuracy","--run-class",args.run_class,
         "--sample-count",str(count),"--harness",SUITE,"--suite",args.run_name,
         "--methodology-id",METHODOLOGY[0],"--methodology-version",METHODOLOGY[1],
         "--comparison-group",METHODOLOGY[2],"--config-id",category,
         "--config-json",json.dumps(config,sort_keys=True),"--wall-time-seconds",str(elapsed),
         "--records",args.records,"--reference-output",args.reference_output,
         "--scoreboard-output",args.scoreboard_output]
    subprocess.run(cmd,check=True)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model",required=True);ap.add_argument("--runtime-base",required=True)
    ap.add_argument("--run-name",required=True);ap.add_argument("--run-class",required=True,
         choices=["smoke","provisional","validated","full"])
    ap.add_argument("--results-dir",default="/results")
    ap.add_argument("--tasks",default=",".join(CATEGORIES),help="comma-separated official category names")
    ap.add_argument("--limit",type=int);ap.add_argument("--max-tokens",type=int,default=512)
    ap.add_argument("--timeout",type=int,default=300);ap.add_argument("--scripts-dir",default="/benchmark-scripts")
    root=Path("/mnt/shared/plans/shoulders/benchmarking/results")
    ap.add_argument("--records",default=str(root/"model_benchmark_records.jsonl"))
    ap.add_argument("--reference-output",default=str(root/"MODEL_BENCHMARK_REFERENCE.md"))
    ap.add_argument("--scoreboard-output",default=str(root/"model_library_scoreboard.json"))
    args=ap.parse_args()
    if args.limit is not None and args.limit<1:ap.error("--limit must be positive")
    selected=args.tasks.split(",")
    if not selected or any(x not in CATEGORIES for x in selected) or len(set(selected))!=len(selected):ap.error("unknown or duplicate category")
    actual=subprocess.check_output(["git","-C",str(SOURCE),"rev-parse","HEAD"],text=True).strip()
    if actual!=SHA:raise SystemExit(f"source drift: {actual}")
    sys.path.insert(0,str(PACKAGE))
    # The checker only needs model_config's underscore_to_dot field. Avoid importing
    # unrelated vendor inference SDKs from the full BFCL model registry.
    shim=types.ModuleType("bfcl_eval.constants.model_config")
    shim.MODEL_CONFIG_MAPPING={"local":types.SimpleNamespace(underscore_to_dot=False)}
    sys.modules[shim.__name__]=shim
    from bfcl_eval.constants.enums import Language
    from bfcl_eval.eval_checker.ast_eval.ast_checker import ast_checker
    name=re.sub(r"[^A-Za-z0-9_.-]+","_",args.model)
    run_dir=Path(args.results_dir)/f"{SUITE}_{name}_{args.run_name}"
    run_dir.mkdir(parents=True,exist_ok=True)
    status_path=run_dir/"status.json";start=time.time()
    plans={cat:select_prompts(list(lines(DATA/f"BFCL_v4_{cat}.json")),args.limit)
           for cat in selected}
    sample_ids={cat:[row["id"] for row in plans[cat]] for cat in selected}
    if status_path.exists() and json.loads(status_path.read_text()).get("sample_ids") != sample_ids:
        raise RuntimeError("run-name already has different BFCL case IDs; use a new run-name")
    status={"state":"running","suite":SUITE,"model":args.model,"run_class":args.run_class,
            "run_name":args.run_name,"source_sha":SHA,"categories":selected,
            "selection":SELECTION if args.limit else "official-source-order",
            "sample_ids":sample_ids,"completed":sum(
                1 for cat in selected for row in plans[cat]
                if (run_dir/cat/f"{row['id']}.json").is_file()
                and json.loads((run_dir/cat/f"{row['id']}.json").read_text()).get("state")=="completed"),
            "total":sum(len(plans[cat]) for cat in selected),
            "updated_at":datetime.now(timezone.utc).isoformat()}
    save(status_path,status)
    try:
        summary={}
        for cat in selected:
            prompts=plans[cat]
            answers={x["id"]:x for x in lines(DATA/"possible_answer"/f"BFCL_v4_{cat}.json")} if cat!="irrelevance" else {}
            ids=[x["id"] for x in prompts];cat_dir=run_dir/cat;cat_dir.mkdir(exist_ok=True)
            for entry in prompts:
                case_id=entry["id"];case_path=cat_dir/f"{case_id}.json"
                if case_path.is_file() and json.loads(case_path.read_text()).get("state")=="completed":continue
                message,usage=call_endpoint(args.runtime_base,args.model,entry,args.max_tokens,args.timeout)
                parsed,parse_error=safe_tool_calls(message)
                if parse_error:
                    check={"valid":False,"error":[f"malformed tool call: {parse_error}"]}
                elif cat=="irrelevance":
                    check={"valid":len(parsed)==0,"error":[] if not parsed else ["irrelevant tool was called"]}
                else:
                    if case_id not in answers:raise RuntimeError(f"missing official answer {case_id}")
                    check=ast_checker(entry["function"],parsed,answers[case_id]["ground_truth"],
                                      Language.PYTHON,cat,"local")
                save(case_path,{"state":"completed","id":case_id,"prompt":entry["question"],
                                "functions":entry["function"],"raw_message":message,"parsed_calls":parsed,
                                "usage":usage,"check":check})
                status.update(category=cat,category_completed=sum(1 for x in cat_dir.glob('*.json')),
                              category_total=len(prompts),completed=status["completed"]+1,
                              updated_at=datetime.now(timezone.utc).isoformat())
                save(status_path,status)
            details=[json.loads((cat_dir/f"{case_id}.json").read_text()) for case_id in ids]
            score=sum(x["check"]["valid"] for x in details)/len(details)
            summary[cat]={"accuracy":score,"sample_count":len(details),"sample_ids":ids}
            if args.run_class!="smoke":record(args,cat,score,len(details),ids,time.time()-start)
        final={**status,"state":"completed","scores":summary,"elapsed_seconds":time.time()-start,
               "updated_at":datetime.now(timezone.utc).isoformat()}
        save(run_dir/"summary.json",final);save(status_path,final);print(json.dumps({"scores":summary,"run_dir":str(run_dir)}));return 0
    except Exception as exc:
        status.update(state="failed",error=repr(exc),updated_at=datetime.now(timezone.utc).isoformat())
        save(status_path,status);raise
if __name__=="__main__":raise SystemExit(main())
