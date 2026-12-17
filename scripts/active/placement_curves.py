"""Advisory single-stream decode estimates for this rig's layer splits."""
import argparse
import json
import math
from pathlib import Path

from placement_evidence import digest, strict_json

ROOT = Path(__file__).resolve().parents[2]


def rate(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError("expected positive decode speed")
    return value


def interpolate(points, n):
    """Interpolate time per token only between observed mixed-card counts."""
    if type(n) is not int or not 0 <= n <= 5:
        raise ValueError("expected 0..5 additional cards")
    if n in points:
        return points[n]
    left = max(k for k in points if k < n)
    right = min(k for k in points if k > n)
    f = (n - left) / (right - left)
    return 1 / ((1 - f) / points[left] + f / points[right])


def build(root):
    folder = root / "results/runtime_experiments"
    inputs = {}

    def read(name):
        raw = (folder / name).read_bytes()
        inputs[name] = digest(raw)
        return strict_json(raw)

    def depth(prefix, ids, suffix, model, target):
        cards = "-".join(map(str, ids))
        data = read(f"{prefix}_capacity_g{cards}_ctx{suffix}.json")
        measured = data["load"]["measured"]
        if (data["model"] != model or data["cards"] != ids
                or measured["offloaded"] != measured["layers"]
                or data["methodology"]["cache_prompt"] is not False):
            raise ValueError("unexpected reference layout")
        sample, = [s for s in data["depth_probes"] if abs(s["prompt_tokens"] - target) <= 1
                   and s["completion_tokens"] == 160]
        return rate(sample["generation_tokens_per_second"])

    moe = {n: depth("qwen3_6_35b-a3b", list(range(n + 1)), "131072_20261024",
                    "qwen3.6:35b-a3b", 68145) for n in (0, 1, 3, 5)}
    moe_pool = depth("qwen3_6_35b-a3b", [1, 2, 3, 4, 5], "89344_20261025",
                     "qwen3.6:35b-a3b", 68145)
    dense = read("qwen36_27b_split_decode_20260809.json")
    if dense["methodology"]["comparison_group"] != "qwen36-27b-q4-b10333-ctx8192-128gen-v1":
        raise ValueError("unexpected dense workload")
    dense_rates = {len(r["host_gpus"]) - 1: rate(r["generation_tokens_per_second"])
                   for r in dense["results"] if r["host_gpus"][0] == 0}
    if set(dense_rates) != {0, 1, 2, 5}:
        raise ValueError("missing dense reference")
    small, pool = [depth("qwen3_5_4b", ids, "32768_20261024", "qwen3.5:4b", 30384)
                   for ids in ([0], [1, 2, 3, 4, 5])]

    # Use the corrected UUID-selected pair only. The earlier Docker-ordinal
    # pilot mislabeled the two Pascal cards.
    def paired(device, gpu):
        trial = read(f"qwen27_1070_split_20261112_uuid_long/g0_g{gpu}_{device}/terminal.json")
        mode = trial["modes"]["3090_full"]
        samples = [mode[key]["timings"] for key in ("repeat_1", "repeat_2")]
        if (trial["status"] != "passed" or mode["status"] != "passed"
                or device not in trial["gpu_names"][gpu] or mode["gpu_visible"] != f"0,{gpu}"
                or trial["context"] != 32768 or trial["batch"] != 64
                or not all(t["prompt_n"] == 13002 and t["predicted_n"] == 128 for t in samples)):
            raise ValueError("invalid 1070 comparison")
        return sum(rate(t["predicted_ms"]) for t in samples)

    adjustment = paired("1060", 3) / paired("1070", 2)

    def curve(points, pool_ratio):
        rows = [dict(extra_cards=n, ratio=round(interpolate(points, n) / points[0], 5),
                     basis="reference" if n in points else "interpolated") for n in range(6)]
        rows.append(dict(extra_cards=None, ratio=round(pool_ratio, 5), basis="slow_pool_reference"))
        return rows

    return dict(schema="placement-curves/1", metric="decode_tps", advisory_only=True,
                scope="Single native stream, RTX 3090 Ti plus GTX 1060 6GB cards or five 1060s alone. Separate 1070 proxy from a 27B pair.",
                single_1070_vs_1060=round(adjustment, 5), sources=inputs, moe=curve(moe, moe_pool / moe[0]),
                dense=curve(dense_rates, pool / small),
                notes={"moe": "Qwen3.6 35B A3B at 68145–68146 prompt tokens",
                       "dense": "Short Qwen3.6 27B proxy. Five-card slow endpoint from Qwen3.5 4B at 30384 tokens."})


def estimate(curves, family, solo_tps):
    if family not in ("dense", "moe"):
        raise ValueError("choose dense or moe")
    return [dict(r, estimated_decode_tps=round(rate(solo_tps) * r["ratio"], 2))
            for r in curves[family]]


def model_baseline(doc, model, profile=None):
    entry = doc["registry"]["models"].get(model)
    if not entry:
        raise ValueError("unknown model ID")
    families = set(entry.get("schedule", {}).get("tags", [])) & {"dense", "moe"}
    if model == "gemma-4:12b":  # Older registry entry predates family tags.
        families.add("dense")
    if len(families) != 1:
        raise ValueError("unknown architecture. Supply family and solo speed directly")
    rows = [row for m in doc["summary"]["models"] if m["model"] == model
            for row in m.get("runtime_metrics", []) if row["workload"] == "window-64k-fixed"
            and row["slots"] == 1 and (not profile or row["profile"] == profile)]
    solo = [r for r in rows if r["devices"] == ["NVIDIA GeForce RTX 3090 Ti"]]
    if len(solo) != 1:
        raise ValueError("need one reviewed solo 64K result. Select --profile or supply family and speed")
    base = solo[0]
    matches = [r for r in rows if r["profile"] == base["profile"]
               and r["runtime_image"] == base["runtime_image"] and r["ubatch"] == base["ubatch"]]
    return families.pop(), base, matches


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", nargs="?", choices=["dense", "moe"])
    parser.add_argument("solo_tps", nargs="?", type=float, help="observed 3090 Ti decode tokens/s")
    parser.add_argument("--model", help="use the published solo 64K measurement for this model ID")
    parser.add_argument("--profile")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    family, solo, profile, measured = args.family, args.solo_tps, args.profile, []
    try:
        if args.model:
            if family or solo is not None:
                parser.error("choose --model or family and solo speed")
            doc = strict_json((ROOT / "model_library_export.json").read_bytes())
            family, base, measured = model_baseline(doc, args.model, profile)
            solo, profile = base["decode_tps"], base["profile"]
        elif not family or solo is None or profile:
            parser.error("supply --model ID or FAMILY SOLO_TPS")
        curves = build(ROOT)
        estimates = estimate(curves, family, solo)
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))
    proxy = round(solo * curves[family][1]["ratio"] * curves["single_1070_vs_1060"], 2)
    if args.json:
        print(json.dumps(dict(advisory_only=True, model=args.model, profile=profile, family=family,
                              solo_tps=solo, scope=curves["scope"], notes=curves["notes"][family],
                              estimates=estimates, single_1070_proxy_tps=proxy, measured=measured), indent=2))
        return
    print(f"{args.model or 'Manual baseline'}  {profile or ''}  {family}  |  solo {solo:.2f} tok/s")
    print("Approximate single-stream decode. Memory fit is unchecked.")
    print(f"{'Placement':<24} {'Solo %':>7} {'tok/s':>8}  Basis")
    for r in estimates:
        n = r["extra_cards"]
        label = "5 x 1060 only" if n is None else ("3090 Ti only" if not n else f"3090 Ti + {n} x 1060")
        print(f"{label:<24} {r['ratio']:>7.0%} {r['estimated_decode_tps']:>8.1f}  {r['basis']}")
    print(f"3090 Ti + 1 x 1070      {proxy / solo:>7.0%} {proxy:>8.1f}  27B pair proxy")
    print(curves["notes"][family])
    if measured:
        print("\nMeasured 64K controls (prefer these for matching placements)")
        for row in measured:
            names = " + ".join(v.removeprefix("NVIDIA GeForce ") for v in row["devices"])
            print(f"{names}  {row['decode_tps']:.2f} tok/s  layers {row['layer_split']}")


if __name__ == "__main__":
    main()
