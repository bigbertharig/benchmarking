"""Opt-in build, fixture and comparison checks for arbitrary experiment commands."""
import hashlib
import json
import math
from pathlib import Path


def validate_case(stage, previous):
    baseline = stage.get("baseline")
    if baseline is not None and baseline not in previous:
        raise ValueError("baseline must name an earlier case")
    spec = stage.get("provenance", {})
    if not isinstance(spec, dict) or set(spec) - {"inputs", "products", "controls", "vary_inputs"}:
        raise ValueError("invalid provenance fields")
    for group in ("inputs", "products", "controls"):
        entries = spec.get(group, {})
        if not isinstance(entries, dict):
            raise ValueError(f"invalid {group}")
        for key, value in entries.items():
            if not isinstance(key, str) or not key:
                raise ValueError("empty artifact or control name")
            if group == "controls":
                if type(value) not in (str, int, float, bool) or (type(value) is float and not math.isfinite(value)):
                    raise ValueError("controls must be finite scalars")
            elif not isinstance(value, str) or not value.strip():
                raise ValueError("artifact paths must be nonempty strings")
    if stage.get("kind") == "build":
        if stage.get("load_path") != "build" or stage.get("gpus") or stage.get("freeze"):
            raise ValueError("build cases must be CPU-only and use load_path build")
        if not spec.get("inputs") or not spec.get("products"):
            raise ValueError("build requires source inputs and build products")
    elif stage.get("load_path") == "build":
        raise ValueError("load_path build is only for build cases")
    vary = spec.get("vary_inputs", [])
    if (not isinstance(vary, list) or any(not isinstance(k, str) or k not in spec.get("inputs", {}) for k in vary)
            or len(vary) != len(set(vary))):
        raise ValueError("vary_inputs must name declared inputs")
    if baseline:
        other = previous[baseline].get("provenance", {})
        if json.dumps(spec.get("controls", {}), sort_keys=True) != json.dumps(other.get("controls", {}), sort_keys=True):
            raise ValueError("baseline controls differ")
        if set(spec.get("inputs", {})) != set(other.get("inputs", {})):
            raise ValueError("baseline input names differ")


def fingerprint(path):
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"missing artifact: {path}")
    before = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    after = path.stat()
    if (before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_ino, after.st_size, after.st_mtime_ns):
        raise ValueError(f"artifact changed while reading: {path}")
    return {"sha256": digest.hexdigest(), "bytes": after.st_size}


def files(root, stage, group):
    return {key: fingerprint(root / path)
            for key, path in stage.get("provenance", {}).get(group, {}).items()}


def compare_inputs(stage, observed, reference):
    """Only explicitly varied binaries or other inputs may differ in a matched pair."""
    if set(reference) != set(observed):
        raise ValueError("baseline input names differ")
    changed = sorted(key for key in reference if reference[key] != observed[key])
    if set(changed) - set(stage.get("provenance", {}).get("vary_inputs", [])):
        raise ValueError("undeclared input drift from baseline")
    return changed


def verify_saved(root, stage, record, run_id):
    if record.get("id") != stage["id"] or record.get("status") != "passed":
        raise ValueError("stage receipt identity or status mismatch")
    if stage.get("trace"):
        trace = json.loads((Path(record["trace_dir"]) / "terminal.json").read_text())
        if trace.get("status") != "passed":
            raise ValueError("trace did not pass")
    if "provenance" in stage:
        if record.get("run_id") != run_id:
            raise ValueError("unverified run identity")
        for group in ("inputs", "products"):
            if files(root, stage, group) != record.get(group):
                raise ValueError(f"changed {group}, use a new run ID")


def missing_scripts(root, stage):
    """Check repository launchers without requiring the target hardware."""
    prefix = "/mnt/shared/plans/shoulders/benchmarking/"
    missing = []
    for arg in stage.get("command", []):
        relative = arg.removeprefix(prefix).removeprefix("./")
        if relative.startswith("scripts/") and relative.endswith((".py", ".sh")):
            if not (root / relative).is_file():
                missing.append(relative)
    return missing
