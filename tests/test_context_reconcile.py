import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/integration'))
from run_model_context_bounds import reconcile_maximum


class Refit(unittest.TestCase):
    def setUp(self):
        self.row = dict(min_ctx=8192, max_ctx=280576, trained_ctx=1048576,
                        min_load={}, max_fit=dict(ctx=280576),
                        max_load=dict(max_fit=dict(ctx=349440),
                                      load=dict(response=dict(ctx=349440, state='ready'))))

    def test_loaded_limit_and_original_prediction_survive_resume(self):
        for _ in range(2):
            reconcile_maximum(self.row)
            self.assertEqual(self.row['max_ctx'], 349440)
            self.assertEqual(self.row['max_fit']['ctx'], 349440)
            self.assertEqual(self.row['initial_max_fit']['ctx'], 280576)

    def test_rejects_mismatch(self):
        self.row['max_load']['load']['response']['ctx'] = 16384
        with self.assertRaises(RuntimeError):
            reconcile_maximum(self.row)

    def test_unverified_minimum(self):
        self.row['min_load']['shared_with_max'] = True
        with self.assertRaises(RuntimeError):
            reconcile_maximum(self.row)
