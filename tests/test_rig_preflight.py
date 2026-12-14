"""Checks use synthetic telemetry. No GPU, checkout mutation or network required."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/integration"))
import rig_preflight as preflight


def test_experiment_checkout_only(monkeypatch):
    def check(root, files):
        assert root == preflight.ROOT
        return "fixture"
    monkeypatch.setattr(preflight, "checkout", check)
    monkeypatch.setattr(sys, "argv", ["rig_preflight"])
    assert preflight.main() == 0


@pytest.mark.parametrize("authority", [True, False])
def test_delegate_inventory(monkeypatch,authority):
    from types import SimpleNamespace
    import json
    monkeypatch.setattr(preflight, "checkout", lambda *_: "fixture")
    monkeypatch.setattr(sys, "argv", ["rig_preflight", "--inventory"])
    def fake(args, **kwargs):
        assert args[2].endswith("llm_orchestration/scripts/rig_preflight.py")
        return SimpleNamespace(returncode=0,stdout=json.dumps(dict(status="inventory_checked",
            authorized=authority, llm_orchestration="fixture", telemetry={})))
    monkeypatch.setattr(preflight.subprocess, "run", fake)
    assert preflight.main() == int(authority)


def test_no_overwrite(tmp_path, monkeypatch):
    receipt = tmp_path / "prior.json"
    receipt.write_text("keep")
    monkeypatch.setattr(preflight, "checkout", lambda *_: "fixture")
    monkeypatch.setattr(sys, "argv", ["rig_preflight", "--output", str(receipt)])
    with pytest.raises(SystemExit):
        preflight.main()
    assert receipt.read_text() == "keep"
