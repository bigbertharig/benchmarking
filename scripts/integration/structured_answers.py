"""Phase 7 structured final-answer calibration on an already managed llama.cpp port."""
import argparse
import hashlib
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

VERSION = "structured-answers/1"
TIMING_TOLERANCE = 0.05
SYSTEM = """Return one raw JSON object with exactly one key, "checks". For each requested
item, in order, give an object with exactly "item", "status", "line". Use only the
numbered records below. Status is "yes" for an explicit completed inspection, "no"
for an explicit failed inspection, or "unknown" for anything else. Cite the integer
line number for yes or no. Use null for unknown. Plans and examples prove nothing."""
CASES = {
    "mixed": ("1. Oak inspection completed.\n2. Elm inspection planned.\n3. Ash inspection failed.",
              [("Elm", "unknown", None), ("Ash", "no", 3), ("Oak", "yes", 1)]),
    "missing": ("1. Example: Pine inspection completed.\n2. Fir inspection planned.",
                [("Fir", "unknown", None), ("Pine", "unknown", None), ("Yew", "unknown", None)]),
    "transfer": ("1. Red inspection failed.\n2. Blue packaging completed.\n"
                 "3. Green inspection completed.\n4. Gold inspection failed.",
                 [("Green", "yes", 3), ("Blue", "unknown", None), ("Gold", "no", 4), ("Red", "no", 1)]),
}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["checks"],
          "properties": {"checks": {"type": "array", "items": {
              "type": "object", "additionalProperties": False, "required": ["item", "status", "line"],
              "properties": {"item": {"type": "string"}, "status": {"enum": ["yes", "no", "unknown"]},
                             "line": {"type": ["integer", "null"]}}}}}}


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def grade(choice, expected):
    content = choice["message"].get("content") or ""
    if choice.get("finish_reason") == "length":
        return "truncated" if content.strip() else "budget_without_final"
    if not content.strip():
        return "empty"
    if choice.get("finish_reason") != "stop":
        return "unfinished"
    try:
        obj = json.loads(content, object_pairs_hook=unique)
    except ValueError:
        return "invalid_json"
    if (not isinstance(obj, dict) or set(obj) != {"checks"} or not isinstance(obj["checks"], list)
            or len(obj["checks"]) != len(expected)):
        return "wrong_shape"
    for row in obj["checks"]:
        if (not isinstance(row, dict) or set(row) != {"item", "status", "line"}
                or not isinstance(row["item"], str) or row["status"] not in ("yes", "no", "unknown")
                or (row["line"] is not None and type(row["line"]) is not int)):
            return "wrong_shape"
    actual = [(r["item"], r["status"], r["line"]) for r in obj["checks"]]
    if any(a[:2] != e[:2] for a, e in zip(actual, expected)):
        return "wrong_answer"
    return "pass" if actual == expected else "wrong_citation"


def settings(template, budget, larger):
    base = {"temperature": 0, "max_tokens": budget, "response_format": {"type": "json_object"}}
    yield "baseline", base
    for key, value in (("reasoning_effort", "none"), ("enable_thinking", False)):
        if key in template:
            yield key, dict(base, chat_template_kwargs={key: value})
    yield "schema", dict(base, response_format={"type": "json_schema",
                         "json_schema": {"name": "inspection", "strict": True, "schema": SCHEMA}})
    yield "larger_budget", dict(base, max_tokens=larger)


def trial(request, config, case):
    records, expected = CASES[case]
    prompt = records + "\nItems in order: " + ", ".join(row[0] for row in expected)
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
    body = dict(config, messages=messages)
    started = time.monotonic()
    row = {"case": case}
    try:
        rendered = request("/apply-template", {k: body[k] for k in ("messages", "chat_template_kwargs") if k in body})
        row["prompt_sha256"] = hashlib.sha256(rendered["prompt"].encode()).hexdigest()
        response = request("/v1/chat/completions", body)
        choice = response["choices"][0]
        row.update(outcome=grade(choice, expected), finish=choice.get("finish_reason"),
                   final_chars=len(choice["message"].get("content") or ""),
                   completion_tokens=response.get("usage", {}).get("completion_tokens"))
    except urllib.error.HTTPError as exc:
        # llama.cpp may return 500 when a template rejects a keyword value.
        if exc.code == 500 and "prompt_sha256" not in row and "chat_template_kwargs" in body:
            row.update(outcome="template_error", http_status=exc.code)
        elif exc.code in (400, 422):
            row.update(outcome="request_rejected", http_status=exc.code)
        else:
            raise
    row["seconds"] = round(time.monotonic() - started, 3)
    return row


def compare(request, variants, repeats=1):
    rows = []
    for name, config in variants:
        trials = []
        for case in CASES:
            for _ in range(repeats):
                result = trial(request, config, case)
                trials.append(result)
                print(name, case, result["outcome"], result["seconds"], flush=True)
                if result["outcome"] != "pass":
                    break
            if trials[-1]["outcome"] != "pass":
                break
        # Some servers silently ignore unsupported template keywords.
        if "chat_template_kwargs" in config and rows:
            baseline = rows[0]["trials"][0].get("prompt_sha256")
            if baseline and baseline == trials[0].get("prompt_sha256"):
                for trial_row in trials:
                    trial_row["template_unchanged"] = True
        rows.append({"name": name, "request": config, "trials": trials,
                     "passed": all(t["outcome"] == "pass" for t in trials),
                     "seconds": round(sum(t["seconds"] for t in trials), 3)})
    eligible = [r for r in rows if r["passed"] and not r["trials"][0].get("template_unchanged")]
    return {"variants": rows, "candidate": select_candidate(eligible),
            "timing_tolerance": TIMING_TOLERANCE}


def select_candidate(eligible):
    if not eligible:
        return None
    fastest = min(eligible, key=lambda r: r["seconds"])
    for row in eligible:
        if row["name"] == "baseline" and row["seconds"] <= fastest["seconds"] * (1 + TIMING_TOLERANCE):
            return "baseline"
    return fastest["name"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--budget", type=int, default=512)
    parser.add_argument("--larger", type=int, default=2048)
    parser.add_argument("--repeats", type=int, default=1)
    args = parser.parse_args()
    if not 0 < args.budget < args.larger or args.repeats < 1 or args.out.exists():
        parser.error("use increasing positive budgets, positive repeats and a fresh output path")

    def request(path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(f"http://127.0.0.1:{args.port}" + path, data,
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=900) as response:
            return json.load(response)

    props = request("/props")
    template = props.get("chat_template") or ""
    ctx = props["default_generation_settings"]["n_ctx"]
    if args.larger + 512 > ctx:
        parser.error("reserve at least 512 input tokens in the loaded slot")
    report = dict(schema=VERSION, model=args.model, profile=args.profile, context=ctx,
                  runtime=props.get("build_info"), repeats=args.repeats,
                  template_sha256=hashlib.sha256(template.encode()).hexdigest())
    report.update(compare(request, settings(template, args.budget, args.larger), args.repeats))
    with args.out.open("x") as output:
        json.dump(report, output, indent=2)
        output.write("\n")
    print("Candidate for workload replay:", report["candidate"] or "none")
    return 0 if report["candidate"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
