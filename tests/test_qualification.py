"""Offline checks of the operator workflow. No model loads."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts/active'), str(ROOT / 'scripts/integration')]
import qualification as q
import native_slot_capacity as runner

DOC = json.loads((ROOT / "model_library_export.json").read_bytes())


def test_audit_does_not_recommend_archived_models_or_bypass_activation():
    def row(model, status, missing):
        return dict(model=model, status=status, loading_state="ready_for_benchmark", missing=missing)
    rows = [row("old","archived",[]), row("new","candidate",["activation","9B"]),
            row("missing","active",["9D"]),row("verified","active",[])]
    result = q.audit(rows, False)
    assert result["next_actions"] == {"review_activation":["new"],"collect_9D":["missing"],
                                      "verify_export":["verified"]}


def base(tmp_path):
    (tmp_path / "scenario_evidence.json").write_text('{"schema":"scenario-review/1","receipts":[]}')
    d = tmp_path / "results/runtime_experiments/offline"
    d.mkdir(parents=True)
    return d


def test_new_model_can_score_with_zero_capacity(tmp_path):
    d = base(tmp_path)
    model = "qwen2.5-coder:7b"
    path = d / "grades.csv"
    grades = [f"{model},{letter}{n:02},True,True,True,False,True"
              for letter in "GS" for n in range(1, 13)]
    grades[0] = f"{model},G01,True,True,False,False,False"
    lines = ["model,task,correct,covered,grounded,cutoff,seen_evidence", *grades]
    path.write_text("\n".join(lines))
    args = SimpleNamespace(kind="blind", receipt="offline/grades.csv", model=model, id="new", gpu_name=None)
    review = q.proposal(tmp_path, DOC, args)
    assert review["rows"][0]["score"] == 23/24
    assert review["rows"][0]["slots"] == 0
    assert json.loads((tmp_path / "scenario_evidence.json").read_bytes())["receipts"] == []
    path.write_text("\n".join(lines[:-1]))
    with pytest.raises(ValueError, match="incomplete"):
        q.proposal(tmp_path, DOC, args)


def test_mixed_ladder_keeps_only_successful_slots(tmp_path):
    d = base(tmp_path)
    original = ROOT / "results/runtime_experiments/phase9bc_20261215/inkling-native-slots.json"
    trial = json.loads(original.read_bytes())
    trial["profile"] = "default"
    last = trial["cases"][-1]
    trial["status"] = last["status"] = "failed"
    last["all_labels_ok"] = False
    last["replies"][0].update(answer="wrong", label_ok=False)
    path = d / "trial.json"
    path.write_text(json.dumps(trial))
    args = SimpleNamespace(kind="native", receipt="offline/trial.json", model=trial["model"],
                           id="ladder", gpu_name="GPU")
    review = q.proposal(tmp_path, DOC, args)
    rows = review["rows"]
    assert [r["status"] for r in rows] == ["qualified", "qualified", "failed"]
    doc = {**DOC, "scenario_library": {"rows": rows}}
    assert q.report(doc, 4, 16384, 0, args.model)[0]["missing"] == ["9D"]
    assert q.report(doc, 6, 16384, 0, args.model)[0]["missing"] == ["9B", "9D"]
    assert q.report(doc, 4, 16384, 14000, args.model)[0]["missing"] == ["9B", "9D"]
    trial["settings"]["extra_args"] = "--unreviewed"
    path.write_text(json.dumps(trial))
    with pytest.raises(ValueError, match="overrides"):
        q.proposal(tmp_path, DOC, args)


def test_report_exposes_gate_8_for_current_untracked_models():
    doc = json.loads(json.dumps(DOC))
    model = "gemma-4:31b"
    doc["registry"]["models"][model].pop("loading_stage", None)
    row = q.report(doc, 1, 65536, 0, model)[0]
    assert row["loading_state"] == "legacy/untracked"
    assert row["missing"][0] == "Gate 8"

    archived = "qwen3.5:35b-a3b"
    doc["registry"]["models"][archived].pop("loading_stage", None)
    row = q.report(doc, 1, 65536, 0, archived)[0]
    assert "Gate 8" not in row["missing"]


def test_slot_probe_forwards_named_profile_and_always_cleans_up():
    with patch.object(runner, "rigctl", side_effect=[(1, {}), (0, {"errors": []})]) as cli:
        case = runner.run_case("model", [0], 4, 16384, .8, 512, "", "test", "tools_thinking")
    assert case["status"] == "failed"
    args = cli.call_args_list[0].args
    assert args[args.index("--profile")+1] == "tools_thinking"
    assert args[args.index("--ctx")+1] == "65536"
    assert cli.call_args_list[1].args[:2] == ("cancel-owner", "test-4x16384")


@pytest.mark.parametrize("args,window", [([], 65536), (["--context-tokens", "16384"], 16384)])
def test_repository_report_window(monkeypatch, capsys, args, window):
    monkeypatch.setattr(sys, "argv", ["qualification.py", "report", "--json", *args])
    monkeypatch.setattr(q.export, "build", lambda: DOC)
    q.main()
    assert json.loads(capsys.readouterr().out)["request"]["context_tokens"] == window


def test_repository64_keeps_its_own_group_and_requires_all_grades(tmp_path):
    d = base(tmp_path)
    model = "gemma-4:31b"
    path = d / "harness.json"
    args = SimpleNamespace(kind="repository64", receipt="offline/harness.json", model=model,
                           id="new64", gpu_name=None)
    record = dict(schema="harness-repository/1", model=model, context=65536, fixture="26930d3",
                  tasks_sha256="dea0da1f422de800277ccda386d4ef14bbb2607a99cecc7af131681ba4887f3b",
                  corpus_sha256="6acb597bd74fe2e61282ac12928e0884e4d4da430cf54ebe392ef88ba3ab4adb",
                  scorer_sha256="b7d06de355ea7ab561f2cc05bbf381e81b25d71d9a3cac94552e7d96bc52f7a9",
                  loads=[dict(profile="default", gpus=[0], context=65536, released=True,
                              unloaded=True, errors=[])], grades={})
    for letter in 'GS':
        for n in range(1, 13):
            name = f'{letter}{n:02d}'
            record['grades'][name] = dict(accepted=True, correct=True, covered=True,
                seen_evidence=True, grounded=True, peak_total=3000, cutoffs=0,
                receipt_sha256=q.evidence.digest(name.encode()))
    record['grades']['G01'].update(accepted=False, correct=False, covered=False,
                                   seen_evidence=False, grounded=False)

    def preview():
        path.write_text(json.dumps(record))
        return q.proposal(tmp_path, DOC, args)['rows'][0]

    row = preview()
    assert row['score'] == 23/24 and row['task'] == 'repository_review'
    assert row['comparison_group'] == 'harness_26930d3_64k_24' and not row['slots']
    record['loads'][0]['released'] = False
    with pytest.raises(ValueError, match='cleanup'):
        preview()
    record['loads'][0]['released'] = True
    record['grades']['G01']['grounded'] = True
    with pytest.raises(ValueError, match='invalid 64K grade'):
        preview()
    del record['grades']['G01']
    with pytest.raises(ValueError, match='incomplete'):
        preview()


def test_repository64_v2_pins_high_freedom_policy_and_separate_group(tmp_path):
    d = base(tmp_path)
    model = "ternary-bonsai-2.5:27b"
    path = d / "harness-v2.json"
    args = SimpleNamespace(kind="repository64", receipt="offline/harness-v2.json", model=model,
                           id="new64v2", gpu_name=None)
    policy = {
        "model": model, "rounds": 24, "batch_size": 3, "page_chars": 19200,
        "max_pages": 2, "max_calls": 96, "evidence_chars": 65536, "max_tokens": 8192,
        "final_tokens": 8192, "repair_attempts": 1, "stall_rounds": 3, "timeout_s": 3600,
        "context_tokens": 65536, "round_chars": 19200, "policy_version": 2,
    }
    record = dict(schema="harness-repository/2", model=model, context=65536, fixture="26930d3",
                  tasks_sha256="dea0da1f422de800277ccda386d4ef14bbb2607a99cecc7af131681ba4887f3b",
                  corpus_sha256="6acb597bd74fe2e61282ac12928e0884e4d4da430cf54ebe392ef88ba3ab4adb",
                  research_sha256="1c5e1709621fcb290a27e49abaf90bfc52187e546199566bb2d3f4ac4cc5dbf2",
                  scorer_sha256="b898e2c2abad287a311a7e05eb71d17671f89a531efbe7fdc0ed9c0db5cdab88",
                  policy=policy,
                  loads=[dict(profile="default", gpus=[0], context=65536, released=True,
                              unloaded=True, errors=[])], grades={})
    for letter in 'GS':
        for n in range(1, 13):
            name = f'{letter}{n:02d}'
            record['grades'][name] = dict(accepted=True, correct=True, covered=True,
                seen_evidence=True, grounded=True, peak_total=3000, cutoffs=0,
                receipt_sha256=q.evidence.digest(name.encode()))
    path.write_text(json.dumps(record))
    row = q.proposal(tmp_path, DOC, args)['rows'][0]
    assert row['score'] == 1
    assert row['comparison_group'] == 'harness_26930d3_64k_research_v2_24'
    record['policy']['max_calls'] = 95
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match='policy or method'):
        q.proposal(tmp_path, DOC, args)


def test_repository64_accepts_reviewed_interactive_profile(tmp_path):
    d = base(tmp_path)
    model = "qwen3.8:27b"
    path = d / "harness-v2.json"
    args = SimpleNamespace(kind="repository64", receipt="offline/harness-v2.json", model=model,
                           id="q38v2", gpu_name=None)
    record = dict(schema="harness-repository/2", model=model, context=65536, fixture="26930d3",
                  tasks_sha256="dea0da1f422de800277ccda386d4ef14bbb2607a99cecc7af131681ba4887f3b",
                  corpus_sha256="6acb597bd74fe2e61282ac12928e0884e4d4da430cf54ebe392ef88ba3ab4adb",
                  research_sha256="1c5e1709621fcb290a27e49abaf90bfc52187e546199566bb2d3f4ac4cc5dbf2",
                  scorer_sha256="b898e2c2abad287a311a7e05eb71d17671f89a531efbe7fdc0ed9c0db5cdab88",
                  policy={"model": model, "rounds": 24, "batch_size": 3, "page_chars": 19200,
                          "max_pages": 2, "max_calls": 96, "evidence_chars": 65536,
                          "max_tokens": 8192, "final_tokens": 8192, "repair_attempts": 1,
                          "stall_rounds": 3, "timeout_s": 3600, "context_tokens": 65536,
                          "round_chars": 19200, "policy_version": 2},
                  loads=[dict(profile="interactive", gpus=[0], context=65536, released=True,
                              unloaded=True, errors=[])], grades={})
    for letter in 'GS':
        for n in range(1, 13):
            name = f'{letter}{n:02d}'
            record['grades'][name] = dict(accepted=True, correct=True, covered=True,
                seen_evidence=True, grounded=True, peak_total=3000, cutoffs=0,
                receipt_sha256=q.evidence.digest(name.encode()))
    path.write_text(json.dumps(record))
    assert q.proposal(tmp_path, DOC, args)['rows'][0]['score'] == 1
    record['loads'][0]['profile'] = 'unreviewed'
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match='load or cleanup'):
        q.proposal(tmp_path, DOC, args)
