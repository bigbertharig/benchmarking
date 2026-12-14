"""Validate sizes, positions, marker recall and post-save fidelity. No server required."""
from pathlib import Path
from math import isfinite
from extract import read, require


def codes(r):
    require(len(r["codes"])==3 and 0<=r["codes"][0]<r["codes"][1]<r["codes"][2],"audit code order")


def audit(data):
    require(len(data["http"])==2,"expected both deployments")
    for record in data["http"]:
        p,r=record["request"],record["response"]
        t=r["timings"]
        require(t["prompt_n"]==p["prompt_n"]==50000 and t["cache_n"]==0,"input")
        require(t["predicted_n"]==3000 and r["stop_type"]=="limit","output")
        require(0<r["first"]<r["elapsed"],"first output")
        codes(r)
        print(p["model"],"first / total / tok/s",
              round(r["first"],2),round(r["elapsed"],2),round(t["predicted_per_second"],2))
    d=data["native"]
    require(d["terminal"]["exit"]==0 and d["terminal"]["restoration"]=="restored","restoration")
    require(d["cleanup_mib"]<=32 and d["config"]["depth"]==50000 and d["config"]["tokens"]==3000,"bounds")
    paths=d["paths"]
    require(set(paths)=={"local","peer","ram"},"coverage")
    for name,r in paths.items():
        timings=[r[k] for k in ("restore_ms","save_ms","park_ms","resume_ms")]+r["decode_ms"]
        require(all(isfinite(t) and t>0 for t in timings),"bad timing")
        require(len(r["decode_ms"])==30 and len(r["tokens"])==3000,"incomplete trajectory")
        require(r["advanced_bytes"]>d["seed_bytes"]>0,"state growth")
        require(len(r["control"])==len(r["continued"])==8,"continuation length")
        codes(r)
        sec=sum(r["decode_ms"])/1000
        active=r["restore_ms"]/1000+sec
        parked=active+(r["save_ms"]+r["park_ms"])/1000
        diff=next((i for i,(a,b) in enumerate(zip(paths["local"]["tokens"],r["tokens"]),1)
                   if a!=b),None)
        # This historical audit preserves the peer failure instead of promoting it.
        require(diff==(203 if name=="peer" else None),"unexpected comparison with local")
        require(r["control"]==r["continued"] and not r["end_markers"],"restart or early stop")
        print(name,"restore/decode/active/parked s, tok/s",
              *[round(v,3) for v in (r["restore_ms"]/1000,sec,active,parked,3000/sec)],
              "first difference",diff,"resume match",r["control"]==r["continued"],
              "first special stop ID",r["end_markers"][:1])


if __name__=="__main__":
    audit(read(Path(__file__).with_name("observations.json")))
