"""Export one successful trial for offline review. Never copy raw worker fields."""
import argparse
import hashlib
import json
import re
from pathlib import Path

if __package__:
    from .flash_summary import summarize
else:
    from flash_summary import summarize


def export(raw, manifest):
    record = json.loads(raw)
    digest = hashlib.sha256(raw).hexdigest()
    if (manifest["receipt_sha256"] != digest or record["run_id"] != manifest["run_id"]
            or record["state"] != "completed"):
        raise ValueError("wrong receipt or incomplete trial")
    identity = {k: manifest[k] for k in (
        "run_id", "model", "engine", "build_sha256", "model_sha256", "settings_sha256",
        "hardware_sha256", "receipt_sha256")}
    for k, value in identity.items():
        pattern = "[a-f0-9]{64}" if k.endswith("_sha256") else "[a-zA-Z0-9][a-zA-Z0-9._:+-]{0,127}"
        if not isinstance(value, str) or not re.fullmatch(pattern, value):
            raise ValueError(f"invalid {k}")
        if k in record and record[k] != value:
            raise ValueError(f"conflicting {k}")
    engine = identity["engine"]
    if engine == "strata":
        summary = summarize(record, identity["run_id"])
        if summary["status"] != "completed":
            raise ValueError("Strata samples require review")
        phase = summary["phase"]
        if phase == "9C":
            points = [[n, 1, 2] for n in record["design"]["depth_curve_tokens"]]
        else:
            points = [[record["phase_9b_depth"] * 1000, n, n] for n in record["chat_counts"]]
    elif engine in ("magnitude", "custom"):
        # Require a producer adapter with explicit identity and exhaustive sample checks.
        if record["schema"] != "runtime-trial/1" or any(
                record.get(k) != v for k, v in identity.items() if k != "receipt_sha256"):
            raise ValueError("missing trial identity")
        phase = "trial"
        points = []
        for case in record["cases"]:
            n, width, count = (case[k] for k in ("prompt_tokens", "slots", "expected"))
            if (case["oom"] is not False or len(case["samples"]) != count
                    or any(s["passed"] is not True or type(s["prompt_tokens"]) is not int
                           or s["prompt_tokens"] <= 0 or abs(s["prompt_tokens"] - n) > 16
                           for s in case["samples"])):
                raise ValueError("incomplete or failed trial")
            points.append([n, width, count])
    else:
        raise ValueError("unsupported engine")
    if (not 1 <= len(points) <= 128 or any(type(i) is not int or not 0 < i <= 2**31-1
                                            for point in points for i in point)
            or len({(n, w) for n, w, _ in points}) != len(points)):
        raise ValueError("invalid trial points")
    return dict(schema="runtime-evidence/1", **identity, phase=phase, points=sorted(points))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        result = export(args.receipt.read_bytes(), json.loads(args.manifest.read_bytes()))
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(result, sort_keys=True) + "\n")
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        parser.error(str(exc))
