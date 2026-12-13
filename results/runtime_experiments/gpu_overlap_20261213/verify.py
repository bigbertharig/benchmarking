"""Validate exported benchmark receipts and print medians. No GPU required."""
import json
from pathlib import Path
from statistics import median


def verify(path, depth):
    start, *rows, done = map(json.loads, path.read_text().splitlines())
    assert start["event"] == "start" and done["event"] == "done"
    assert start["builds"] == done["builds"]
    assert start["depth"] == depth and start["rounds"] == 3
    assert len(rows) == 12
    data = {}
    for r in rows:
        t = r["timings"]
        assert r["event"] == "trial" and r["depth"] == depth
        assert r["build"] == start["builds"][r["lane"]]
        assert r["exact_prefix"] and not r["other_label"]
        assert t["cache_n"] == 0 and t["predicted_n"] == 48
        assert depth <= t["prompt_n"] < depth + 100
        assert abs(r["end"] - r["start"] - r["elapsed"]) < 1e-6
        data[r["rep"], r["phase"], r["lane"]] = r
    serial, concurrent, overlaps = [], [], []
    for rep in range(3):
        solo = [data[rep, "solo", i] for i in range(2)]
        pair = [data[rep, "paired", i] for i in range(2)]
        for a, b in zip(solo, pair):
            assert a["model"] == b["model"] and a["output_sha256"] == b["output_sha256"]
            if depth == 4096:
                assert a["prompt_sha256"] == b["prompt_sha256"]
                assert a["timings"]["prompt_n"] == b["timings"]["prompt_n"]
        assert min(r["end"] for r in solo) <= max(r["start"] for r in solo)
        overlap = min(r["end"] for r in pair) - max(r["start"] for r in pair)
        assert overlap > 0
        overlaps.append(overlap)
        serial.append(sum(r["elapsed"] for r in solo))
        concurrent.append(max(r["end"] for r in pair) - min(r["start"] for r in pair))
    print(depth, "serial / paired / overlap seconds, reduction %:",
          *[round(median(values), 3) for values in (serial, concurrent, overlaps)],
          round(100 * (1 - median(concurrent) / median(serial)), 2))
    for lane in range(2):
        for phase in ("solo", "paired"):
            group = [data[n, phase, lane] for n in range(3)]
            print(lane, phase, "prefill, decode tok/s, elapsed s:",
                  *[round(median(r["timings"][key] for r in group), 2)
                    for key in ("prompt_per_second", "predicted_per_second")],
                  round(median(r["elapsed"] for r in group), 3))


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    verify(root / "pilot.jsonl", 1024)
    verify(root / "matched.jsonl", 4096)
