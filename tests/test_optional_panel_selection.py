"""Bounded optional-suite panels use fixed and representative case IDs."""
import importlib.util
import json
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOUNT = Path("/media") / Path.home().name / "shared"
if not MOUNT.is_dir():
    MOUNT = Path("/mnt/shared")
SHARED = MOUNT / Path("plans/shoulders/benchmarking")


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class OptionalPanelTest(unittest.TestCase):
    @unittest.skipUnless((SHARED / "repos/bfcl_v4").is_dir(), "BFCL source unavailable")
    def test_bfcl_panels_are_nested_and_not_first_n(self):
        suite = load(ROOT / "docker/bench-bfcl/run_bfcl.py", "bfcl_panel")
        base = SHARED / "repos/bfcl_v4/berkeley-function-call-leaderboard/bfcl_eval/data"
        for category in suite.CATEGORIES:
            with self.subTest(category=category):
                rows = list(suite.lines(base / f"BFCL_v4_{category}.json"))
                smoke = suite.select_prompts(rows, 10)
                real = suite.select_prompts(rows, 100)
                self.assertEqual(10, len(smoke))
                self.assertEqual(100, len(real))
                self.assertEqual([row["id"] for row in smoke],
                                 [row["id"] for row in real[:10]])
                self.assertNotEqual({row["id"] for row in real},
                                    {row["id"] for row in rows[:100]})

    @unittest.skipUnless((SHARED / "datasets/livecodebench_code_generation_lite/test6.jsonl").is_file(),
                         "LiveCodeBench data unavailable")
    def test_code_panel_spans_platform_and_difficulty(self):
        suite = load(ROOT / "docker/bench-livecodebench/run_livecodebench.py", "lcb_panel")
        source = SHARED / "datasets/livecodebench_code_generation_lite/test6.jsonl"
        rows = [json.loads(line) for line in source.read_text().splitlines()]
        smoke = suite.select_rows(rows, 10)
        real = suite.select_rows(rows, 100)
        strata = lambda values: Counter((row["platform"], row["difficulty"]) for row in values)
        self.assertEqual(set(strata(rows)), set(strata(smoke)))
        self.assertEqual(set(strata(rows)), set(strata(real)))
        self.assertEqual([row["question_id"] for row in smoke],
                         [row["question_id"] for row in real[:10]])
        for key, count in strata(rows).items():
            self.assertLessEqual(abs(strata(real)[key] - 100 * count / len(rows)), 1)
        self.assertEqual([row["question_id"] for row in rows],
                         [row["question_id"] for row in suite.select_rows(rows, None)])


if __name__ == "__main__":
    unittest.main()
