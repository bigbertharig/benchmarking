import json
from pathlib import Path
import unittest

from scripts.integration.linpack.swarm import evaluate, smoke

DATA = Path(__file__).resolve().parents[1] / 'results/runtime_experiments/cpu_swarm_20261218'


class SwarmChecks(unittest.TestCase):
    def test_replay(self):
        records = json.loads((DATA / 'receipts.json').read_text())
        self.assertEqual(len(records), 7)
        for test, record in records.items():
            with self.subTest(test=test):
                output = (DATA / (test + '.txt')).read_text()
                count = len(record['workers'])
                if test == 'hpl':
                    result = evaluate(output, count, record['n'], record['nb'], record['grid'][0])
                    self.assertEqual(result['gflops'], record['gflops'])
                else:
                    result = smoke(output, test, count)
                self.assertEqual(result['boards'], record['boards'])

    def test_bad_residual_or_missing_telemetry(self):
        log = (DATA / 'hpl.txt').read_text()
        for bad in [log.replace('PASSED', 'FAILED'), log.split('BOARD ')[0],
                    log.replace('8.05413188e-03', '1.60000000e+01')]:
            with self.assertRaises(ValueError):
                evaluate(bad, 2, 768, 64, 1)

    def test_bad_crc_or_excess_temperature(self):
        log = (DATA / 'coremark.txt').read_text()
        for bad in [log.replace('0xe714', '0xe715'), log.replace('62.335', '80.1')]:
            with self.assertRaises(ValueError):
                smoke(bad, 'coremark', 1)
