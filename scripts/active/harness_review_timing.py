"""Measure repository-review requests and export numeric timing evidence."""

from __future__ import annotations

import json
import math
import time


def number(value):
    return value if type(value) in (int, float) and 0 <= value < math.inf else None


def stream_completion(lines, started, *, clock=time.monotonic):
    """Read OpenAI-compatible SSE and return the worker's normal answer tuple."""
    fragments = []
    timing = {}
    finish = usage = None
    done = False
    for line in lines:
        if isinstance(line, bytes):
            line = line.decode("utf-8")
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            done = True
            break
        now = clock() - started
        event = json.loads(data)
        if "error" in event:
            raise RuntimeError("runtime reported a completion stream error")
        if event.get("usage") is not None:
            usage = event["usage"]
        engine = event.get("timings") or {}
        for key in ("queue_ms", "prompt_ms", "predicted_ms"):
            if (value := number(engine.get(key))) is not None:
                timing[key] = value
        for choice in event.get("choices", []):
            finish = choice.get("finish_reason") or finish
            delta = choice.get("delta") or {}
            if delta.get("reasoning_content") or delta.get("reasoning"):
                timing.setdefault("first_reasoning_s", now)
                timing.setdefault("first_generated_s", now)
            if delta.get("content"):
                timing.setdefault("first_generated_s", now)
                timing.setdefault("first_visible_s", now)
                timing["last_visible_s"] = now
                fragments.append(delta["content"])
    if not done or finish is None or not isinstance(usage, dict) or number(usage.get("completion_tokens")) is None:
        raise RuntimeError("completion stream ended without terminal event, finish reason, or usage")
    return "".join(fragments), finish, dict(usage, benchmark_timing=timing)


def timed_review(review, index, task, model, model_id, open_stream, *, prompt_suffix=""):
    """Use the frozen research policy and structured prompt with a timed transport."""
    task_started = time.monotonic()

    def ask(prompt, *, final, max_tokens):
        system = review.SYSTEM + (
            " Research is over. Return a final answer only. No tools are available."
            if final else " You may use only the listed CPU tools."
        )
        body = {
            "model": model_id,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": prompt + prompt_suffix}],
            "temperature": 0.0,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if model in review.FINALISTS and review.FINALISTS[model] is None:
            body["chat_template_kwargs"] = {"reasoning_effort": "none"}
        started = time.monotonic()
        with open_stream(body) as lines:
            answer, finish, usage = stream_completion(lines, started)
        usage["benchmark_timing"]["task_offset_s"] = started - task_started
        return answer, finish, usage

    if index.cross_check:
        raise ValueError("timed review expects a standalone task")
    return review.conduct(index, task, model, ask)


def timing_details(record):
    """Omit prompts, output text, tool arguments, and unrecognized API fields."""
    turns = []
    tool_seconds = 0.0
    model_seconds = 0.0
    for event in record["events"]:
        usage = event["usage"]
        prompt_details = usage.get("prompt_tokens_details") or {}
        completion_details = usage.get("completion_tokens_details") or {}
        timing = usage.get("benchmark_timing") or {}
        seconds = event["seconds"]
        turn_tool_seconds = sum(tool["seconds"] for tool in event["tools"])
        model_seconds += seconds
        tool_seconds += turn_tool_seconds
        turn = {
            "phase": event["phase"],
            "finish_reason": event.get("finish") if event.get("finish") in ("stop", "length", "content_filter",
                                                                           "tool_calls") else None,
            "model_s": round(seconds, 6),
            "tool_s": round(turn_tool_seconds, 6),
            "prompt_tokens": number(usage.get("prompt_tokens")),
            "cached_prompt_tokens": number(prompt_details.get("cached_tokens")),
            "completion_tokens": number(usage.get("completion_tokens")) if not usage.get("usage_unreported") else None,
            "reasoning_tokens": number(completion_details.get("reasoning_tokens")),
        }
        for key in ("task_offset_s", "first_generated_s", "first_reasoning_s", "first_visible_s",
                    "last_visible_s", "queue_ms", "prompt_ms", "predicted_ms"):
            if (value := number(timing.get(key))) is not None:
                turn[key] = round(value, 6)
        turns.append(turn)
    wall_seconds = record["seconds"]
    return {
        "task_wall_s": round(wall_seconds, 6),
        "tool_s": round(tool_seconds, 6),
        "other_task_s": round(max(0.0, wall_seconds - model_seconds - tool_seconds), 6),
        "turns": turns,
    }


def has_complete_turn_timing(turns):
    """A reasoning-only cutoff has no time to first visible content."""
    return bool(turns) and all(
        turn["prompt_tokens"] is not None
        and turn["completion_tokens"] is not None
        and (
            "first_visible_s" in turn
            or (turn["finish_reason"] == "length" and "first_reasoning_s" in turn)
        )
        for turn in turns
    )
