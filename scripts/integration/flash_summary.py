"""Reduce a local Strata 9B/9C receipt to bounded counts without exporting prompts."""
from __future__ import annotations


def summarize(record, run_id, *, tolerance=16):
    if tolerance not in (16, 128):
        raise ValueError("unsupported tolerance")
    if not run_id or record.get("run_id") != run_id:
        raise ValueError("wrong run")
    result = dict(schema="benchmark-samples/1", status="failed", valid=0, expected=0)
    if record.get("state") != "completed":
        return result
    lanes = record["strata"]
    if not lanes or record.get("magnitude") is not None:
        raise ValueError("expected Strata only")
    curve = record.get("phase_9c_depth_curve") is True
    result["phase"] = "9C" if curve else "9B"
    result["tolerance"] = tolerance
    if curve:
        targets = record["design"]["depth_curve_tokens"]
        if (len(lanes) != 1 or not targets or len(set(targets)) != len(targets)
                or any(type(n) is not int or n <= 0 for n in targets)):
            raise ValueError("invalid curve design")
        expected = {(depth, repeat) for depth in targets for repeat in (1, 2)}
        result["expected"] = len(expected)
    else:
        widths = record["chat_counts"]
        if (not widths or len(set(widths)) != len(widths) or
                any(type(w) is not int or w < 1 for w in widths)):
            raise ValueError("invalid widths")
        expected = set(widths)
        result["expected"] = sum(widths)
    for lane in lanes:
        events = lane.get("cgroup_memory_events") or {}
        if events.get("oom") or events.get("oom_kill"):
            result["reason"] = "memory_pressure"
            return result
        if lane["state"] != "completed":
            continue
        if curve:
            samples = lane["depth_curve"]
        else:
            trial = lane["capacity_trial"]
            width = trial["configured_slots"]
            if width not in expected or len(trial["chats"]) > width:
                raise ValueError("duplicate or unexpected width")
            expected.remove(width)
            target = trial["target_prompt_tokens_per_chat"]
            if target != record["phase_9b_depth"] * 1000:
                raise ValueError("unexpected target")
            samples = trial["chats"]
        valid = 0
        for sample in samples:
            if curve:
                target = sample["target_prompt_tokens"]
                key = target, sample["repeat"]
                if key not in expected:
                    raise ValueError("duplicate or unexpected depth sample")
                expected.remove(key)
            tokens = (sample.get("usage") or {}).get("prompt_tokens")
            if (sample.get("correct") is True and not sample.get("foreign_marker")
                    and type(tokens) is int and tokens > 0
                    and abs(tokens - target) <= tolerance):
                valid += 1
        declared = lane["valid_depth_samples"] if curve else trial["passed"]
        if type(declared) is not int or not 0 <= declared <= len(samples):
            raise ValueError("invalid worker count")
        result["valid"] += min(valid, declared)
    result["status"] = "completed" if result["valid"] == result["expected"] else "review"
    return result
