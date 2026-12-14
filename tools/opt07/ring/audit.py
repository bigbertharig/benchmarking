"""Audit trial receipts and produce an inventory of successful and stopped runs."""
import json
import statistics
import sys
from pathlib import Path

root=Path(sys.argv[1])
for folder in sorted(root.glob("q*-*")):
    if not (folder/"receipt.json").is_file():
        continue
    r=json.loads((folder/"receipt.json").read_text())
    if r["exit_code"]:
        print(folder.name,"incomplete",len(r["trials"]))
        continue
    cfg=r["config"]
    n=len(r["participants"])
    assert len(r["trials"])==cfg["runs"]
    expected=r.get("expected_tokens",[12095,13,576,6722])
    for rank,worker in enumerate(r["participants"]):
        log=[json.loads(l) for l in (folder/f"worker-{worker}.jsonl").read_text().splitlines()]
        assert log[0]["event"]=="staged" and log[0]["rank"]==rank
        assert log[-1]["event"]=="trace"
        assert all(10<=min(c,g) and max(c,g)<75 and abs(c-g)<=20 for _,c,g in log[-1]["samples"])
        results=[l for l in log if l["event"]=="result"]
        assert len(results)==cfg["runs"]
        for i,result in enumerate(results):
            assert [x["token"] for x in result["rows"]]==expected
            assert [x["logit"] for x in result["rows"]]==r["trials"][i]["logits"]
            assert result["rank"]==rank and result["index"]==i
            assert result["counters_delta"][2:]==[0,0]
    rates=[t["decode_tps"] for t in r["trials"]]
    ttft=statistics.median(t["ttft_ms"] for t in r["trials"])
    print(folder.name,n,cfg["wire"],len(rates),"runs",round(ttft), "ms",
          round(statistics.median(rates),3),"t/s", [round(x,2) for x in rates],
          max(r["peaks"]),"C",max(t["peak_kib"] for t in r["trials"]),"KiB")
