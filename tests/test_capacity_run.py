import importlib.util
import sys
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("capacity_run", ROOT / "scripts" / "integration" / "capacity_run.py")
CAP = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = CAP
SPEC.loader.exec_module(CAP)


class CapacityRunTests(unittest.TestCase):
    def test_final_content_excludes_ifm_and_unclosed_reasoning(self):
        for tag in ("think", "ifm|think"):
            self.assertEqual(CAP.final_content(f"CODE</{tag}> wrong"), ("wrong", True))
            self.assertEqual(CAP.final_content(f"<{tag}>CODE"), ("", False))
            self.assertEqual(CAP.final_content(f"</{tag}><{tag}>CODE"), ("", True))
        self.assertEqual(CAP.final_content(" CODE "), ("CODE", False))

    def test_fit_asks_for_the_largest_context_on_the_chosen_cards(self):
        args = CAP.fit_args("m:7b", [0, 1, 2], None, None)
        self.assertEqual(args, ["fit", "m:7b", "--use", "benchmark", "--profile", "default", "--json",
                                "--context-mode", "max", "--gpus", "0,1,2"])
        self.assertIn("--cards", CAP.fit_args("m:7b", None, 2, None))
        self.assertIn("--margin-mb", CAP.fit_args("m:7b", [0], None, 256))
        fixed = CAP.fit_args("m:7b", [0, 1], None, None, 131072)
        self.assertEqual(fixed[fixed.index("--ctx") + 1], "131072")
        self.assertNotIn("--context-mode", fixed)

    def test_load_is_a_benchmark_load_at_exactly_the_planned_context(self):
        args = CAP.load_args("m:7b", [0, 1], 226816, "capacity-m_7b", None, wait_seconds=900)
        self.assertEqual(args[args.index("--ctx") + 1], "226816")
        self.assertEqual(args[args.index("--use") + 1], "benchmark")
        self.assertEqual(args[args.index("--profile") + 1], "default")
        self.assertEqual(args[args.index("--owner") + 1], "capacity-m_7b")
        self.assertEqual(args[args.index("--wait") + 1], "900")

    def test_busy_fit_can_wait_without_retrying_permanent_failures(self):
        busy = (4, {"error": {"message": "GPU busy", "code": 409, "rig_kind": "conflict"}})
        ready = (0, {"fits": True, "gpus": [0], "ctx": 65536})
        with mock.patch.object(CAP, "rigctl", side_effect=[busy, ready]) as cli, \
             mock.patch.object(CAP.time, "monotonic", side_effect=[0, 1]), \
             mock.patch.object(CAP.time, "sleep") as sleep:
            self.assertEqual(CAP.fit_with_wait(["fit", "model"], 60), ready)
        self.assertEqual(cli.call_count, 2)
        sleep.assert_called_once_with(10.0)

        denied = (4, {"error": {"message": "not approved", "code": 403}})
        with mock.patch.object(CAP, "rigctl", return_value=denied) as cli:
            self.assertEqual(CAP.fit_with_wait(["fit", "model"], 60), denied)
        cli.assert_called_once()

    def test_long_prompt_is_sized_to_the_target(self):
        self.assertEqual(CAP.repeats_for(10_000, 50, 100), 198)
        self.assertEqual(CAP.repeats_for(10, 50, 100), 1)

    def test_reference_depths_skip_what_the_loaded_context_cannot_hold(self):
        self.assertTrue(CAP.fits_depth(131072, 0.9, 126976, CAP.DECODE_TOKENS))
        self.assertFalse(CAP.fits_depth(131072, 0.9, 110000, CAP.DECODE_TOKENS))
        self.assertTrue(CAP.fits_depth(131072, 0.5, 110000, CAP.DECODE_TOKENS))

    def test_denied_fit_writes_a_terminal_capacity_receipt(self):
        with mock.patch.object(sys, "argv", ["capacity_run.py", "candidate", "--gpus", "0", "--ctx", "16384"]), \
             mock.patch.object(CAP, "rigctl", return_value=(4, {"error": {"message": "not approved for chat"}})), \
             mock.patch.object(CAP, "base_record", return_value={"kind": "capacity"}), \
             mock.patch.object(CAP, "write_record") as write:
            self.assertEqual(CAP.main(), 4)
        record = write.call_args.args[0]
        self.assertIs(record["fits"], False)
        self.assertEqual(record["error"], "not approved for chat")

    def test_failed_load_writes_a_terminal_capacity_receipt(self):
        plan = {"fits": True, "gpus": [0], "ctx": 16384}
        calls = [(0, plan), (1, {"error": {"message": "CUDA allocation failed"}}), (0, {})]
        with mock.patch.object(sys, "argv", ["capacity_run.py", "candidate", "--gpus", "0", "--ctx", "16384"]), \
             mock.patch.object(CAP, "rigctl", side_effect=calls), \
             mock.patch.object(CAP, "base_record", return_value={"kind": "capacity"}), \
             mock.patch.object(CAP, "write_record") as write:
            self.assertEqual(CAP.main(), 1)
        self.assertIn("CUDA allocation failed", write.call_args.args[0]["error"])

    def test_record_names_the_model_and_cards(self):
        self.assertEqual(CAP.slug("nemotron-3.5-bolt:74b-a9b"), "nemotron-3_5-bolt_74b-a9b")

    def test_gate8_diagnoses_projection_that_passes_then_ooms(self):
        record = {
            "plan": {"ctx": 423424, "cards": [{"gpu": 0, "projected_mb": 13000}]},
            "error": "load failed: cudaMalloc failed: out of memory while allocating buffer",
        }
        diagnosis = CAP.diagnose(record, gate8=True)
        self.assertEqual(diagnosis["outcome"], "blocked")
        self.assertFalse(diagnosis["promotion_allowed"])
        self.assertEqual({row["code"] for row in diagnosis["issues"]},
                         {"runtime_oom", "memory_estimate_invalid", "depth_probe_missing"})

    def test_gate8_requires_recall_in_the_final_answer(self):
        record = {
            "load": {"measured": {"cards": []}},
            "short_probe": {"generation_tokens_per_second": 10},
            "depth_probes": [
                {"target_fraction": .1, "recall_ok": True, "final_recall_ok": True},
                {"target_fraction": .9, "recall_ok": True, "final_recall_ok": False,
                 "finish_reason": "length", "recall_in": "reasoning"},
            ],
            "cleanup": {"returncode": 0, "response": {"errors": []}},
        }
        diagnosis = CAP.diagnose(record, gate8=True)
        self.assertEqual(diagnosis["outcome"], "blocked")
        self.assertIn("output_truncated", {row["code"] for row in diagnosis["issues"]})

    def test_gate8_passes_complete_final_recall_and_cleanup(self):
        record = {
            "load": {"ctx_allocated": 65536,
                     "measured": {"layers": 40, "offloaded": 40,
                                  "cards": [{"gpu": 0, "total_mb": 11000}]}},
            "plan": {"ctx": 65536, "cards": [{"gpu": 0, "projected_mb": 10500}]},
            "short_probe": {"generation_tokens_per_second": 10},
            "depth_probes": [
                {"target_fraction": .1, "recall_ok": True, "final_recall_ok": True},
                {"target_fraction": .9, "recall_ok": True, "final_recall_ok": True},
            ],
            "cleanup": {"returncode": 0, "response": {"errors": []}},
        }
        diagnosis = CAP.diagnose(record, gate8=True)
        self.assertEqual(diagnosis["outcome"], "passed")
        self.assertTrue(diagnosis["promotion_allowed"])

    def test_gate8_blocks_context_or_offload_recipe_drift(self):
        record = {
            "load": {"ctx_allocated": 32768, "measured": {"layers": 40, "offloaded": 35, "cards": []}},
            "plan": {"ctx": 65536, "cards": []},
            "short_probe": {"generation_tokens_per_second": 10},
            "depth_probes": [
                {"target_fraction": .1, "recall_ok": True, "final_recall_ok": True},
                {"target_fraction": .9, "recall_ok": True, "final_recall_ok": True},
            ],
            "cleanup": {"returncode": 0, "response": {"errors": []}},
        }
        codes = {row["code"] for row in CAP.diagnose(record, gate8=True)["issues"]}
        self.assertEqual(codes, {"context_mismatch", "partial_offload"})

    def test_gate8_cli_rejects_an_unfrozen_or_forced_decode_run(self):
        for argv in (
            ["capacity_run.py", "candidate", "--gate8", "--allow-eos"],
            ["capacity_run.py", "candidate", "--gate8", "--ctx", "65536"],
            ["capacity_run.py", "candidate", "--gate8", "--ctx", "65536", "--allow-eos", "--skip-depth"],
        ):
            with self.subTest(argv=argv), mock.patch.object(sys, "argv", argv), self.assertRaises(SystemExit):
                CAP.main()


if __name__ == "__main__":
    unittest.main()
