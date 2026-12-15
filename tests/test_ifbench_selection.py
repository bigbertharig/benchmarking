"""Selection checks against the pinned official IFBench dataset."""
import importlib.util
import json
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOUNT = Path("/media") / Path.home().name / "shared"
if not MOUNT.is_dir():
    MOUNT = Path("/mnt/shared")
RUNNER = ROOT / "docker/bench-ifbench/run_ifbench.py"
DATA = MOUNT / Path("plans/shoulders/benchmarking/repos/ifbench/data/IFBench_test.jsonl")
spec = importlib.util.spec_from_file_location("ifbench_runner", RUNNER)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


@unittest.skipUnless(DATA.is_file(), "pinned IFBench source is not mounted")
class IFBenchSelectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = [types.SimpleNamespace(**json.loads(line))
                     for line in DATA.read_text(encoding="utf-8").splitlines()]

    def test_smoke_covers_every_constraint_family(self):
        selected = runner.select_cases(self.cases, 10)
        self.assertEqual(10, len(selected))
        families = {item.split(":", 1)[0]
                    for case in selected for item in case.instruction_id_list}
        all_families = {item.split(":", 1)[0]
                        for case in self.cases for item in case.instruction_id_list}
        self.assertEqual(all_families, families)
        self.assertGreaterEqual(len({item for case in selected
                                     for item in case.instruction_id_list}), 10)

    def test_real_covers_every_constraint_type(self):
        selected = runner.select_cases(self.cases, 100)
        self.assertEqual(100, len(selected))
        self.assertEqual({item for case in self.cases for item in case.instruction_id_list},
                         {item for case in selected for item in case.instruction_id_list})
        self.assertEqual([case.key for case in selected],
                         [case.key for case in runner.select_cases(self.cases, 100)])
        self.assertEqual(100, len({case.key for case in selected}))

    def test_full_keeps_official_order(self):
        self.assertEqual([case.key for case in self.cases],
                         [case.key for case in runner.select_cases(self.cases, None)])


if __name__ == "__main__":
    unittest.main()
