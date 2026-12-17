#!/usr/bin/env python3
"""Qualify reviewed interactive model-placement trials for the portable export."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import statistics
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError("placement evidence: " + message)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def hex_digest(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def strict_json(data):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "duplicate JSON property")
            result[key] = value
        return result

    def invalid_number(_):
        raise ValueError("placement evidence: non-finite JSON number")

    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=unique,
                          parse_constant=invalid_number)
    except RecursionError as exc:
        raise ValueError("placement evidence: nested JSON exceeds parser limit") from exc


def fields(value, names, label):
    require(isinstance(value, dict) and value.keys() == set(names.split()),
            f"invalid {label} fields")


def receipt_path(root, name):
    require(isinstance(name, str) and re.fullmatch(
        r"results/runtime_experiments/[A-Za-z0-9_-][A-Za-z0-9_.-]*/[A-Za-z0-9_-][A-Za-z0-9_.-]*[.]json",
        name), "expected a relative experiment JSON path")
    path = root / name
    require(path.resolve() == root.resolve() / name and path.is_file(),
            "receipt missing or linked outside experiment")
    readme = path.with_name("README.md")
    require(readme.is_file() and not readme.is_symlink() and readme.read_text().strip(),
            "missing experiment README.md")
    return path


def qualify(root, name, registry, resolved, expected=None):
    """Read the pinned trial once. Any failed layout disqualifies the comparison."""
    path = receipt_path(root, name)
    data = path.read_bytes()
    fingerprint = digest(data)
    if expected is not None:
        require(expected == fingerprint, "receipt digest changed")
    trial = strict_json(data)
    fields(trial, "schema model profile profile_sha256 gguf runtime_image inventory_generation "
           "workload comparison_id ctx ubatch parallel layouts", "trial")
    require(trial["schema"] == "placement-trials/1",
            "expected placement-trials/1")
    model, profile = trial["model"], trial["profile"]
    require(all(isinstance(trial[k], str) and trial[k] for k in (
        "model", "profile", "gguf", "runtime_image", "inventory_generation")), "invalid identity")
    entry = registry["models"].get(model, {})
    require(entry.get("status") == "active" and not entry.get("in_testing"),
            "only active, non-testing models are eligible")
    config = resolved.get(model, {}).get(profile)
    require(isinstance(config, dict), "unknown model profile")
    sha = digest(json.dumps(config, sort_keys=True, separators=(",", ":")).encode())
    require(trial["profile_sha256"] == sha and trial["gguf"] == Path(config["gguf_path"]).name
            and trial["runtime_image"] == registry["runtime_image"], "stale model or runtime identity")
    require(trial["workload"] == "interactive", "only interactive model placement is supported")
    require(isinstance(trial["comparison_id"], str)
            and re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", trial["comparison_id"]),
            "invalid comparison ID")
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", trial["inventory_generation"]),
            "missing canonical inventory generation")
    require(all(type(trial[k]) is int and trial[k] > 0 for k in ("ctx", "ubatch", "parallel")),
            "invalid context or execution shape")
    require(trial["parallel"] == config.get("runtime", {}).get("parallel", 1)
            and trial["ubatch"] <= 512 and trial["ctx"] >= trial["parallel"],
            "shape differs from supported profile")
    layouts = trial["layouts"]
    require(isinstance(layouts, list) and len(layouts) >= 2, "need at least two layouts")
    seen = set()
    reference = None
    result = []
    common = {key: trial[key] for key in (
        "model", "profile", "gguf", "profile_sha256", "runtime_image", "inventory_generation",
        "workload", "comparison_id", "ctx", "ubatch", "parallel")}
    for layout in layouts:
        fields(layout, "backend device_uids tensor_split samples", "layout")
        require(layout["backend"] in ("cuda", "vulkan", "cuda_vulkan", "metal"),
                "unknown backend")
        uids, split = layout["device_uids"], layout["tensor_split"]
        require(isinstance(uids, list) and uids and all(
            isinstance(uid, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", uid) for uid in uids)
            and len(set(uids)) == len(uids), "invalid or duplicate physical device identity")
        require((len(uids) == 1 and split is None) or
                (len(uids) > 1 and isinstance(split, str)
                 and len(split.split(",")) == len(uids)
                 and re.fullmatch(r"[1-9][0-9]*(,[1-9][0-9]*)+", split)),
                "invalid ordered tensor split")
        identity = (layout["backend"], tuple(uids), split)
        require(identity not in seen, "repeated placement")
        seen.add(identity)
        timings = []
        fingerprints = {}
        require(isinstance(layout["samples"], list) and len(layout["samples"]) >= 3,
                "need at least three samples per layout")
        for sample in layout["samples"]:
            fields(sample, "input_sha256 output_sha256 elapsed_ms quality cleanup", "sample")
            key, value = sample["input_sha256"], sample["output_sha256"]
            require(hex_digest(key) and hex_digest(value) and key not in fingerprints,
                    "bad request or output digest, or repeated input")
            require(sample["quality"] is True and sample["cleanup"] is True,
                    "failed quality or cleanup")
            elapsed = sample["elapsed_ms"]
            require(type(elapsed) in (int, float) and 0 < elapsed <= 1e12 and math.isfinite(elapsed),
                    "invalid complete request latency")
            timings.append(elapsed)
            fingerprints[key] = value
        if reference is None:
            reference = fingerprints
        require(reference == fingerprints, "input set or output parity mismatch")
        result.append(dict(common, schema="placement-evidence/1", status="validated",
                           backend=layout["backend"], device_uids=uids, tensor_split=split,
                           samples=len(timings), median_ms=statistics.median(timings),
                           best_ms=min(timings), worst_ms=max(timings),
                           quality=True, parity=True, cleanup=True,
                           evidence=Path(name).with_name("README.md").as_posix(),
                           source_receipt=name, source_receipt_sha256=fingerprint))
    return result


def reviewed(root, registry, resolved):
    """Publish only explicitly pinned trials. No automatic experiment discovery."""
    require("placement_evidence" not in registry, "raw registry cannot bypass qualification")
    manifest = root / "placement_evidence.json"
    require(not manifest.is_symlink(), "review manifest cannot be a link")
    if not manifest.exists():
        return []
    require(manifest.is_file(), "expected a regular review manifest")
    document = strict_json(manifest.read_bytes())
    fields(document, "schema receipts", "review manifest")
    require(document.get("schema") == "placement-review/1"
            and isinstance(document.get("receipts"), list), "bad review manifest")
    rows = []
    seen = set()
    for pin in document["receipts"]:
        fields(pin, "path sha256", "approval")
        require(hex_digest(pin["sha256"]), "expected reviewed receipt hash")
        group = qualify(root, pin["path"], registry, resolved, pin["sha256"])
        key = group[0]["comparison_id"]
        require(key not in seen, "duplicate comparison ID")
        seen.add(key)
        rows.extend(group)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", help="repository-relative trial JSON")
    args = parser.parse_args()
    import model_library
    root = Path(__file__).resolve().parents[2]
    registry = model_library.load_registry()
    try:
        resolved = {m: {p: model_library.resolve(m, p, registry) for p in entry["profiles"]}
                    for m, entry in registry["models"].items()}
        rows = qualify(root, args.receipt, registry, resolved)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
    print(json.dumps({"schema": "placement-review/1", "receipts": [
        {"path": args.receipt, "sha256": rows[0]["source_receipt_sha256"]}]}, indent=2))


if __name__ == "__main__":
    main()
