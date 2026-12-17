"""Offline coverage for speed-only review and immutable placement identity."""
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/active'))
import runtime_metrics as metrics

NAME = 'speed64_20261217/q4.json'
SAMPLE = json.loads((ROOT / 'results/runtime_experiments' / NAME).read_text())


def test_weighted_rate_and_boundary():
    case = SAMPLE["case"]
    a, b = SAMPLE["samples"]
    row = metrics.summarize([dict(a, predicted_ms=1000), dict(b, predicted_ms=3000)], case)
    assert row["decode_tps"] == 1024
    assert row["boundary_flags"] == 2
    assert row["end_to_end_tps"] < row["decode_tps"]


@pytest.mark.parametrize("changes", [
    dict(trial=True), dict(predicted_ms=0), dict(prompt_ms=float("nan")),
    dict(predicted_n=2047), dict(prompt_n=63487), dict(wall_s=-1),
    dict(prompt_sha256=SAMPLE["samples"][0]["prompt_sha256"]),
])
def test_incomplete_or_repeated_trial(changes):
    a, b = SAMPLE["samples"]
    with pytest.raises(ValueError):
        metrics.summarize([a, dict(b, **changes)], SAMPLE["case"])


def test_review_checks_receipt_placement_and_release(tmp_path):
    doc = json.loads((ROOT / 'model_library_export.json').read_text())
    config = doc["registry"], doc["resolved_profiles"]
    pin, model, row = metrics.inspect(ROOT, NAME, *config)
    assert row["devices"] == ["NVIDIA GeForce RTX 3090 Ti"]
    assert row["slots"] == 1 and row["context"] == 65536
    target = tmp_path / "results/runtime_experiments" / NAME
    target.parent.mkdir(parents=True)
    cases = Path("docs/examples/context_workloads.json")
    (tmp_path / cases).parent.mkdir(parents=True)
    (tmp_path / cases).write_bytes((ROOT / cases).read_bytes())
    target.write_bytes((ROOT / "results/runtime_experiments" / NAME).read_bytes())
    (tmp_path / "runtime_metrics.json").write_text(json.dumps(
        dict(schema="reviewed-runtime-metrics/1", receipts=[pin])))
    assert metrics.reviewed(tmp_path, *config)[model] == [row]
    target.write_text(json.dumps(SAMPLE))
    with pytest.raises(ValueError, match="stale"):
        metrics.reviewed(tmp_path, *config)
    target.write_text(json.dumps(dict(SAMPLE, gpu=5)))
    with pytest.raises(ValueError, match="placement"):
        metrics.inspect(tmp_path, NAME, *config)
    target.write_text(json.dumps(dict(SAMPLE, cleanup_rc=1)))
    with pytest.raises(ValueError, match="cleanup"):
        metrics.inspect(tmp_path, NAME, *config)


def test_layout_estimator_uses_reciprocal_interpolation_and_distinct_pool():
    import placement_curves as curves
    assert curves.interpolate({1: 100, 3: 25}, 2) == 40
    data = curves.build(ROOT)
    assert data["advisory_only"]
    for family in ("moe", "dense"):
        rows = curves.estimate(data, family, 100)
        assert rows[0]["estimated_decode_tps"] == 100.0
        assert all(a["ratio"] > b["ratio"] for a, b in zip(rows, rows[1:]))
        assert rows[-1]["extra_cards"] is None
        assert rows[5]["extra_cards"] == 5
    assert data["moe"][2]["basis"] == "interpolated"
    assert data["dense"][2]["basis"] == "reference"
    assert curves.estimate(data, "moe", 85.76)[1]["estimated_decode_tps"] == 35.37
    for invalid in (0, -1, float("nan"), True):
        with pytest.raises(ValueError):
            curves.estimate(data, "dense", invalid)


def test_estimator_uses_matching_profile_and_rejects_missing_baseline():
    import placement_curves as curves
    doc = json.loads((ROOT / 'model_library_export.json').read_text())
    family, base, rows = curves.model_baseline(doc, 'qwen4:35b-a3b')
    assert family == 'moe' and len(base['devices']) == 1
    assert any(len(r["devices"]) == 2 for r in rows)
    assert curves.model_baseline(doc, 'gemma-4:12b')[0] == "dense"
    with pytest.raises(ValueError):
        curves.model_baseline(doc, 'qwen4:35b-a3b', 'unknown')
    with pytest.raises(ValueError):
        curves.model_baseline(doc, 'not-registered')


def test_points_match_exact_solo_trial_and_keep_unmatched_data(tmp_path):
    doc = json.loads((ROOT / 'model_library_export.json').read_text())
    config = doc["registry"], doc["resolved_profiles"]
    cases = Path("docs/examples/context_workloads.json")
    (tmp_path / cases).parent.mkdir(parents=True)
    (tmp_path / cases).write_bytes((ROOT / cases).read_bytes())
    manifest = tmp_path / "runtime_metrics.json"
    pins = []
    split = NAME.replace("q4.json", "q4split.json")
    for name, source in [(split, split), (NAME, NAME), ("extra/repeat.json", NAME)]:
        path = Path("results/runtime_experiments") / name
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        data = json.loads((ROOT / "results/runtime_experiments" / source).read_text())
        if source == split:
            data["samples"][1]["prompt_sha256"] = "a" * 64
        if name != source:
            data["started"] -= 1
        (tmp_path / path).write_text(json.dumps(data))
        pins.append(metrics.inspect(tmp_path, name, *config)[0])
        manifest.write_text(json.dumps(dict(schema="reviewed-runtime-metrics/1", receipts=pins)))
        rows = list(metrics.points(tmp_path, *config))
        assert len(rows) == 2 * len(pins)
        assert rows[1]["relative_decode"] == ""
        assert rows[0]["family"] == "moe" and 0 < rows[0]["model_fraction_off_3090ti"] < 1
        if len(pins) == 2:
            assert rows[0]["solo_receipt"] == NAME
            assert rows[0]["relative_decode"] == pytest.approx(
                rows[2]["predicted_ms"] / rows[0]["predicted_ms"], abs=1e-6)
            assert rows[2]["relative_decode"] == 1
        else:
            assert rows[0]["relative_decode"] == ""
