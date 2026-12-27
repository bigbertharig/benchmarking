from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

np = pytest.importorskip('numpy')
script = Path(__file__).resolve().parents[1] / 'scripts/integration/replay_expert_placement.py'
spec = spec_from_file_location('expert_replay', script)
expert_replay = module_from_spec(spec)
spec.loader.exec_module(expert_replay)


def test_prefetch_uses_only_prior_windows_and_respects_budget():
    initial = np.array([[0, 0], [1, 0]])
    prior = np.zeros((2, 3))
    windows = [[(0, np.array([[1]])), (1, np.array([[1]]))] for _ in range(3)]

    result = expert_replay.replay(windows, initial, prior, 1, 1.0, 0.8)

    assert result['demand_reads'] == 3  # Two cold misses, then one budget-limited miss.
    assert result['fills'] == result['useful_fills'] == 2
    assert result['evicted_unused'] == result['unused_at_end'] == 0


def test_replay_reports_unused_fills_and_preserves_per_layer_capacity():
    initial = np.array([[0, 0]])
    prior = np.array([[0.0, 1.0], [0.0, 1.0]])
    windows = [[(0, np.array([[0]])), (1, np.array([[1]]))] for _ in range(2)]

    result = expert_replay.replay(windows, initial, prior, 4, 0.0, 0.8)

    assert result['fills'] == result['unused_at_end'] == 1
    assert result['demand_reads'] == 3  # Layer 1 cannot borrow a cache slot.
    assert result['useful_fills'] == 0
