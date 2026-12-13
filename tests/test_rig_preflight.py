"""Checks use synthetic telemetry. No GPU, checkout mutation or network required."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/integration"))
import rig_preflight as preflight

CARD = dict(id="nvidia:fixture", memory_total_bytes=1024, memory_used_bytes=256)


def test_mixed_inventory():
    data = dict(schema="accelerator-telemetry/1", devices=[CARD, dict(CARD, id="amd:fixture")])
    assert preflight.inventory(data) == data


@pytest.mark.parametrize("devices", [
    [], [CARD, CARD], [dict(CARD, id="")], [dict(CARD, memory_used_bytes=1025)],
    [dict(CARD, memory_used_bytes=False)], [dict(CARD, memory_total_bytes=None)],
])
def test_invalid_inventory(devices):
    with pytest.raises(ValueError):
        preflight.inventory(dict(schema="accelerator-telemetry/1", devices=devices))


def test_no_overwrite(tmp_path, monkeypatch):
    receipt = tmp_path / "prior.json"
    receipt.write_text("keep")
    monkeypatch.setattr(preflight, "checkout", lambda *_: "fixture")
    monkeypatch.setattr(sys, "argv", ["rig_preflight", "--output", str(receipt)])
    with pytest.raises(SystemExit):
        preflight.main()
    assert receipt.read_text() == "keep"
