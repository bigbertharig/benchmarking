"""Reduce a completed paired HTTP run and native replay. Keep raw prose on the rig."""
from pathlib import Path
import hashlib
import json
import sys

CODES = ["LARK-7419", "PINE-3826", "REED-6592"]


def read(p):
    return json.loads(p.read_text())


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def http(root):
    require((root/"terminal.txt").read_text().strip().endswith("exit=0"),"HTTP run failed")
    for model in ("dense","moe"):
        first,*_,last = map(json.loads,(root/(model+".jsonl")).read_text().splitlines())
        require(first["event"]=="prepared" and last["event"]=="completed", "missing completion")
        text = last.pop("text")
        require(last["answer_sha256"]==digest(text), "answer hash")
        require(last["codes"] == [text.find(code) for code in CODES], "marker positions")
        yield dict(request=first,response=last)


def native(root):
    terminal = read(root/"terminal.json")
    require(terminal["exit"]==0 and terminal["restoration"]=="restored", "incomplete restoration")
    base=root/"raw/llama50"
    r=read(base/"result.json")
    require(not (base/"STOP").exists() and (base/"exit").read_text().strip()=="0", "stopped")
    require(r["status"]=="pass" and r["exits"]=={"b":0}, "failed worker")
    require(r["cfg"]==read(root/"queue.json")["llama50"],"queue mismatch")
    steps={s["label"]:s for s in r["steps"]}
    require(len(steps)==len(r["steps"]), "duplicate steps")
    def get(label):
        result=steps[label]["replies"]["b"]
        require(result["ok"],label)
        return result
    seed=get("seed")
    out=dict(config=r["cfg"],terminal=terminal,seed_bytes=seed["state_bytes"],
             initial_ms=get("load-b")["ms"],seed_ms=seed["ms"],
             cleanup_mib=max(abs(a-b) for a,b in zip(r["cold"],r["after"],strict=True)),paths={})
    for tier,device in (("local","DEFAULT"),("peer","CUDA2"),("ram","CPU")):
        restore=get(tier+"-restore")
        save=get(tier+"-save")
        resume=get(tier+"-resume")
        require(restore["device"]==resume["device"]==device and restore["slot"]==0
                and resume["slot"]==save["slot"]==1,"device or slot")
        require(restore["state_bytes"]==seed["state_bytes"]>0 and restore["extra_used"]==50000,"seed")
        require(save["state_bytes"]==resume["state_bytes"]>seed["state_bytes"]
                and save["state_used"]==resume["extra_used"]==53000,"advanced checkpoint")
        require(get(tier+"-park")["extra_used"]==get(tier+"-release")["extra_used"]==0,"detach")
        chunks=[get(f"{tier}-decode-{i}") for i in range(30)]
        for i,c in enumerate(chunks):
            require(len(c["tokens"])==100 and c["extra_used"]==50100+100*i,"position")
        text="".join(c["text"] for c in chunks)
        out["paths"][tier]=dict(restore_ms=restore["ms"], decode_ms=[c["ms"] for c in chunks],
            save_ms=save["ms"], park_ms=get(tier+"-park")["ms"],resume_ms=resume["ms"],
            control=get(tier+"-control")["tokens"],continued=get(tier+"-continue")["tokens"],
            advanced_bytes=save["state_bytes"],codes=[text.find(code) for code in CODES],
            answer_sha256=digest(text),tokens=sum((c["tokens"] for c in chunks),[]),
            observed_mib=steps[tier+"-decode-29"]["mem"][:6],
            end_markers=[i+1 for i,t in enumerate(sum((c["tokens"] for c in chunks),[]))
                         if t in (128001,128008,128009)])
    return out


if __name__=="__main__":
    base=Path(sys.argv[1])
    print(json.dumps(dict(http=list(http(base/"20261213-long50")),
                          native=native(base/"20261213-native50")),separators=(",",":")))
