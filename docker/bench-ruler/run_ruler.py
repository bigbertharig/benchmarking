#!/usr/bin/env python3
"""Pinned RULER original synthetic generator plus official task metrics."""
import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
import yaml

SUITE="bench-ruler"
ROOT=Path("/mnt/shared/plans/shoulders/benchmarking")
SOURCE=ROOT/"repos/ruler"
SCRIPTS=SOURCE/"scripts"
SHA="db43f92ff634bbce1c33d1fb15858aec4bba509a"
TOKENIZER=ROOT/"tokenizers/qwen4-35b-a3b/tokenizer-compat"
TOKENIZER_REV="849378c8db0d4537b7c6731738147378729d8920"
ESSAY_SHA="58e352531a80cef2d22c205dbebfbfd64a8afe55a32434de845f200718756c65"
VOCAB_SHA="affcd6d45fdf3cc843d585c99c97ad615094e760e6c4756b654bab6c73bc2eca"
TASKS=("niah_multikey_1","niah_multivalue","vt","cwe")
METHODOLOGY=("bench-ruler/official-synthetic","1.1.0","ruler-v1-fixed-qwen4-tokenizer-v2")

def save(path,value):path.write_text(json.dumps(value,indent=2,sort_keys=True)+"\n")

def lines(path):
    with path.open(encoding="utf-8") as f:
        for line in f:yield json.loads(line)

def metric(task,pred,refs,configs,constants):
    family=configs[task]["task"]
    return constants.TASKS[family]["metric_fn"]([pred],[refs])/100.0

def call_endpoint(base,model,prompt,max_tokens,timeout):
    body={"model":model,"messages":[{"role":"user","content":prompt}],
          "temperature":0,"seed":42,"max_tokens":max_tokens,"stream":False}
    req=urllib.request.Request(base.rstrip("/")+"/v1/chat/completions",
         data=json.dumps(body).encode(),headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=timeout) as res:data=json.load(res)
    message=data["choices"][0]["message"]
    answer=message.get("content") or ""
    if not answer.strip():raise RuntimeError("empty visible RULER answer")
    return answer,data.get("usage",{})

def fixture(task,length,samples):
    path=ROOT/"cache/benchmarks/ruler_fixtures/ruler_practical_v1"/f"length_{length}_samples_{samples}"/task/"validation.jsonl"
    path.parent.mkdir(parents=True,exist_ok=True)
    lock=path.with_suffix('.lock')
    with lock.open('w') as guard:
        fcntl.flock(guard,fcntl.LOCK_EX)
        if path.is_file():
            rows=list(lines(path))
            if len(rows)==samples:return path,rows
            raise RuntimeError(f"fixture count drift: {path}")
        staging=path.parent.parent/f".stage_{task}_{os.getpid()}"
        cmd=[sys.executable,"data/prepare.py","--save_dir",str(staging),
             "--benchmark","synthetic","--task",task,"--tokenizer_path",str(TOKENIZER),
             "--tokenizer_type","hf","--max_seq_length",str(length),
             "--model_template_type","base","--num_samples",str(samples),"--random_seed","42"]
        proc=subprocess.run(cmd,cwd=SCRIPTS,capture_output=True,text=True,timeout=1200)
        candidate=staging/task/"validation.jsonl"
        if proc.returncode or not candidate.is_file():
            raise RuntimeError(f"RULER generator failed for {task}/{length}: {(proc.stdout+proc.stderr)[-1000:]}")
        rows=list(lines(candidate))
        if len(rows)!=samples:raise RuntimeError(f"RULER generator made {len(rows)} != {samples} cases for {task}/{length}")
        candidate.replace(path)
        return path,rows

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

def record(args,task,length,score,ids,fixture_sha,elapsed):
    config={"source_sha":SHA,"tokenizer_revision":TOKENIZER_REV,"fixture_sha256":fixture_sha,
            "task":task,"target_length_tokens":length,"sample_ids":ids,
            "temperature":0,"seed":42,"max_tokens":args.max_tokens}
    if already_recorded(args, f"ruler_{task}_{length}_v1", len(ids), config, score): return
    cmd=[sys.executable,str(Path(args.scripts_dir)/"scripts/active/record_benchmark_result.py"),
         "--model",args.model,"--test-id",f"ruler_{task}_{length}_v1","--score",str(score),
         "--raw-harness-score",str(score),"--normalized-answer-score",str(score),
         "--metric","official_task_accuracy","--run-class",args.run_class,
         "--sample-count",str(len(ids)),"--harness",SUITE,"--suite",args.run_name,
         "--methodology-id",METHODOLOGY[0],"--methodology-version",METHODOLOGY[1],
         "--comparison-group",METHODOLOGY[2],"--config-id",f"{task}-{length}",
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
    ap.add_argument("--tasks",default=",".join(TASKS))
    ap.add_argument("--lengths",default=None,help="comma-separated target token lengths")
    ap.add_argument("--limit",type=int,help="samples per task and length")
    ap.add_argument("--max-tokens",type=int,default=128);ap.add_argument("--timeout",type=int,default=600)
    ap.add_argument("--scripts-dir",default="/benchmark-scripts")
    root=ROOT/"results"
    ap.add_argument("--records",default=str(root/"model_benchmark_records.jsonl"))
    ap.add_argument("--reference-output",default=str(root/"MODEL_BENCHMARK_REFERENCE.md"))
    ap.add_argument("--scoreboard-output",default=str(root/"model_library_scoreboard.json"))
    args=ap.parse_args()
    if args.limit is not None and args.limit<1:ap.error("--limit must be positive")
    chosen=args.tasks.split(',')
    if any(t not in TASKS for t in chosen) or len(set(chosen))!=len(chosen):ap.error("unknown or duplicate task")
    lengths=[int(x) for x in (args.lengths or '8192').split(',')]
    if any(x<4096 or x>1048576 for x in lengths) or len(set(lengths))!=len(lengths):ap.error("invalid lengths")
    samples=args.limit or (10 if args.run_class=='smoke' else 100)
    actual=subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip()
    if actual!=SHA:raise SystemExit(f"source drift: {actual}")
    if not TOKENIZER.is_dir():raise SystemExit(f"tokenizer missing: {TOKENIZER}")
    essay=SOURCE/"scripts/data/synthetic/json/PaulGrahamEssays.json"
    if not essay.is_file() or hashlib.sha256(essay.read_bytes()).hexdigest()!=ESSAY_SHA:
        raise SystemExit("RULER essay corpus missing or changed")
    vocab=SOURCE/"scripts/data/synthetic/json/english_words.json"
    if not vocab.is_file() or hashlib.sha256(vocab.read_bytes()).hexdigest()!=VOCAB_SHA:
        raise SystemExit("RULER vocabulary missing or changed")
    configs=yaml.safe_load((SCRIPTS/'synthetic.yaml').read_text())
    spec=importlib.util.spec_from_file_location('ruler_official_constants',SCRIPTS/'eval/synthetic/constants.py')
    constants=importlib.util.module_from_spec(spec);spec.loader.exec_module(constants)
    name=re.sub(r"[^A-Za-z0-9_.-]+","_",args.model)
    run_dir=Path(args.results_dir)/f"{SUITE}_{name}_{args.run_name}";run_dir.mkdir(parents=True,exist_ok=True)
    status_path=run_dir/'status.json';start=time.time()
    if status_path.exists():
        previous=json.loads(status_path.read_text())
        if (previous.get("tasks") != chosen or previous.get("lengths") != lengths
                or previous.get("samples_per_cell") != samples):
            raise RuntimeError("run-name already has a different RULER task/length/sample plan")
    status={"state":"running","model":args.model,"suite":SUITE,"run_class":args.run_class,
            "run_name":args.run_name,"source_sha":SHA,"tokenizer_revision":TOKENIZER_REV,
            "tasks":chosen,"lengths":lengths,"samples_per_cell":samples,
            "preset": "smoke10" if args.run_class == "smoke" and samples == 10 and lengths == [8192] and chosen == list(TASKS)
                      else "real100" if args.run_class != "smoke" and samples == 100 and lengths == [8192] and chosen == list(TASKS)
                      else "custom", "completed":0,
            "total":samples*len(chosen)*len(lengths),"updated_at":datetime.now(timezone.utc).isoformat()}
    save(status_path,status)
    try:
        scores={}
        for length in lengths:
            for task in chosen:
                fixture_path,cases=fixture(task,length,samples)
                digest=hashlib.sha256(fixture_path.read_bytes()).hexdigest()
                cell=run_dir/f"{task}_{length}";cell.mkdir(exist_ok=True)
                ids=[str(x['index']) for x in cases]
                for case in cases:
                    cid=str(case['index']);out=cell/f"{cid}.json"
                    if out.is_file():
                        prior=json.loads(out.read_text())
                        if prior.get('fixture_sha256') != digest:
                            raise RuntimeError(f"RULER fixture changed for {task}/{length}/{cid}")
                    if not (out.is_file() and prior.get('state')=='completed'):
                        raw,usage=call_endpoint(args.runtime_base,args.model,case['input'],args.max_tokens,args.timeout)
                        score=metric(task,raw,case['outputs'],configs,constants)
                        save(out,{"state":"completed","id":cid,"raw_response":raw,"usage":usage,
                                  "expected":case['outputs'],"score":score,"fixture_sha256":digest})
                    status.update(task=task,length=length,completed=status['completed']+1,
                                  updated_at=datetime.now(timezone.utc).isoformat())
                    save(status_path,status)
                details=[json.loads((cell/f"{cid}.json").read_text()) for cid in ids]
                value=sum(x['score'] for x in details)/len(details)
                scores[f"{task}@{length}"]={"accuracy":value,"sample_count":len(details),
                    "sample_ids":ids,"fixture_sha256":digest,
                    "prompt_tokens":[x['usage'].get('prompt_tokens') for x in details]}
                if args.run_class!='smoke':record(args,task,length,value,ids,digest,time.time()-start)
        final={**status,"state":"completed","scores":scores,"elapsed_seconds":time.time()-start,
               "updated_at":datetime.now(timezone.utc).isoformat()}
        save(run_dir/'summary.json',final);save(status_path,final);print(json.dumps({"scores":scores,"run_dir":str(run_dir)}));return 0
    except Exception as exc:
        status.update(state='failed',error=repr(exc),updated_at=datetime.now(timezone.utc).isoformat())
        save(status_path,status);raise
if __name__=='__main__':raise SystemExit(main())
