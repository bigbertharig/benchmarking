"""Short CPU-only Carillon ring trials with full-pod advisory locks."""
import argparse, hashlib, json, secrets, shlex, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from probe import NODES, ROOT, idle, reserve_workers

HERE=Path(__file__).resolve().parent
def stamp():
    return datetime.now(timezone.utc).isoformat()

def main(args, report):
    folder=args.output
    base=args.base.resolve()
    weights=(base/args.model).resolve()
    if weights.parent!=base: raise ValueError("model must name a converted folder in base")
    manifest=json.loads((weights/"manifest.json").read_text())
    binary=base/"cpu-ring"
    digest=hashlib.sha256(binary.read_bytes()).hexdigest()
    participants=args.boards
    n=len(participants)
    names=[f"worker-{i}" for i in participants]
    ips=[NODES[name] for name in names]
    if n not in manifest["sizes"] or len(set(ips))!=n: raise ValueError("rank layout")
    if 15 in participants and not args.guarded15: raise ValueError("worker 15 needs short diagnostic mode")
    clocks=[]
    if args.clock_sweep:
        import random
        rng=random.Random(1406)
        for block in range(args.clock_sweep):
            levels=[480,648,816,960,1008,1104,1200,1296,1368]
            rng.shuffle(levels)
            clocks.extend(levels)
        if args.skip_clock_prefix:
            if args.clock_sweep!=1: raise ValueError("only resume a single block")
            clocks=clocks[args.skip_clock_prefix:]
        args.runs=len(clocks)
    elif not 1<=args.runs<=3: raise ValueError("short trials only")
    def ids(s):
        result=[int(v) for v in s.split(",")]
        if any(v<0 or v>=manifest['geometry'][-1] for v in result):
            raise ValueError("out-of-vocabulary token")
        return result
    prompt=ids(args.prompt_ids)
    expected=ids(args.expected_ids)
    if not (2<=len(expected)<=12 and len(prompt)+len(expected)<=32):
        raise ValueError("short diagnostic sequences only")
    report["expected_tokens"]=expected
    cfg=dict(clocks=clocks,port=29000+secrets.randbelow(8000),ips=ips,runs=args.runs,wire=args.wire,
             prompt=",".join(map(str,prompt)),tokens=len(expected))
    report.update(binary=digest,model=manifest["name"],source=manifest["sha256"],config=cfg,
                  participants=participants, trials=[])
    workers=[]
    logs=[]
    def read(i):
        line=workers[i].stdout.readline()
        if not line: raise RuntimeError(f"{names[i]} exited")
        logs[i].write(line);logs[i].flush()
        return json.loads(line)
    def collect(event):
        results=list(pool.map(read,range(n)))
        if any(row["event"]!=event for row in results):
            raise RuntimeError(f"expected {event}, see worker logs")
        return results
    def send(msg):
        for p in workers:
            p.stdin.write(msg+"\n");p.stdin.flush()
    with reserve_workers(ROOT,{name:NODES[name] for name in names} if clocks else NODES),ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(idle,ips if clocks else NODES.values()))
        try:
            for i,ip in enumerate(ips):
                name=f"{n}-{i}.bin"
                size,sha=manifest["files"][name]
                options=dict(cfg,rank=i,name=names[i],size=size,speed=args.expect_speed or 0,
                    files=[["runner",str(binary),digest],["weights",str(weights/name),sha]])
                cmd=shlex.join(["timeout","1800" if clocks else "510","python3","-u","-c",(HERE/"worker.py").read_text(),json.dumps(options)])
                logs.append((folder/(names[i]+".jsonl")).open("w"))
                with (folder/(names[i]+".stderr")).open("w") as err:
                    workers.append(subprocess.Popen(["ssh","-T","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes",
                        "-o","ConnectTimeout=5","-o","ServerAliveInterval=10","-o","ServerAliveCountMax=2",ip,cmd],
                        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,text=True))
            report["stage"]=collect("staged")
            print("staged",stamp(),flush=True)
            for iteration in range(args.runs):
                send("arm");collect("armed")
                send("go");rows=collect("result")
                tokens=[x["token"] for x in rows[0]["rows"]]
                if any([(s["token"],s["logit"]) for s in r["rows"]] !=
                       [(s["token"],s["logit"]) for s in rows[0]["rows"]] for r in rows):
                    raise RuntimeError("ranks disagree")
                first=max(r["rows"][0]["elapsed_ms"] for r in rows)
                last=max(r["rows"][-1]["elapsed_ms"] for r in rows)
                trial=dict(tokens=tokens,logits=[s["logit"] for s in rows[0]["rows"]],ttft_ms=first,
                           decode_tps=1000*(len(expected)-1)/(last-first),match=tokens==expected,
                           peak_kib=max(r["peak_kib"] for r in rows),finished=stamp())
                if clocks:
                    if not trial['match'] or any(any(r['counters_delta'][2:]) for r in rows):
                        raise ValueError('token or network error')
                    trial.update(mhz=clocks[iteration],block=iteration//9,
                                 observed=[round(r['clock']['mean_mhz'],2) for r in rows],
                                 peak=max(r['clock']['peak'] for r in rows))
                report["trials"].append(trial)
                print(json.dumps(trial),flush=True)
            report["peaks"]=[max(t[1] for t in r["samples"]) for r in collect("trace")]
            if any(p.wait(timeout=12) for p in workers): raise RuntimeError("rank failed")
            if not all(t["match"] for t in report["trials"]): raise ValueError("token mismatch")
        finally:
            for p in workers:
                try: p.stdin.close()
                except BrokenPipeError: pass
            for i,p in enumerate(workers):
                for line in p.stdout: logs[i].write(line)
                p.wait(timeout=12)
                logs[i].close()

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("base",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("model",help="converted model directory under base")
    parser.add_argument("--prompt-ids",default="785,6722,315,9625,374")
    parser.add_argument("--expected-ids",default="12095,13,576,6722")
    parser.add_argument("boards",nargs="+",type=int)
    parser.add_argument("--skip-clock-prefix",type=int,choices=range(9),default=0,
                        help="skip previously measured entries in a single randomized block")
    parser.add_argument("--clock-sweep",type=int,choices=range(1,7),help="randomized nine-cap blocks")
    parser.add_argument("--runs",type=int,default=1)
    parser.add_argument("--guarded15",action="store_true")
    parser.add_argument("--expect-speed",type=int,choices=[100,1000])
    parser.add_argument("--wire",choices=["f32","f16","q8"],default="f32")
    args=parser.parse_args()
    args.output.mkdir(exist_ok=False)
    report={"started":stamp(),"exit_code":1}
    try:
        main(args,report)
        report["exit_code"]=0
    finally:
        report["finished"]=stamp()
        (args.output/"receipt.json").write_text(json.dumps(report,indent=2)+"\n")
