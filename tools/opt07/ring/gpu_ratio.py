"""Compare fully offloaded Vulkan runs to matched four-worker decode receipts."""
from pathlib import Path
from statistics import median
import csv
import json
import sys


def read(p):
    return json.loads(p.read_text())


def rates(events, model, reference):
    keep = []
    for item in events:
        if item["model"] != model or item["event"] != "result":
            continue
        t = item["timings"]
        prompt = [int(x) for x in reference["config"]["prompt"].split(",")]
        if (item["request"]["prompt"] != prompt or t["prompt_n"] != len(prompt)
                or t["cache_n"] != 0 or item["tokens"] != reference["expected_tokens"]
                or t["predicted_n"] != len(item["tokens"])):
            raise ValueError("unmatched prompt, cache or output")
        if not item["warmup"]:
            # Same first-to-last token convention on both runners.
            keep.append(1000 * (t["predicted_n"] - 1) / t["predicted_ms"])
    stop, = [r for r in events if r["model"] == model and r["event"] == "stop"]
    if len(keep) != 5 or not any("offloaded 29/29 layers to GPU" in l for l in stop["logs"]):
        raise ValueError("missing trial or incomplete offload")
    return keep


def main(gpu, cpu):
    receipt = read(gpu / "receipt.json")
    if receipt["exit_code"] or not receipt["released"] or receipt["before"] != receipt["after"]:
        raise ValueError("GPU run or cleanup failure")
    events = [json.loads(line) for line in (gpu / "runs.jsonl").read_text().splitlines()]
    output = []
    for name, folder, table in [("q06", "sweep01", "curve.csv"),
                                ("q17", "q17-check/remaining", "comparison.csv")]:
        ref = read(cpu / folder / "receipt.json")
        if ref["exit_code"] or ref["participants"] != [10, 12, 14, 16]:
            raise ValueError("CPU receipt failure")
        gpu_rates = rates(events, name, ref)
        speed = median(gpu_rates)
        print(name, "GPU", [round(x, 3) for x in gpu_rates], "median", round(speed, 3))
        with (cpu / folder / table).open() as f:
            for r in csv.DictReader(f):
                cpus = float(r["median_tps"])
                output.append(dict(model=name, cpu_mhz=int(r["cap_mhz"]), cpu_tps=cpus,
                                   gpu_tps=round(speed, 4), speedup=round(speed/cpus, 3),
                                   cpu_runs=r["runs"]))
    with (gpu / "ratios.csv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    for row in output:
        if row["cpu_mhz"] in (480, 816, 1008, 1104, 1368):
            print(row["model"], row["cpu_mhz"], row["speedup"])


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
