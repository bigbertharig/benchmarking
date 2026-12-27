"""Local pipeline contracts without live models, network calls or GPU access."""
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/integration"))
import experiment_identity as identity
import run_model_loading_sequence as sequence
from compile_experiment import compile_experiment
import run_model_context_bounds as bounds
import watch_model_loading_sequence as watch
from wait_for_campaign_completion import local_outcome, alert_capacity


@pytest.mark.parametrize("status,expected", [("failed",1), ("blocked",1), ("passed",0),
                                            ("completed_to_stage",0), ("interrupted",1)])
def test_sequence_watcher(tmp_path, monkeypatch, capsys, status, expected):
    folder = tmp_path / "job"
    folder.mkdir()
    data = dict(run_id="job", status=status, stages={"a":"reused"}, reason="private reason")
    (folder/"terminal.json").write_text(json.dumps(data))
    monkeypatch.setattr(sys, "argv", ["watch", "job", "--root", str(tmp_path)])
    assert watch.main() == expected
    text = capsys.readouterr().out
    assert "private" not in text and json.loads(text)["total"] == 1


def test_build_pins_binary_and_refuses_changed_inputs(tmp_path,monkeypatch):
    import shutil
    cc = shutil.which("cc")
    if not cc or sys.platform != "linux":
        pytest.skip("needs Linux C compiler")
    monkeypatch.setattr(sequence, "ROOT", tmp_path)
    source = tmp_path / "test.c"
    source.write_text("int main(void) {return 0;}")
    stage = dict(id="build_one", state="ready", kind="build", load_path="build",
                 command=[cc, "test.c", "-o", "trial"], timeout_s=10, mem_floor_gib=0,
                 provenance=dict(inputs={"src":"test.c","compiler":cc},products={"program":"trial"}))
    sequence.validate(dict(schema=1, stages=[stage]))
    receipt = sequence.run_stage(stage, tmp_path, "trial_1")
    assert receipt["status"] == "passed", receipt
    subprocess.run([str(tmp_path / "trial")], check=True)
    identity.verify_saved(tmp_path,stage,receipt,"trial_1")
    (tmp_path / "trial").write_bytes(b"changed")
    with pytest.raises(ValueError,match="changed products"):
        identity.verify_saved(tmp_path,stage,receipt,"trial_1")
    source.write_text("int main(void) {return 1;}")
    with pytest.raises(ValueError,match="changed inputs"):
        identity.verify_saved(tmp_path,stage,receipt,"trial_1")


def test_only_declared_input_changes_allowed():
    stage = {"provenance":{"vary_inputs":["engine"]}}
    reference = {"engine":"strata", "fixture":"frozen"}
    assert identity.compare_inputs(stage, dict(reference,engine="magnitude"),reference) == ["engine"]
    with pytest.raises(ValueError,match="drift"):
        identity.compare_inputs(stage, dict(reference,fixture="different"),reference)


def test_custom_build_controls_and_partial_plan(tmp_path):
    raw = (ROOT/"campaigns/examples/ple_store_build.schema3.json").read_bytes()
    spec = json.loads(raw)
    plan = sequence.normalize_manifest(compile_experiment(spec,raw))
    sequence.validate(plan)
    build = sequence.expand_stage(plan["stages"][0],"job")
    assert build["command"][-1] == build["provenance"]["products"]["library"]
    assert "job/reference.so" in build["command"][-1]
    plan["stages"][1]["command"] = ["python3","scripts/retired.py"]
    assert len(sequence.planned_stages(plan,"reference",tmp_path)) == 1
    with pytest.raises(ValueError,match="missing scripts"):
        sequence.planned_stages(plan,None,tmp_path)
    spec["cases"][1]["stage"]["provenance"] = dict(inputs={"src":"a"},products={"lib":"b"},controls={"lang":"changed"})
    with pytest.raises(ValueError,match="baseline controls differ"):
        compile_experiment(spec,raw)


def test_failed_stage_survives_partial_success():
    state = dict(status="completed_to_stage", stages={"a":"failed","b":"passed"})
    assert local_outcome("sequence",state) == (1,1,2)
    assert local_outcome("bounds",dict(groups=2,passed=1,failed=["max"])) == (1,1,2)
    assert alert_capacity("fixture",dict(load=True,short_probe=True,
                          gate8_diagnosis={"mode":"gate8","outcome":"blocked"})) == 1


def test_bounds_refuses_different_physical_card(tmp_path,monkeypatch):
    args = SimpleNamespace(model="m", run_id="r", output=tmp_path, ceiling_gpus=[0])
    registry = {"models":{"m":{"profiles":{"default":{}}}}}
    def refuse(_):
        raise RuntimeError("no headroom")
    monkeypatch.setattr(bounds, "check_planned_power", refuse)
    def run(uuid):
        return bounds.run_groups(args, [("compact",[0])], registry, {0:{"uuid":uuid}}, 8192)
    assert run("A") == 1
    assert json.loads((tmp_path/"terminal.json").read_text())["status"] == "failed"
    with pytest.raises(RuntimeError, match="bounds plan"):
        run("B")


@pytest.mark.skipif(sys.platform != "linux", reason="Linux onboarding supervisor")
@pytest.mark.parametrize("mode,code", [("normal",0), ("multi",0), ("pause",2), ("failed",1), ("guard",1)])
def test_lane_supervisor(tmp_path,mode,code):
    guard = tmp_path/"guard.py"
    guard.write_text("import time;time.sleep(" + ("0.4" if mode=="guard" else "8") + ")")
    worker = tmp_path/"worker_lane.sh"
    worker.write_text("#!/bin/bash\n" + {"normal":'> "$2"', "multi":'> "$2"', "pause":'sed -i 1d "$2"',
                                         "failed":"exit 1", "guard":"sleep 4"}[mode] + "\n")
    worker.chmod(0o755)
    script = (ROOT/"scripts/integration/run_worker_lanes.sh").read_text()
    script = script.replace("$TREE/scripts/startup_thermal_monitor.py",str(guard))
    script = script.replace("/mnt/shared/logs/benchmarks",str(tmp_path)).replace("sleep 1\n","sleep 0.1\n")
    script = script.replace('TREE="$(cd "$HERE/../../../../.." && pwd)"', 'TREE=unused')
    script = script.replace("then sleep 5;", "then sleep 0.25;")
    path = tmp_path/"run.sh"
    path.write_text(script)
    run = subprocess.run(["bash",str(path),"0,1" if mode=="multi" else "0","one","two"],timeout=6,capture_output=True,text=True)
    assert run.returncode == code, (run.stdout,run.stderr)
    result = json.loads(next(tmp_path.glob("worker_lanes_*/terminal.json")).read_text())
    assert local_outcome("lanes",result)[0] == code
    if mode == "pause":
        assert result["remaining"] == 1
