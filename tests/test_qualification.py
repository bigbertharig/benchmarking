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
