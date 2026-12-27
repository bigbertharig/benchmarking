from pathlib import Path
def test_legacy_command_delegates():
    source=Path(__file__).with_name("thermal_swarm.py").read_text()
    assert "from thermal_ramp import controller" in source
    assert "scaling_max_freq" not in source
