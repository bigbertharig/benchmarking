"""Inspect native lm-eval results and compare like-for-like full task metrics."""
import argparse
import json
from pathlib import Path


def rows(data):
    for task, metrics in data["results"].items():
        counts = data.get("n-samples", {}).get(task, {})
        config = data.get("configs", {}).get(task, {})
        protocol = {
            "lm_eval": data.get("lm_eval_version"),
            "task_version": data.get("versions", {}).get(task),
            "task_hash": data.get("task_hashes", {}).get(task),
            "shots": data.get("n-shot", {}).get(task),
            "fewshot_as_multiturn": data.get("fewshot_as_multiturn"),
            "system_sha": data.get("system_instruction_sha"),
            "template_sha": data.get("chat_template_sha"),
            "generation": config.get("generation_kwargs"),
            "dataset": config.get("dataset_path"),
            "split": config.get("test_split") or config.get("validation_split"),
        }
        for key, score in metrics.items():
            if type(score) not in (int, float) or "_stderr" in key:
                continue
            yield dict(model=data.get("model_name"), task=task, metric=key, score=score,
                       samples=counts, protocol=protocol)


def compare(data, reference=None):
    other = {(r["task"], r["metric"]): r for r in rows(reference)} if reference else {}
    report = []
    for row in rows(data):
        counts = row["samples"]
        full = bool(counts.get("original")) and counts["original"] == counts.get("effective")
        row["scope"] = "full" if full else "partial_or_unknown"
        if reference is not None:
            ref = other.get((row["task"], row["metric"]))
            issues = []
            if not ref:
                issues.append("missing task or metric")
            else:
                row["reference_score"] = ref["score"]
                if not full or counts != ref["samples"]:
                    issues.append("incomplete or different sample counts")
                for field, value in row["protocol"].items():
                    if value != ref["protocol"][field]:
                        issues.append("different " + field)
                    elif value is None and field not in ("system_sha", "template_sha", "generation"):
                        issues.append("unknown " + field)
                for field in ("system_instruction_sha", "chat_template_sha", "system_instruction", "chat_template"):
                    if field not in data or field not in reference or data[field] != reference[field]:
                        issues.append("check " + field)
            row["issues"] = issues
            if not issues:
                row["score_delta"] = row["score"] - ref["score"]
        report.append(row)
    if not report:
        raise ValueError("no numeric task metrics in result")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result", type=Path)
    parser.add_argument("--reference", type=Path, help="another native results JSON file")
    args = parser.parse_args()
    data = json.loads(args.result.read_text())
    reference = json.loads(args.reference.read_text()) if args.reference else None
    print(json.dumps(compare(data, reference), indent=2))


if __name__ == "__main__":
    main()
