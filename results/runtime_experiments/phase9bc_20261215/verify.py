#!/usr/bin/env python3
"""Recalculate the published Phase 9B/9C conclusions from local receipts."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load(name: str) -> dict:
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def passed_slots(name: str, expected: list[int]) -> list[dict]:
    receipt = load(name)
    assert receipt["status"] == "passed"
    cases = receipt["cases"]
    assert [row["parallel"] for row in cases] == expected
    assert all(row["status"] == "passed" and row["all_labels_ok"] for row in cases)
    for row in cases:
        assert row["parallel"] == row["observed_slots"] == len(row["replies"])
        assert all(reply["label_ok"] for reply in row["replies"])
        assert row["cleanup"]["exit_code"] == 0
        assert not row["cleanup"]["response"]["errors"]
    return cases


inkling = passed_slots("inkling-native-slots.json", [2, 4, 8])
k2 = passed_slots("k2-native-slots.json", [2])
ripple = passed_slots("ripple-native-slots.json", [2, 4])
failed = load("inkling-native-slots-32token-failure.json")
assert failed["status"] == "failed" and failed["cases"][0]["all_labels_ok"] is False

calibration = passed_slots("ripple-fourcard-16k.json", [1])[0]
shallow = passed_slots("ripple-fourcard-16k-final.json", [1])[0]
deep = passed_slots("ripple-fourcard-16k-deep.json", [1])[0]
assert calibration["load_response"]["tensor_split"] == "48,10,14,9"
for row in (shallow, deep):
    assert row["load_response"]["tensor_split"] == "47,10,14,10"
    assert row["load_response"]["measured"]["offloaded"] == 81
assert shallow["replies"][0]["prompt_tokens"] < deep["replies"][0]["prompt_tokens"]

inkling_b256 = load("inkling-b256-16k.json")["short_probe"]
k2_b256 = load("k2-b256-16k.json")["short_probe"]
assert inkling_b256["generation_tokens_per_second"] < 88.95
assert k2_b256["generation_tokens_per_second"] < 111.33

print("Inkling native slots:", [(row["parallel"], row["concurrent_wall_seconds"]) for row in inkling])
print("K2 native slots:", [(row["parallel"], row["concurrent_wall_seconds"]) for row in k2])
print("Ripple native slots:", [(row["parallel"], row["concurrent_wall_seconds"]) for row in ripple])
print("Ripple four-card decode:", shallow["replies"][0]["generation_tokens_per_second"],
      deep["replies"][0]["generation_tokens_per_second"])


for depth, reference, fraction in (("shallow", shallow, 0.1), ("deep", deep, 0.9)):
    name = f"ripple-fivecard-16k-{depth}-control.json"
    receipt = load(name)
    control = passed_slots(name, [1])[0]
    assert receipt["settings"]["depth_fraction"] == fraction
    assert receipt["settings"]["max_tokens"] == 512
    assert control["slot_context"] == reference["slot_context"] == 16384
    assert control["load_response"]["gpus"] == [0, 1, 2, 3, 4]
    assert control["load_response"]["tensor_split"] == "41,9,13,9,9"
    assert control["load_response"]["measured"]["offloaded"] == 81
    five = control["replies"][0]
    four = reference["replies"][0]
    assert five["prompt_tokens"] == four["prompt_tokens"]
    print(f"Ripple {depth} matched decode: {four['generation_tokens_per_second']:.2f} tok/s (4 GPUs), "
          f"{five['generation_tokens_per_second']:.2f} tok/s (5 GPUs)")
