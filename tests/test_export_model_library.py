"""Contract checks for the benchmark-owned model export."""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/active"))
import export_model_library as exporter  # noqa: E402


class ModelExportContractTest(unittest.TestCase):
    def test_export_is_deterministic_and_covers_every_profile(self):
        first = exporter.build()
        self.assertEqual(first, exporter.build())
        payload = {key: value for key, value in first.items() if key != "source_sha256"}
        self.assertEqual(first["source_sha256"], hashlib.sha256(exporter.canonical_bytes(payload)).hexdigest())
        self.assertEqual(set(first["registry"]["models"]), set(first["resolved_profiles"]))
        self.assertEqual(set(first["tuning_profiles"]["models"]),
                         set(first["resolved_tuning_profiles"]))
        self.assertTrue(first["resolved_tuning_profiles"]["qwen3-coder:30b-a3b"]["system_prompt"])
        for mid, entry in first["registry"]["models"].items():
            self.assertEqual(set(entry["profiles"]), set(first["resolved_profiles"][mid]))
            for name, resolved in first["resolved_profiles"][mid].items():
                self.assertEqual((resolved["model"], resolved["profile"]), (mid, name))

    def test_active_profiles_do_not_exceed_promoted_loading_stage(self):
        registry = exporter.read("model_registry.json")
        for mid, entry in registry["models"].items():
            if entry.get("status") != "active":
                continue
            stage = entry.get("loading_stage") or {}
            limit = stage.get("context_limit")
            if type(limit) is not int or stage.get("state") != "ready_for_benchmark":
                continue
            for name, profile in entry.get("profiles", {}).items():
                size = (profile.get("runtime") or {}).get("ctx_size")
                if type(size) is int:
                    self.assertLessEqual(size, limit, f"{mid}/{name} exceeds loading stage")

    def test_published_file_matches_current_source(self):
        published = json.loads(exporter.OUTPUT.read_text(encoding="utf-8"))
        self.assertEqual(published, exporter.build())

    def test_summary_shows_newest_smoke_with_its_metadata(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "results/runtime_experiments").mkdir(parents=True)
            records = [
                {"model": "m:9b", "test_id": "bbh_flexible", "score": 0.80,
                 "run_class": "smoke", "run_at": "2026-10-19T01:00:00Z"},
                {"model": "m:9b", "test_id": "bbh_flexible", "score": 0.85,
                 "run_class": "validated", "run_at": "2026-10-18T01:00:00Z"},
                {"model": "m:9b", "test_id": "drop_flexible", "score": 0.2,
                 "run_class": "smoke", "run_at": "2026-10-19T01:00:09Z",
                 "runtime": {"config_id": "reasoning-extract-v4"}},
                {"model": "m:9b", "test_id": "drop_flexible", "score": 0.6,
                 "run_class": "validated", "run_at": "2026-10-19T01:00:00Z",
                 "runtime": {"config_id": "reasoning-extract-v5"},
                 "extractor_failure_count": 2, "sample_count": 10},
            ]
            (root / "results/model_benchmark_records.jsonl").write_text(
                "\n".join(json.dumps(row) for row in records) + "\n")
            (root / "results/runtime_experiments/m_9b_runtime_characterization_20261020.json").write_text(
                json.dumps({"runtime": {"ctx_size": 26880},
                            "decode": {"generation_tokens_per_second": 16.6}}))
            registry = {"models": {"m:9b": {"status": "active", "profiles": {"default": {}},
                                                "schedule": {"placement": "single_gpu", "tier": 1}},
                                   "old:7b": {"status": "archived", "profiles": {"default": {}}}}}
            roles = {"roles": {"single_1060": {"model": "m:9b"}}}
            original = exporter.ROOT
            try:
                exporter.ROOT = root
                result = exporter.summary(registry, roles)
            finally:
                exporter.ROOT = original
            first = result["models"][0]
            self.assertEqual(first["roles"], ["single_1060"])
            self.assertEqual(first["scores"]["bbh"]["score"], 0.80)
            self.assertEqual(first["scores"]["drop"]["score"], 0.2)
            self.assertEqual(first["scores"]["drop"]["run_class"], "smoke")
            self.assertEqual(first["runtime"]["decode_tps"], 16.6)
            self.assertEqual(result["models"][-1]["model"], "old:7b")

    def test_summary_labels_incomparable_scores_and_provenance(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "results").mkdir()
            records = [
                {"model": "m:9b", "test_id": "bbh_flexible", "score": 0.38,
                 "run_id": "old", "run_class": "validated", "sample_count": 100,
                 "run_at": "2026-01-01", "status": "success",
                 "methodology": {"id": "reasoning", "version": "1.0.0",
                                 "comparison_group": "extract-v1"},
                 "runtime": {"config_hash": "hash-old"}},
                {"model": "m:9b", "test_id": "bbh_flexible", "score": 1.0,
                 "run_id": "new", "run_class": "validated", "sample_count": 100,
                 "run_at": "2026-02-01", "status": "success",
                 "methodology": {"id": "reasoning", "version": "2.0.0",
                                 "comparison_group": "extract-v2"},
                 "runtime": {"config_hash": "hash-new"}},
            ]
            (root / "results/model_benchmark_records.jsonl").write_text(
                "\n".join(json.dumps(row) for row in records) + "\n")
            original = exporter.ROOT
            try:
                exporter.ROOT = root
                result = exporter.summary(
                    {"models": {"m:9b": {"status": "active", "profiles": {}}}},
                    {"roles": {}})
            finally:
                exporter.ROOT = original
            model = result["models"][0]
            self.assertEqual(model["scores"]["bbh"]["score"], 1.0)
            self.assertEqual(model["scores"]["bbh"]["run_id"], "new")
            self.assertEqual(model["scores"]["bbh"]["config_hash"], "hash-new")
            self.assertIsNone(model["scores"]["bbh"]["reproduction"]["command"])
            groups = model["score_groups"]["bbh"]
            self.assertEqual([item["run_id"] for item in groups], ["old", "new"])
            self.assertEqual([item["config_hash"] for item in groups],
                             ["hash-old", "hash-new"])
            self.assertEqual([item["methodology"]["version"] for item in groups],
                             ["1.0.0", "2.0.0"])

    def test_pipeline_rollup_uses_latest_per_task_and_keeps_provenance(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "results").mkdir()
            tasks = ("custom_json_schema_strict", "custom_command_safety",
                     "custom_ambiguity_handling", "custom_tool_plan_sequence",
                     "custom_orchestration_tradeoff", "custom_long_context_extract")
            records = []
            for task in tasks:
                records.append({"model": "m:9b", "test_id": task, "score": 0.5,
                                "status": "success", "run_class": "validated", "run_at": "2026-01-01",
                                "methodology": {"id": "bench-pipeline/local-custom", "version": "2.0.0",
                                                "comparison_group": "pipeline-local-custom-v1"}})
            records.append({"model": "m:9b", "test_id": tasks[0], "score": 1.0,
                            "status": "success", "run_class": "validated", "run_at": "2026-02-01",
                            "command": "run newest JSON", "methodology": {
                                "id": "bench-pipeline/local-custom", "version": "2.1.0",
                                "comparison_group": "pipeline-local-custom-v2"}})
            (root / "results/model_benchmark_records.jsonl").write_text(
                "\n".join(json.dumps(row) for row in records) + "\n")
            original = exporter.ROOT
            try:
                exporter.ROOT = root
                model = exporter.summary({"models": {"m:9b": {"status": "active", "profiles": {}}}},
                                         {"roles": {}})["models"][0]
            finally:
                exporter.ROOT = original
            self.assertEqual(model["pipeline"], 0.583)
            self.assertEqual(model["pipeline_tests"], 6)
            self.assertEqual(model["pipeline_evidence"][tasks[0]]["reproduction"]["command"],
                             "run newest JSON")
            self.assertEqual(len(model["pipeline_by_group"]), 2)

    def test_dynamic_subagent_requires_a_complete_memory_curve(self):
        registry = {"models": {"m:9b": {}}}
        valid = {"schema_version": 1, "candidates": {"shared_worker": {
            "provider": "rig_shared_chat", "model": "m:9b",
            "context_cap": 262144, "context_allocation": "dynamic_at_attach",
            "context_min": 16384, "context_default": 65536,
            "max_attached_chats": 2,
            "memory_estimate": {"fixed_compute_mib": 100,
                                "kv_mib_at_262144": 1000,
                                "admission_reserve_mib": 256,
                                "method": "measured"}}}}
        exporter.validate_subagents(valid, registry)
        del valid["candidates"]["shared_worker"]["memory_estimate"]["admission_reserve_mib"]
        with self.assertRaisesRegex(ValueError, "invalid memory estimate"):
            exporter.validate_subagents(valid, registry)

    def test_shared_worker_evidence_must_be_published(self):
        registry = {"models": {"m:9b": {}}}
        row = {"schema_version": 1, "candidates": {"worker": {
            "provider": "rig_shared_chat", "model": "m:9b",
            "context_cap": 65536, "context_allocation": "fixed_per_chat",
            "max_attached_chats": 1,
            "evidence": "results/runtime_experiments/missing/README.md"}}}
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "evidence is missing"):
                exporter.validate_subagents(row, registry, Path(folder))


if __name__ == "__main__":
    unittest.main()
