"""Review throughput independently of correctness, capacity and runtime admission."""
import argparse
import csv
import sys
import json
import math
from pathlib import Path
import re

from placement_evidence import digest, hex_digest, strict_json

ROOT = Path(__file__).resolve().parents[2]


def require(ok, reason):
    if not ok:
        raise ValueError("runtime metrics: " + reason)


def positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def summarize(samples, case):
    require(isinstance(samples, list) and len(samples) >= 2, "two or more samples required")
    prompts = set()
    for i, s in enumerate(samples):
        require(type(s["trial"]) is int and s["trial"] == i and type(s["truncated"]) is bool
                and (not s["truncated"] or case["prompt"] + case["output_cap"] == case["window"])
                and s["prompt_n"] == case["prompt"] and s["predicted_n"] == case["output_cap"]
                and all(positive(s[k]) for k in ("wall_s", "predicted_ms", "prompt_ms"))
                and hex_digest(s["prompt_sha256"]) and s["prompt_sha256"] not in prompts,
                "incomplete or duplicate sample")
        prompts.add(s["prompt_sha256"])
    n = len(samples)
    output = n * case["output_cap"]
    wall = sum(s["wall_s"] for s in samples)
    return dict(samples=n, boundary_flags=sum(s["truncated"] for s in samples),
                decode_tps=round(output * 1000 / sum(s["predicted_ms"] for s in samples), 3),
                prefill_tps=round(n * case["prompt"] * 1000 / sum(s["prompt_ms"] for s in samples), 3),
                end_to_end_tps=round(output / wall, 3), request_s=round(wall / n, 3))


def inspect(root, name, registry, resolved):
    require(re.fullmatch(r"[a-z0-9_-]+/[a-z0-9_-]+\.json", name), "bad path")
    folder = (root / "results/runtime_experiments").resolve()
    path = (folder / name).resolve()
    require(path.is_relative_to(folder), "outside receipts")
    raw = path.read_bytes()
    d = strict_json(raw)
    case = next(c for c in strict_json((root / "docs/examples/context_workloads.json").read_bytes())["cases"]
                if c["name"] == "window-64k-fixed")
    model, profile = d["model"], d["profile"]
    config = resolved.get(model, {}).get(profile)
    require(isinstance(config, dict), "unregistered model/profile")
    load, release = d["load"], d["cleanup"]
    plan, actual = load["estimate"], load["measured"]
    ids = d.get("gpus", [d.get("gpu")])
    devices = d.get("devices", [d.get("device")])
    require(d["schema"] == "runtime-speed/1" and not d.get("error") and d["case"] == case
            and load["state"] == "ready" and model == load["model"] == plan["model"]
            and d["owner"] == release["owner"] and d["cleanup_rc"] == 0 and not release["errors"]
            and load["lease"] in release["leases_released"] and load["profile"] in release["profiles_unloaded"]
            and positive(d["load_s"]) and d["finished"] > d["started"], "load or cleanup")
    require(plan["runtime_backend"] == "cuda" and plan["registry_profile"] == profile
            and plan["gguf_path"] == config["gguf_path"] and plan["use"] == "benchmark"
            and plan["parallel"] == 1 and plan["fits"] is True and hex_digest(plan["source_sha256"])
            and actual["n_ctx"] == load["ctx"] == plan["ctx"] == plan["per_slot_ctx"] == case["window"]
            and plan["ubatch"] == min(512, config["runtime"]["batch_size"])
            and actual["layers"] == actual["offloaded"] > 0, "runtime mismatch")
    require(ids == load["gpus"] == plan["gpus"] == [c["gpu"] for c in actual["cards"]]
            and ids == [c["gpu"] for c in plan["cards"]]
            and all(positive(c["model_mb"]) for c in actual["cards"])
            and all(type(c["layers"]) is int and c["layers"] >= 0 for c in plan["cards"])
            and all(type(v) is int and v >= 0 for v in ids)
            and len(set(ids)) == len(ids) == len(devices) > 0
            and all(isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9 +._-]{1,100}", v) for v in devices),
            "placement mismatch")
    pin = dict(path=name, sha256=digest(raw), runtime_image=registry["runtime_image"],
               profile_sha256=digest(json.dumps(config, sort_keys=True, separators=(",", ":")).encode()))
    values = summarize(d["samples"], case)
    return pin, model, dict(profile=profile, workload=case["name"], context=case["window"],
                            prompt_tokens=case["prompt"], output_tokens=case["output_cap"],
                            slots=1, devices=devices, layer_split=[v["layers"] for v in plan["cards"]],
                            ubatch=plan["ubatch"], runtime_image=pin["runtime_image"],
                            evidence_sha256=pin["sha256"], load_s=round(d["load_s"], 3), **values)


def reviewed(root, registry, resolved):
    path = root / "runtime_metrics.json"
    if not path.exists():
        return {}
    manifest = strict_json(path.read_bytes())
    require(manifest["schema"] == "reviewed-runtime-metrics/1", "manifest schema")
    rows, seen = {}, set()
    for pin in manifest["receipts"]:
        expected, model, row = inspect(root, pin["path"], registry, resolved)
        require(pin == expected and pin["sha256"] not in seen, "stale or duplicate review")
        seen.add(pin["sha256"])
        rows.setdefault(model, []).append(row)
    return rows


def points(root, registry, resolved):
    """Export individual trials, pairing only identical workloads with a unique solo."""
    reviewed(root, registry, resolved)
    manifest = strict_json((root / "runtime_metrics.json").read_bytes())
    rows, solos = [], {}
    for pin in manifest["receipts"]:
        raw = (root / "results/runtime_experiments" / pin["path"]).read_bytes()
        require(digest(raw) == pin["sha256"], "changed after review")
        d = strict_json(raw)
        model, case = d["model"], d["case"]
        tags = set(registry["models"][model].get("schedule", {}).get("tags", []))
        families = tags & {"dense", "moe"}
        if model == "gemma-4:12b":
            families.add("dense")
        plan = d["load"]["estimate"]
        cards = d["load"]["measured"]["cards"]
        devices = d.get("devices", [d.get("device")])
        solo = devices == ["NVIDIA GeForce RTX 3090 Ti"]
        other_mb = sum(c["model_mb"] for c, name in zip(cards, devices)
                       if name != "NVIDIA GeForce RTX 3090 Ti")
        for s in d["samples"]:
            key = (model, d["profile"], pin["profile_sha256"], pin["runtime_image"],
                   plan["ubatch"], case["name"], s["trial"], s["prompt_sha256"])
            if solo:
                solos.setdefault(key, []).append((pin["path"], s["predicted_ms"]))
            row = dict(model=model, family=next(iter(families)) if len(families) == 1 else "unknown",
                       profile=d["profile"], runtime_image=pin["runtime_image"], ubatch=plan["ubatch"],
                       workload=case["name"], context=case["window"], gpu_count=len(cards),
                       gpu_ids="|".join(str(c["gpu"]) for c in cards), devices="|".join(devices),
                       planned_layers="|".join(str(c["layers"]) for c in plan["cards"]),
                       model_mb="|".join(str(c["model_mb"]) for c in cards),
                       kv_mb="|".join(str(c.get("kv_mb", "")) for c in cards),
                       model_fraction_off_3090ti=round(other_mb / sum(c["model_mb"] for c in cards), 6),
                       trial=s["trial"], prompt_sha256=s["prompt_sha256"], prompt_n=s["prompt_n"],
                       predicted_n=s["predicted_n"], prompt_ms=s["prompt_ms"],
                       predicted_ms=s["predicted_ms"], wall_s=s["wall_s"], truncated=s["truncated"],
                       decode_tps=round(1000 * s["predicted_n"] / s["predicted_ms"], 6),
                       prefill_tps=round(1000 * s["prompt_n"] / s["prompt_ms"], 6),
                       profile_sha256=pin["profile_sha256"], receipt=pin["path"], sha256=pin["sha256"])
            rows.append((key, row))
    for key, row in rows:
        matches = solos.get(key, [])
        row["solo_receipt"] = matches[0][0] if len(matches) == 1 else ""
        row["relative_decode"] = (round(matches[0][1] / row["predicted_ms"], 6)
                                  if len(matches) == 1 else "")
        yield row


if __name__ == "__main__":
    import model_library
    parser = argparse.ArgumentParser(description=__doc__)
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--csv", action="store_true", help="export reviewed trials and matched solo ratios")
    output.add_argument("--report", action="store_true", help="show reviewed receipts as a Markdown table")
    parser.add_argument("receipts", nargs="*", help="paths relative to results/runtime_experiments")
    args = parser.parse_args()
    registry = strict_json((ROOT / "model_registry.json").read_bytes())
    resolved = {mid: {key: model_library.resolve(mid, key, registry) for key in m["profiles"]}
                for mid, m in registry["models"].items()}
    if args.csv:
        if args.receipts:
            parser.error("--csv uses the reviewed manifest only")
        writer = None
        for point in points(ROOT, registry, resolved):
            if writer is None:
                writer = csv.DictWriter(sys.stdout, fieldnames=list(point), lineterminator="\n")
                writer.writeheader()
            writer.writerow(point)
        raise SystemExit(0)
    if args.report:
        if args.receipts:
            parser.error("--report uses the reviewed manifest only")
        print("| Model | Profile | GPU order | Layers | Runs | Decode tok/s | Prefill tok/s | Output tok/s incl. prefill | Mean request s | Load s |")
        print("|---|---|---|---|---:|---:|---:|---:|---:|---:|")
        for mid, rows in sorted(reviewed(ROOT, registry, resolved).items()):
            for row in rows:
                cards = " + ".join(v.removeprefix("NVIDIA GeForce ") for v in row["devices"])
                layers = "/".join(str(n) for n in row["layer_split"])
                print(f"| {mid} | {row['profile']} | {cards} | {layers} | {row['samples']} | "
                      f"{row['decode_tps']:.2f} | {row['prefill_tps']:.1f} | {row['end_to_end_tps']:.2f} | "
                      f"{row['request_s']:.2f} | {row['load_s']:.2f} |")
        raise SystemExit(0)
    if not args.receipts:
        parser.error("supply receipts to propose or --report / --csv")
    # Only create new pins against the actual source in use. Later unrelated
    # publications remain valid as long as the pinned profile and image match.
    published = strict_json((ROOT / "model_library_export.json").read_bytes())
    pins = []
    for name in args.receipts:
        pin, model, row = inspect(ROOT, name, registry, resolved)
        trial = strict_json((ROOT / "results/runtime_experiments" / name).read_bytes())
        require(trial["load"]["estimate"]["source_sha256"] == published["source_sha256"]
                and published["resolved_profiles"][model][row["profile"]] == resolved[model][row["profile"]]
                and published["registry"]["runtime_image"] == registry["runtime_image"], "wrong source")
        pins.append(pin)
    print(json.dumps(dict(schema="reviewed-runtime-metrics/1", receipts=pins), indent=2))
