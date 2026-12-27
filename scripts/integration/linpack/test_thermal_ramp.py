from pathlib import Path
import ast
def test_uses_worker_service():
    source=Path(__file__).with_name("thermal_ramp.py").read_text()
    ast.parse(source)
    assert "scaling_max_freq" not in source
    assert 'api["monitor"]' in source
    assert 'api["load_policy"]' in source
    assert "Correct operation validated" in source
