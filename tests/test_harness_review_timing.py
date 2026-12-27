import json
import runpy
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest


timing = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/active/harness_review_timing.py"))


def data(event):
    return b"data: " + json.dumps(event).encode() + b"\n"


def test_stream_timing_includes_reasoning_and_visible_answer():
    lines = [
        data({"choices": [{"delta": {"role": "assistant"}}]}),
        data({"choices": [{"delta": {"reasoning_content": "private reasoning"}}]}),
        data({"choices": [{"delta": {"content": "{"}}]}),
        data({"choices": [{"delta": {"content": "}"}, "finish_reason": "stop"}]}),
        data({"usage": {"prompt_tokens": 30, "completion_tokens": 15},
              "timings": {"prompt_ms": 12, "predicted_ms": 7, "extra": 4}}),
        b"data: [DONE]\n",
    ]
    answer, finish, usage = timing["stream_completion"](lines, 100, clock=iter(range(101, 106)).__next__)
    assert (answer, finish) == ("{}", "stop")
    assert usage["benchmark_timing"] == {
        "first_reasoning_s": 2, "first_generated_s": 2, "first_visible_s": 3,
        "last_visible_s": 4, "prompt_ms": 12, "predicted_ms": 7,
    }


def test_stream_rejects_truncated_or_usage_free_completion():
    with pytest.raises(RuntimeError, match="completion stream ended"):
        timing["stream_completion"]([b"data: [DONE]\n"], 0)


def test_timed_review_preserves_structured_request_and_research_and_final_roles():
    requests = []

    @contextmanager
    def open_stream(body):
        requests.append(body)
        yield [
            data({"choices": [{"delta": {"content": "{}"}, "finish_reason": "stop"}]}),
            data({"usage": {"completion_tokens": 2}}),
            b"data: [DONE]\n",
        ]

    def conduct(index, task, model, ask):
        return [ask("task", final=final, max_tokens=8) for final in [False, True]]

    review = SimpleNamespace(SYSTEM="Return JSON.", FINALISTS={"model": None}, conduct=conduct)
    records = timing["timed_review"](review, SimpleNamespace(cross_check=False), {}, "model", "local", open_stream)
    assert len(records) == 2
    assert requests[0] == {
        "model": "local", "temperature": 0.0, "max_tokens": 8,
        "messages": [{"role": "system", "content": "Return JSON. You may use only the listed CPU tools."},
                     {"role": "user", "content": "task"}],
        "response_format": {"type": "json_object"}, "stream": True,
        "stream_options": {"include_usage": True},
        "chat_template_kwargs": {"reasoning_effort": "none"},
    }
    assert requests[1]["messages"][0]["content"] == (
        "Return JSON. Research is over. Return a final answer only. No tools are available."
    )
    assert all(record[2]["benchmark_timing"]["task_offset_s"] >= 0 for record in records)


def test_metrics_preserve_explicit_zero_and_omit_private_fields():
    record = {
        "seconds": 5.0,
        "events": [
            {"phase": "research", "seconds": 2.0, "output": "private",
             "tools": [{"seconds": 0.3, "action": ["private"]}],
             "usage": {"prompt_tokens": 22, "completion_tokens": 10,
                       "prompt_tokens_details": {"cached_tokens": 0},
                       "benchmark_timing": {"first_visible_s": 1.1, "extra": 12}}},
            {"phase": "final", "seconds": 2.0, "tools": [],
             "usage": {"completion_tokens": 0, "usage_unreported": True}},
        ],
    }
    result = timing["timing_details"](record)
    assert result["task_wall_s"] == 5
    assert result["tool_s"] == 0.3
    assert result["other_task_s"] == 0.7
    assert result["turns"][0]["cached_prompt_tokens"] == 0
    assert result["turns"][0]["first_visible_s"] == 1.1
    assert result["turns"][1]["cached_prompt_tokens"] is None
    assert result["turns"][1]["completion_tokens"] is None
    assert "private" not in json.dumps(result)
    assert "extra" not in result["turns"][0]


def test_reasoning_only_cutoff_has_timing_without_a_visible_answer():
    record = {"seconds": 10.0, "events": [
        {"phase": "research", "finish": "length", "seconds": 10.0, "tools": [],
         "usage": {"prompt_tokens": 40, "completion_tokens": 8192,
                   "benchmark_timing": {"first_reasoning_s": 1.0}}},
    ]}
    turns = timing["timing_details"](record)["turns"]
    turn, = turns
    assert "first_visible_s" not in turn
    assert timing["has_complete_turn_timing"](turns)
    assert not timing["has_complete_turn_timing"]([dict(turn, finish_reason="stop")])
    assert not timing["has_complete_turn_timing"]([dict(turn, prompt_tokens=None)])
