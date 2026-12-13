"""Check matched arrivals and summarize per-endpoint queue latency."""
import json
from pathlib import Path
from statistics import median

from extract import require


def verify(path):
    first, *trials, last = map(json.loads, path.read_text().splitlines())
    require(first["event"]=="start" and last["event"]=="done" and
            first["builds"]==last["builds"] and first["rounds"]==2, "stream run incomplete")
    index = {(r["lane"], r["rep"], r["number"], r["phase"]): r for r in trials}
    require(len(index)==len(trials)==48, "expected 48 unique calls")
    for lane in range(2):
        for width in (1,2,4):
            group = [index[lane, rep, number, width] for rep in range(2) for number in range(4)]
            spans = []
            for r in group:
                ref = index[lane,r["rep"],r["number"],1]
                require(r["prompt_sha256"]==ref["prompt_sha256"] and r["model"]==ref["model"],
                        "input drift")
                require(r["start"] <= r["first"] <= r["last"] <= r["end"], "invalid client clock")
                require(r["timings"]["cache_n"]==0, "cache reuse")
            for i in range(0,len(group),width):
                batch = group[i:i+width]
                spans.append(max(x["end"] for x in batch)-min(x["start"] for x in batch))
            ttft = [r["first"]-r["start"] for r in group]
            print(lane,width,"median/max first content, median completion seconds",
                  *[round(x,3) for x in (median(ttft),max(ttft),median(r["elapsed"] for r in group))],
                  "tokens/s during bursts",round(sum(r["timings"]["predicted_n"] for r in group)/sum(spans),2),
                  "full/prefix/other/matched",sum(r["timings"]["predicted_n"]==32 for r in group),
                  sum(r["exact_prefix"] for r in group),sum(r["other_label"] for r in group),
                  sum(r["output_sha256"]==index[lane,r["rep"],r["number"],1]["output_sha256"] for r in group))


if __name__ == "__main__":
    verify(Path(__file__).with_name("bursts.jsonl"))
