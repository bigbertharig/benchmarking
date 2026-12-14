"""Audit direct HTTP replay pairs and report timing separately from answer checks."""
import json
from pathlib import Path
from statistics import median


def audit(path, limits):
    start, *rows, done = map(json.loads, path.read_text().splitlines())
    assert start["event"] == "start" and done["event"] == "done"
    assert start["builds"] == done["builds"] and len(rows) == 12
    runs = {(x["rep"], x["phase"], x["lane"]): x for x in rows}
    solo, paired, overlap = [], [], []
    for rep in range(3):
        a, b = [[runs[rep, phase, i] for i in (0, 1)] for phase in ("solo", "paired")]
        for x, y in zip(a, b):
            for k in ("model", "build", "prompt_sha256", "output_sha256"):
                assert x[k] == y[k]
            for r in (x, y):
                assert r["start"] <= r["first"] <= r["last"] <= r["end"]
                assert r["timings"]["cache_n"] == 0 and not r["other_label"]
        solo.append(sum(x["elapsed"] for x in a))
        paired.append(max(x["end"] for x in b) - min(x["start"] for x in b))
        overlap.append(min(x["last"] for x in b) - max(x["first"] for x in b))
    print(path.name, "solo, paired, reduction, stream overlap per rep", median(solo),
          median(paired), 1 - median(paired)/median(solo), overlap)
    for lane in range(2):
        g = [r for r in rows if r["lane"] == lane]
        print(lane, "prefix passes", sum(r["exact_prefix"] for r in g),
              "full length", sum(r["timings"]["predicted_n"] == limits[lane] for r in g),
              "solo/paired tok/s", *[median(r["timings"]["predicted_per_second"]
              for r in g if r["phase"] == phase) for phase in ("solo", "paired")])


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    audit(root/"pilot.jsonl", [512, 256])
    audit(root/"aligned.jsonl", [192, 96])
