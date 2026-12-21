"""Derive portable task scores and independent capacity facts from reviewed receipts."""
import csv
import io
import json
import re
from pathlib import Path

from placement_evidence import digest, fields, strict_json


def check(ok, why):
    if not ok:
        raise ValueError("scenario evidence: " + why)


def positive(n):
    return type(n) is int and n > 0


def row(pin, model, slots, context, verified, status, *, score=None, suffix=None, layout="single_gpu"):
    check(status in ("qualified", "failed", "incomplete"), "invalid result")
    gpu = pin.get("gpu_name")
    if layout == "single_gpu" and status != "incomplete":
        check(isinstance(gpu, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,95}", gpu), "GPU name")
    else:
        check(gpu is None, "GPU outside single-device evidence")
    return dict(model=model, profile=pin["profile"], task="code_analysis" if score is not None else "recall",
                slots=slots, context_per_slot=context, verified_input_tokens=verified, status=status,
                evidence_id=pin["id"] + "_" + (suffix or str(slots)), evidence_sha256=pin["sha256"],
                score=score, comparison_group="blind_26930d3_grounded_24" if score is not None else None,
                gpu_name=pin.get("gpu_name"),
                layout=layout)


def blind(pin, data):
    names = {"qwen3.8:27b": "qwen38", "qwen4:35b-a3b": "qwen4",
             "k2-horizon:36b-a4b": "k2", "inkling-2:mini": "inkling"}
    # Preserve the original four-model cohort. New files grade one named
    # model against the same frozen questions without rewriting prior results.
    if pin["model"] != "*":
        names = {pin["model"]: "score"}
    questions = {f"{prefix}{i:02d}" for prefix in "GS" for i in range(1, 13)}
    results = {mid: {} for mid in names}
    try:
        records = iter(list(csv.reader(io.StringIO(data.decode("utf-8")), strict=True)))
    except csv.Error as exc:
        raise ValueError("invalid blind score file") from exc
    columns = ["model", "task", "correct", "covered", "grounded", "cutoff"]
    if pin["model"] != "*":
        columns.append("seen_evidence")
    check(next(records, None) == columns,
          "invalid blind evaluation columns")
    for record in records:
        check(len(record) == len(columns), "invalid grade columns")
        mid, task, correct, covered, grounded, cutoff = record[:6]
        valid = record[6] if len(record) == 7 else "True"
        check(mid in names and task in questions and task not in results[mid], "unknown or repeated question")
        check({correct, covered, grounded, cutoff, valid} <= {"True", "False"}, "invalid grade")
        passed = correct == covered == valid == "True"
        check(passed == (grounded == "True") and not (passed and cutoff == "True"), "inconsistent grade")
        results[mid][task] = passed
    for mid, answers in results.items():
        check(answers.keys() == questions, "incomplete blind evaluation")
        yield row(pin, mid, 0, 0, 0, "qualified", score=sum(answers.values()) / len(answers),
                  suffix=names[mid], layout="model_only")


def repository64(pin, record):
    """Reviewed Harness 64K grades. Keep distinct from the historical blind arm."""
    schema = record.get("schema")
    if schema == "harness-repository/1":
        fields(record, "schema model context fixture tasks_sha256 corpus_sha256 scorer_sha256 grades loads",
               "repository trial")
        check(record["scorer_sha256"] == "b7d06de355ea7ab561f2cc05bbf381e81b25d71d9a3cac94552e7d96bc52f7a9",
              "wrong repository scorer")
        comparison_group = "harness_26930d3_64k_24"
    elif schema == "harness-repository/2":
        fields(record, "schema model context fixture tasks_sha256 corpus_sha256 research_sha256 scorer_sha256 policy grades loads",
               "repository trial")
        expected_policy = {
            "model": pin["model"], "rounds": 24, "batch_size": 3, "page_chars": 19200,
            "max_pages": 2, "max_calls": 96, "evidence_chars": 65536, "max_tokens": 8192,
            "final_tokens": 8192, "repair_attempts": 1, "stall_rounds": 3, "timeout_s": 3600,
            "context_tokens": 65536, "round_chars": 19200, "policy_version": 2,
        }
        check(record["research_sha256"] == "1c5e1709621fcb290a27e49abaf90bfc52187e546199566bb2d3f4ac4cc5dbf2"
              and record["scorer_sha256"] == "b898e2c2abad287a311a7e05eb71d17671f89a531efbe7fdc0ed9c0db5cdab88"
              and record["policy"] == expected_policy,
              "wrong repository v2 policy or method")
        comparison_group = "harness_26930d3_64k_research_v2_24"
    else:
        raise ValueError("scenario evidence: unsupported repository schema")
    check(record["model"] == pin["model"] and record["context"] == 65536
          and record["fixture"] == "26930d3"
          and record["tasks_sha256"] == "dea0da1f422de800277ccda386d4ef14bbb2607a99cecc7af131681ba4887f3b"
          and record["corpus_sha256"] == "6acb597bd74fe2e61282ac12928e0884e4d4da430cf54ebe392ef88ba3ab4adb",
          "wrong repository fixture or method")
    check(isinstance(record["loads"], list) and record["loads"], "missing load")
    for load in record["loads"]:
        fields(load, "profile gpus context released unloaded errors", "repository load")
        check(load["profile"] in ("default", "interactive") and load["context"] == 65536
              and isinstance(load["gpus"], list) and load["gpus"]
              and all(type(g) is int and g >= 0 for g in load["gpus"])
              and len(set(load["gpus"])) == len(load["gpus"])
              and load["released"] is True and load["unloaded"] is True and load["errors"] == [],
              "unverified repository load or cleanup")
    grades = record["grades"]
    expected = {f"{prefix}{i:02d}" for prefix in "GS" for i in range(1, 13)}
    check(isinstance(grades, dict) and grades.keys() == expected, "incomplete 64K grades")
    flags = "accepted correct covered seen_evidence grounded".split()
    for grade in grades.values():
        fields(grade, "accepted correct covered seen_evidence grounded peak_total cutoffs receipt_sha256",
               "repository grade")
        check(all(type(grade[f]) is bool for f in flags)
              and positive(grade["peak_total"]) and grade["peak_total"] <= 65536
              and type(grade["cutoffs"]) is int and grade["cutoffs"] >= 0
              and isinstance(grade["receipt_sha256"], str)
              and re.fullmatch("[0-9a-f]{64}", grade["receipt_sha256"])
              and grade["grounded"] == all(grade[f] for f in flags[:-1])
              and (grade["accepted"] or not grade["correct"]), "invalid 64K grade")
    check(len({g["receipt_sha256"] for g in grades.values()}) == 24, "duplicate review receipt")
    result = row(pin, pin["model"], 0, 0, 0, "qualified", suffix="score", layout="model_only",
                 score=sum(g["grounded"] for g in grades.values()) / 24)
    result.update(task="repository_review", comparison_group=comparison_group)
    yield result


def native(pin, receipt, config):
    model = pin["model"]
    check(receipt["schema"] == "native-slot-capacity/1" and receipt["model"] == model
          and receipt["topology"] == "fixed-startup-native-slots" and receipt["cases"], "native identity")
    check(receipt.get("profile", pin["profile"]) == pin["profile"], "native profile mismatch")
    check(not receipt.get("settings", {}).get("extra_args"), "unregistered native overrides")
    check(isinstance(receipt["gpus"], list) and receipt["gpus"]
          and all(type(g) is int and g >= 0 for g in receipt["gpus"])
          and len(set(receipt["gpus"])) == len(receipt["gpus"]), "invalid native GPU order")
    check(receipt["status"] == ("passed" if all(c["status"] == "passed" for c in receipt["cases"])
                                else "failed"), "inconsistent aggregate status")
    for case in receipt["cases"]:
        n, cap = case["parallel"], case["slot_context"]
        load, cleanup = case["load_response"], case["cleanup"]
        estimate, measured = load["estimate"], load["measured"]
        check(positive(n) and positive(cap) and n == case["observed_slots"] == len(case["replies"])
              and n * cap == case["total_context"] == load["ctx"] == measured["n_ctx"], "slot accounting")
        check(load["state"] == "ready" and load["model"] == model and load["gpus"] == receipt["gpus"]
              and positive(measured["layers"]) and measured["layers"] == measured["offloaded"]
              and estimate["registry_profile"] == pin["profile"]
              and Path(estimate["gguf_path"]).name == Path(config["gguf_path"]).name
              and estimate["ubatch"] == config["runtime"]["batch_size"], "runtime mismatch")
        released = cleanup["response"]
        check(cleanup["exit_code"] == 0 and released["errors"] == []
              and load["lease"] in released["leases_released"]
              and load["profile"] in released["profiles_unloaded"], "incomplete native cleanup")
        replies = case["replies"]
        check(sorted(r["slot"] for r in replies) == list(range(n))
              and len({r["code"] for r in replies}) == n, "slot isolation")
        check(all(positive(r["prompt_tokens"]) and r["prompt_tokens"] <= cap for r in replies), "invalid depth")
        check(all(isinstance(r["code"], str) and r["code"].strip() for r in replies), "empty label")
        passed = all(r["label_ok"] is True and r["answer"] == r["code"] for r in replies)
        outcome = "passed" if passed else "failed"
        check(case["all_labels_ok"] is passed and case["status"] == outcome,
              "native recall disagrees with receipt")
        yield row(pin, model, n, cap, min(r["prompt_tokens"] for r in replies) if passed else 0,
                  "qualified" if passed else "failed",
                  layout="single_gpu" if len(load["gpus"]) == 1 else "multi_gpu")


def churn(pin, record):
    check(record["capacity"] == {str(i): 16384 for i in range(4)} and [0, 1, 2, 3] in record["observed"]
          and all(record[k] is True for k in ("passed", "released", "refused_stale", "refused_extra", "replaced"))
          and len(record["canaries"]) == 6 and all(x is True for x in record["canaries"]), "churn gates")
    check({r["id_slot"] for r in record["cleanup"] if positive(r["n_erased"])} == set(range(4)),
          "churn cleanup")
    metrics = record["metrics"]
    check(len(metrics) == 6 and {r["slot"] for r in metrics[:4]} == set(range(4))
          and all(8192 <= r["prompt_tokens"] <= 16384 for r in metrics), "churn depth")
    yield row(pin, pin["model"], 4, 16384, min(r["prompt_tokens"] for r in metrics), "qualified")


def legacy(pin, record):
    chats = record["chats"]
    check(record["parallel"] == len(chats) == 8 and record["ctx_total"] == 8 * record["ctx_per_slot"]
          and record["load_rc"] == record["runtime_cleanup_rc"] == record["lease_cleanup_rc"] == 0
          and record["all_correct"] is True and len({v["code"] for v in chats}) == 8
          and all(v["code"] in v["answer"] and 0 < v["prompt_tokens"] <= record["ctx_per_slot"]
                  for v in chats), "legacy receipt")
    # No exact runtime profile was captured, even though all eight answers passed.
    yield row(pin, pin["model"], 8, record["ctx_per_slot"], min(v["prompt_tokens"] for v in chats),
              "incomplete")


def build(root, registry, resolved, *, proposed=None):
    manifest = root / "scenario_evidence.json"
    check(manifest.is_file() and not manifest.is_symlink(), "missing or linked scenario manifest")
    policy = strict_json(manifest.read_bytes())
    fields(policy, "schema receipts", "scenario manifest")
    check(policy["schema"] == "scenario-review/1" and isinstance(policy["receipts"], list), "manifest")
    rows, seen = [], set()
    for pin in policy["receipts"] + ([proposed] if proposed is not None else []):
        kind = pin["kind"]
        check(kind in {"native", "churn", "blind", "legacy", "repository64"}, "unknown receipt kind")
        named = kind in {"native", "churn"}
        fields(pin, "kind model profile path id sha256" + (" runtime_image profile_sha256 gpu_name" if named else ""),
               "scenario review")
        check(re.fullmatch(r"[a-z0-9_-]{1,80}", pin["id"]) and
              re.fullmatch(r"[a-z0-9_-]+/[a-z0-9_-]+[.](json|csv)", pin["path"]), "invalid receipt reference")
        relative = Path("results/runtime_experiments") / pin["path"]
        path = root / relative
        check(path.resolve() == root.resolve() / relative and path.is_file(), "missing or linked receipt")
        data = path.read_bytes()
        check(digest(data) == pin["sha256"] and pin["sha256"] not in seen, "changed or repeated receipt")
        seen.add(pin["sha256"])
        if named:
            cfg = resolved[pin["model"]][pin["profile"]]
            fingerprint = digest(json.dumps(cfg, sort_keys=True, separators=(",", ":")).encode())
            check(pin["profile_sha256"] == fingerprint and pin["runtime_image"] == registry["runtime_image"],
                  "profile or runtime drift")
        else:
            check(pin["profile"] == "*", "unexpected profile")
        if kind == "blind":
            # Validate the complete frozen cohort before projecting active members.
            for result in blind(pin, data):
                if pin["model"] == "*" and registry["models"][result["model"]]["status"] == "archived":
                    continue
                rows.append(result)
        else:
            record = strict_json(data)
            if kind == "repository64":
                rows.extend(repository64(pin, record))
            elif kind == "native":
                rows.extend(native(pin, record, cfg))
            elif kind == "churn":
                rows.extend(churn(pin, record))
            else:
                rows.extend(legacy(pin, record))
    check(len({r["evidence_id"] for r in rows}) == len(rows), "duplicate scenario ID")
    for r in rows:
        entry = registry["models"].get(r["model"], {})
        check(entry.get("status") == "active" and not entry.get("in_testing"), "inactive model")
    scores = [(r["model"], r["task"], r["comparison_group"]) for r in rows if r["score"] is not None]
    check(len(set(scores)) == len(scores), "duplicate task score in comparison group")
    return {"schema": "model-scenarios/1", "rows": rows}
