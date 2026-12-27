import json
import sys
from unittest.mock import patch

import pytest

from scripts.integration import wait_for_campaign_completion as waiter
from scripts.integration.flash_summary import summarize


def run(tmp_path, data, *args):
    path = tmp_path / "status.json"
    path.write_text(json.dumps(data))
    with patch.object(sys, "argv", ["wait", str(path), *args]):
        return waiter.main()


def curve():
    rows = [dict(target_prompt_tokens=4000, repeat=i, usage={"prompt_tokens": 4016},
                 correct=True) for i in (1, 2)]
    return dict(run_id="r1", state="completed", phase_9c_depth_curve=True,
                design={"depth_curve_tokens": [4000]},
                strata=[dict(state="completed", valid_depth_samples=2, depth_curve=rows)])


def test_review_export_binds_receipt_and_excludes_private_fields():
    import hashlib
    from scripts.integration.runtime_evidence import export
    record = dict(curve(), private="sensitive")
    raw = json.dumps(record).encode()
    manifest = dict(run_id="r1", model="flash", engine="strata", build_sha256="a"*64,
                    settings_sha256="b"*64, model_sha256="c"*64, hardware_sha256="d"*64,
                    receipt_sha256=hashlib.sha256(raw).hexdigest())
    bundle = export(raw, manifest)
    assert bundle["points"] == [[4000, 1, 2]] and "sensitive" not in json.dumps(bundle)
    with pytest.raises(ValueError):
        export(raw + b" ", manifest)
    manifest["engine"] = "magnitude"
    manifest.pop("receipt_sha256")
    case = dict(oom=False, prompt_tokens=4000, slots=1, expected=1,
                samples=[dict(passed=True, prompt_tokens=4000)])
    trial = dict(manifest, schema="runtime-trial/1", state="completed", cases=[case])
    for passed in (True, False):
        case["samples"][0]["passed"] = passed
        raw = json.dumps(trial).encode()
        bound = dict(manifest, receipt_sha256=hashlib.sha256(raw).hexdigest())
        if passed:
            assert export(raw, bound)["points"] == [[4000, 1, 1]]
        else:
            with pytest.raises(ValueError):
                export(raw, bound)


def test_inconsistent_completed_campaign_is_not_success(tmp_path):
    for blocks in ({}, {"a": {"status": "failed"}}):
        assert run(tmp_path, dict(status="completed", blocks=blocks)) == 1


def test_expiry_does_not_claim_job_failed(tmp_path):
    with patch.object(waiter.time, "monotonic", side_effect=[0, 2]):
        assert run(tmp_path, {}, "--timeout", "1") == 124


def test_flash_completion_and_review(tmp_path, capsys):
    r = curve()
    args = ("--kind", "flash", "--run-id", "r1")
    assert run(tmp_path, r, *args) == 0
    assert json.loads(capsys.readouterr().out)["valid"] == 2
    r["strata"][0]["depth_curve"][0]["usage"]["prompt_tokens"] = 8000
    assert run(tmp_path, r, *args) == 2
    summary = json.loads(capsys.readouterr().out)
    assert summary["valid"] == 1 and summary["expected"] == 2
    assert "strata" not in summary and "receipt" not in summary
    assert run(tmp_path, r, "--kind", "flash", "--run-id", "wrong") == 1


def test_missing_duplicate_and_memory_pressure():
    r = curve()
    lane = r["strata"][0]
    lane["depth_curve"][1]["repeat"] = 1
    with pytest.raises(ValueError):
        summarize(r, "r1")
    lane["depth_curve"].pop()
    lane["valid_depth_samples"] = 1
    assert summarize(r, "r1")["status"] == "review"
    lane["cgroup_memory_events"] = {"oom_kill": 1}
    assert summarize(r, "r1")["status"] == "failed"


def test_capacity_counts_and_worker_veto():
    trial = dict(configured_slots=2, target_prompt_tokens_per_chat=64000, passed=1,
                 chats=[dict(correct=True, usage={"prompt_tokens": 64000})] * 2)
    r = dict(run_id="r1", state="completed", phase_9b_depth=64, chat_counts=[2],
             strata=[dict(state="completed", capacity_trial=trial)])
    assert summarize(r, "r1")["valid"] == 1
    trial["passed"] = 2
    assert summarize(r, "r1")["status"] == "completed"
