"""Local conversation diagnostics for a managed endpoint. Never a leaderboard score."""
import argparse
import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

# Each conversation starts with an empty history. A failed generation breaks that history.
DIALOGS = {
    "correction": [
        ("Remember the meeting is in Oslo on Tuesday. Reply OK only.", "OK"),
        ("Correction, move it to Friday. Reply OK only.", "OK"),
        ("Give the final city and day as City, Day. Nothing else.", "Oslo, Friday")],
    "memory": [
        ("The parcel code is V7K2. Reply OK only.", "OK"),
        ("What is 9 plus 4? Reply with the number only.", "13"),
        ("Repeat just the parcel code I gave you.", "V7K2")],
    "follow_up": [
        ("Our basket contains 12 apples. Reply OK only.", "OK"),
        ("We used 5 of them. How many remain? Give only the number.", "7"),
        ("Then we bought 6 more. Give only the new total.", "13")],
    "revision": [
        ("Remember the ordered list pine, oak, ash. Reply OK only.", "OK"),
        ("Replace oak with elm. Reply OK only.", "OK"),
        ("Return the updated list with comma and space separators, nothing else.", "pine, elm, ash")],
    "instruction": [("Write only the last word in 'rivers flow north' in uppercase.", "NORTH")],
    "reasoning": [("Ada is older than Ben. Ben is older than Cal. Give only the youngest name.", "Cal")],
    "missing": [("Report only the price in this record, or UNKNOWN if absent. Record: 5 red boxes.", "UNKNOWN")],
    "json": [('Return only a JSON object with one key "count" set to the integer 7.', {"count": 7})],
    "extraction": [("Order A ships May 8. Order B ships May 3. Give only B's date as Month D.", "May 3")],
    "summary": [("Summarize in at most 12 words. Include the new day and venue, omit old details. "
                 "The market moved from Monday at Park Hall to Sunday at Elm Hall.", None)],
    "conversation": [("A friend asks how to keep tea warm. Give one practical tip in under 30 words.", None)],
    "clarification": [("I want to book a table but haven't told you when. Ask one short question about timing.", None)],
}


def grade(name, expected, choice):
    text = (choice["message"].get("content") or "").strip()
    if choice.get("finish_reason") == "length":
        return "truncated" if text else "budget_without_final"
    if not text:
        return "empty"
    if choice.get("finish_reason") != "stop":
        return "unfinished"
    if re.search(r"</?think(?:ing)?>", text, re.I):
        return "thinking_tags"
    if isinstance(expected, dict):
        try:
            pairs = json.loads(text, object_pairs_hook=tuple)
        except ValueError:
            return "invalid_json"
        ok = pairs == (("count", 7),) and type(pairs[0][1]) is int
    elif name == "summary":
        ok = (len(text.split()) <= 12 and "sunday" in text.lower() and "elm hall" in text.lower()
              and not re.search(r"monday|park hall", text, re.I))
    elif name == "conversation":
        ok = 2 <= len(text.split()) < 30
    elif name == "clarification":
        ok = text.count("?") == 1 and bool(re.search(r"\b(when|time|date|day)\b", text, re.I))
    else:
        if text != expected and text.strip("*_`") == expected:
            return "format_mismatch"
        ok = text == expected
    return "pass" if ok else "mismatch"


def settings(template, budget, larger, calibrate):
    base = {"temperature": 0, "max_tokens": budget}
    yield "baseline", base, ""
    if calibrate:
        for key, value in (("reasoning_effort", "none"), ("enable_thinking", False)):
            if key in template:
                yield key, dict(base, chat_template_kwargs={key: value}), ""
        yield "larger_budget", dict(base, max_tokens=larger), ""
        yield "concise", base, "Give a concise final answer. Follow the requested format exactly."
        yield "sampling", dict(base, temperature=0.3), ""


def evaluate(request, config, system, repeats):
    rows = []
    for repeat in range(repeats):
        for name, turns in DIALOGS.items():
            messages = [{"role": "system", "content": system}] if system else []
            for index, (prompt, expected) in enumerate(turns):
                messages.append({"role": "user", "content": prompt})
                start = time.monotonic()
                try:
                    choice = request("/v1/chat/completions", dict(config, messages=messages))["choices"][0]
                except urllib.error.HTTPError as exc:
                    if exc.code not in (400, 422) and not (exc.code == 500 and "chat_template_kwargs" in config):
                        raise
                    rows.append(dict(case=name, turn=index, repeat=repeat, outcome="request_error",
                                     http_status=exc.code, seconds=round(time.monotonic() - start, 3)))
                    return rows
                outcome = grade(name, expected, choice)
                row = dict(case=name, turn=index, repeat=repeat, outcome=outcome,
                           finish=choice.get("finish_reason"), seconds=round(time.monotonic() - start, 3))
                rows.append(row)
                if outcome not in ("pass", "mismatch", "format_mismatch", "invalid_json"):
                    break
                text = choice["message"]["content"]
                if expected is None or outcome != "pass":
                    row["review"] = text
                messages.append({"role": "assistant", "content": text})
    return rows


def compare(request, variants, repeats):
    results = []
    total = sum(map(len, DIALOGS.values())) * repeats
    for name, config, system in variants:
        rows = evaluate(request, config, system, repeats)
        passed = sum(r["outcome"] == "pass" for r in rows)
        seconds = round(sum(r["seconds"] for r in rows), 3)
        print(f"{name}: {passed}/{total} checks, {len(rows)} attempted, {seconds}s", flush=True)
        results.append(dict(name=name, request=config, system=system, checks=rows,
                            passed=passed, skipped=total-len(rows), seconds=seconds))
    eligible = [v for v in results if v["passed"] == total]
    winner = min(eligible, key=lambda v: v["seconds"], default=None)
    if winner and results[0] in eligible and results[0]["seconds"] <= winner["seconds"] * 1.05:
        winner = results[0]
    return dict(planned_per_variant=total, variants=results, candidate=winner["name"] if winner else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--calibrate", action="store_true")
    parser.add_argument("--budget", type=int, default=512)
    parser.add_argument("--larger", type=int, default=2048)
    parser.add_argument("--repeats", type=int, default=1)
    args = parser.parse_args()
    if args.out.exists() or args.repeats < 1 or not 0 < args.budget < args.larger:
        parser.error("use a fresh report path, positive repeats and increasing positive budgets")

    def request(path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(f"http://127.0.0.1:{args.port}" + path, data,
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=900) as response:
            return json.load(response)

    props = request("/props")
    template = props.get("chat_template") or ""
    context = props["default_generation_settings"]["n_ctx"]
    if (args.larger if args.calibrate else args.budget) + 512 > context:
        parser.error("reserve at least 512 prompt tokens in the loaded slot")
    report = dict(schema="chat-readiness/1", model=args.model, profile=args.profile,
                  context=context, runtime=props.get("build_info"), repeats=args.repeats,
                  template_sha256=hashlib.sha256(template.encode()).hexdigest(),
                  cases_sha256=hashlib.sha256(json.dumps(DIALOGS).encode()).hexdigest())
    report.update(compare(request, settings(template, args.budget, args.larger, args.calibrate), args.repeats))
    with args.out.open("x") as output:
        json.dump(report, output, indent=2)
        output.write("\n")
    print("Review open answers before accepting a candidate:", report["candidate"] or "none")
    # A scored mismatch is evidence. Only an unusable run should trigger job recovery.
    return 0 if any(row["outcome"] in ("pass", "mismatch", "format_mismatch", "invalid_json")
                    for v in report["variants"] for row in v["checks"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
