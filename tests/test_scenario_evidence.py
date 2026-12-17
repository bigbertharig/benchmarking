"""Portable scenario evidence tests. No hardware or controller required."""
import json
from pathlib import Path
import shutil
import sys
import unittest
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/active"))
import scenario_evidence as evidence


class ScenarioTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.policy = json.loads((ROOT / "scenario_evidence.json").read_bytes())
        self.export = json.loads((ROOT / "model_library_export.json").read_bytes())
        for pin in self.policy["receipts"]:
            rel = Path("results/runtime_experiments") / pin["path"]
            (self.base / rel).parent.mkdir(exist_ok=True, parents=True)
            shutil.copy(ROOT / rel, self.base / rel)

    def build(self):
        (self.base / "scenario_evidence.json").write_text(json.dumps(self.policy))
        return evidence.build(self.base, self.export["registry"], self.export["resolved_profiles"])

    def record(self, label):
        pin = next(p for p in self.policy["receipts"] if p["id"] == label)
        return pin, self.base / "results/runtime_experiments" / pin["path"]

    def test_projection_and_task_boundaries(self):
        library = self.build()
        self.assertEqual(library, self.export["scenario_library"])
        by_id = {r["evidence_id"]: r for r in library["rows"]}
        scores = [r for r in by_id.values() if r["task"] == "code_analysis"]
        self.assertEqual({r["model"]: r["score"] for r in scores if r["evidence_id"].startswith("blind_26930d3_")}, {
            "qwen3.8:27b": 19/24, "qwen4:35b-a3b": 17/24,
            "inkling-2:mini": 13/24, "k2-horizon:36b-a4b": 8/24})
        self.assertTrue(all(r["layout"] == "model_only" and r["profile"] == "*"
                            and r["slots"] == r["context_per_slot"] == r["verified_input_tokens"] == 0
                            and r["gpu_name"] is None for r in scores))
        self.assertTrue(all(r["score"] is None and r["comparison_group"] is None
                            for r in by_id.values() if r["task"] == "recall"))
        self.assertEqual(by_id["qwen4_depth_8"]["status"], "incomplete")
        self.assertEqual(by_id["inkling_32_2"]["status"], "failed")
        self.assertEqual(by_id["inkling_512_8"]["verified_input_tokens"], 12604)
        self.assertEqual(by_id["qwen4_churn_4"]["verified_input_tokens"], 8249)
        self.assertEqual(by_id["k2_256_2"]["context_per_slot"], 8192)
        self.assertEqual(by_id["ripple_512_4"]["layout"], "multi_gpu")

    def test_digest_and_repeated_question(self):
        pin, path = self.record("blind_26930d3")
        path.write_bytes(path.read_bytes().replace(b"G01", b"G02", 1))
        with self.assertRaisesRegex(ValueError, "changed"):
            self.build()
        pin["sha256"] = evidence.digest(path.read_bytes())
        with self.assertRaisesRegex(ValueError, "repeated question"):
            self.build()

    def test_recompute_labels_and_release(self):
        pin, path = self.record("inkling_512")
        original = path.read_bytes()
        for change in ("answer", "release", "slot", "measured"):
            data = json.loads(original)
            case = data["cases"][0]
            if change == "answer":
                case["replies"][0]["answer"] = "other"
            if change == "release":
                case["cleanup"]["response"]["leases_released"] = ["other"]
            if change == "slot":
                case["replies"][0]["slot"] = case["replies"][1]["slot"]
            if change == "measured":
                case["load_response"]["measured"]["n_ctx"] -= 1
            path.write_text(json.dumps(data))
            pin["sha256"] = evidence.digest(path.read_bytes())
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.build()

    def test_no_unverified_churn_or_profile(self):
        pin, path = self.record("qwen4_churn")
        data = json.loads(path.read_bytes())
        data["refused_stale"] = False
        path.write_text(json.dumps(data))
        pin["sha256"] = evidence.digest(path.read_bytes())
        with self.assertRaisesRegex(ValueError, "churn"):
            self.build()
        pin["profile_sha256"] = "a" * 64
        with self.assertRaisesRegex(ValueError, "drift"):
            self.build()

    def test_no_path_escape_or_unknown_fields(self):
        pin, _ = self.record("k2_256")
        pin["path"] = "../elsewhere.json"
        with self.assertRaisesRegex(ValueError, "reference"):
            self.build()
        pin["command"] = "no"
        with self.assertRaisesRegex(ValueError, "fields"):
            self.build()
