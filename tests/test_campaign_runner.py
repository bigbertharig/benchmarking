import importlib.util
import json
from datetime import datetime, timezone
import shlex
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUNNER_PATH = ROOT / "scripts" / "active" / "run_campaign.py"
SPEC = importlib.util.spec_from_file_location("benchmark_campaign_runner", RUNNER_PATH)
RUNNER = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = RUNNER
SPEC.loader.exec_module(RUNNER)
RUNNER.SHARED_ROOT = ROOT
RUNNER.BENCHMARKING_SCRIPTS = ROOT
RUNNER.SUITE_CONTRACTS_PATH = ROOT / "docker" / "suite_contracts.json"
RUNNER.load_suite_contracts()


def runtime(gpus=(0,), port=11434, profile="m-g0"):
    return RUNNER.Runtime(profile=profile, port=port, gpu_ids=list(gpus), ctx=16384)


class FakeLoad:
    """A finished `rigctl load-model --json` process."""

    def __init__(self, answer, returncode=0):
        self.answer, self.returncode = answer, returncode

    def poll(self):
        return self.returncode

    def communicate(self):
        return json.dumps(self.answer), ""


class CampaignRunnerTests(unittest.TestCase):
    def _patch(self, **replacements):
        originals = {name: getattr(RUNNER, name) for name in replacements}
        for name, value in replacements.items():
            setattr(RUNNER, name, value)
        self.addCleanup(lambda: [setattr(RUNNER, n, v) for n, v in originals.items()])

    def test_owner_guard_sample_is_durable_and_visible_in_status(self):
        with tempfile.TemporaryDirectory() as directory:
            class Result:
                returncode = 0
                stdout = json.dumps({"observed_at": datetime.now(timezone.utc).isoformat(),
                                     "guard": {"schema": "rig-hardware-telemetry/1",
                                               "fresh": True,
                                               "sampled_at": datetime.now(timezone.utc).isoformat(),
                                               "level": "warn", "why": "hot",
                                               "gpu_power_total_w": 720,
                                               "gpu_temp_max_c": 83,
                                               "gpus": [{"index": 0, "temp_c": 83, "power_w": 720}]}})
            self._patch(HISTORY_ROOT=Path(directory))
            from unittest.mock import patch
            with patch.object(RUNNER.subprocess, "run", return_value=Result()):
                state = self._state()
                sample = RUNNER.sample_owner_guard(state)
            self.assertEqual(sample["level"], "warn")
            self.assertEqual(sample["gpu_power_total_w"], 720)
            self.assertEqual(sample["gpus"][0]["index"], 0)
            self.assertEqual(json.loads(Path(state.guard_telemetry["samples"]).read_text()
                                        .splitlines()[0])["level"], "warn")
            self.assertEqual(RUNNER.build_status_dict(state)["guard_telemetry"]["latest"], sample)

    def test_owner_critical_stops_campaign_with_cleanup_receipt(self):
        block = RUNNER.BlockState("a", {**self._common(), "id": "a",
                                        "suite": "bench-pipeline"})
        block.status = RUNNER.WAITING_GPU
        state = self._state(block)
        cancelled = []
        statuses = []
        self._patch(sample_owner_guard=lambda _: {"level": "critical", "why": "GPU 90 C"},
                    cancel_owner=lambda owner, reason: cancelled.append((owner, reason)),
                    write_status=lambda state: statuses.append(state.status),
                    write_checkpoint=lambda _: None)
        scheduler = RUNNER.Scheduler(state)
        self.assertEqual(scheduler.run(), 1)
        self.assertEqual(state.status, "thermal_aborted")
        self.assertEqual(statuses[-1], "thermal_aborted")
        self.assertEqual(cancelled[0][0], "campaign-unit")
        self.assertIn("critical", cancelled[0][1])

    def test_missing_owner_telemetry_holds_loads_then_aborts_with_cleanup(self):
        block = RUNNER.BlockState("a", {**self._common(), "id": "a",
                                        "suite": "bench-pipeline"})
        block.status = RUNNER.WAITING_GPU
        state = self._state(block)
        cancelled = []
        statuses = []
        self._patch(sample_owner_guard=lambda _: {"level": "unavailable"},
                    GUARD_SAMPLE_INTERVAL_S=0, TICK_INTERVAL=0,
                    cancel_owner=lambda owner, reason: cancelled.append((owner, reason)),
                    write_status=lambda state: statuses.append(state.status),
                    write_checkpoint=lambda _: None)
        scheduler = RUNNER.Scheduler(state)
        self.assertEqual(scheduler.run(), 1)
        self.assertEqual(state.status, "telemetry_aborted")
        self.assertEqual(statuses[-1], "telemetry_aborted")
        self.assertEqual(len(cancelled), 1)

    def test_cached_critical_is_unavailable_not_an_owner_decision(self):
        with tempfile.TemporaryDirectory() as directory:
            class Result:
                returncode = 0
                stdout = json.dumps({"from_copy": True,
                                     "guard": {"schema": "rig-hardware-telemetry/1", "level": "critical", "fresh": True,
                                               "sampled_at": datetime.now(timezone.utc).isoformat()}})
            self._patch(HISTORY_ROOT=Path(directory))
            from unittest.mock import patch
            with patch.object(RUNNER.subprocess, "run", return_value=Result()):
                sample = RUNNER.sample_owner_guard(self._state())
            self.assertEqual(sample["level"], "unavailable")

    def test_old_owner_critical_is_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            class Result:
                returncode = 0
                stdout = json.dumps({"guard": {"schema": "rig-hardware-telemetry/1", "level": "critical", "fresh": True,
                                               "sampled_at": "2026-11-01T00:00:00Z"}})
            self._patch(HISTORY_ROOT=Path(directory))
            from unittest.mock import patch
            with patch.object(RUNNER.subprocess, "run", return_value=Result()):
                sample = RUNNER.sample_owner_guard(self._state())
            self.assertEqual(sample["level"], "unavailable")
            self.assertIn("older", sample["error"])

    def test_registry_drives_command_for_every_suite(self):
        for suite in sorted(RUNNER.SUPPORTED_SUITES):
            with self.subTest(suite=suite):
                config = {
                    "id": suite,
                    "model": "qwen3-coder:30b-a3b",
                    "gguf": "/tmp/model.gguf",
                    "suite": suite,
                    "suite_args": [],
                    "run_class": "smoke",
                    "_run_id": "unit",
                }
                block = RUNNER.BlockState(suite, config)
                command = RUNNER.build_suite_cmd(block, runtime())
                self.assertIn(suite, command)
                self.assertIn("--model", command)
                self.assertIn("--run-name", command)
                self.assertIn("--run-class", command)
                self.assertIn("--results-dir", command)
                self.assertIn("http://localhost:11434", command)
                self.assertNotIn("--gguf", command)
                self.assertIn("HOME=/tmp/benchmark-home", command)
                self.assertEqual(command[2], "-e")
                replay = json.loads(command[3].removeprefix("BENCHMARK_REPRODUCE_COMMAND_JSON="))
                self.assertEqual(replay, command[:2] + command[4:])
                self.assertTrue(any(value.startswith("HF_HOME=") for value in command))
                self.assertIn(
                    f"{RUNNER.TUNING_PROFILES_PATH}:/benchmark-scripts/model_tuning_profiles.json:ro",
                    command,
                )

    def test_portable_campaign_owns_records_for_shell_code_and_python_suites(self):
        self._patch(PORTABLE_BUNDLE=True, HISTORY_ROOT=Path("/mnt/shared/logs/benchmarks/campaigns/history"))
        root = "/mnt/shared/logs/benchmarks/campaigns/history/portable/unit"
        records = root + "/model_benchmark_records.jsonl"
        for suite in sorted(RUNNER.SUPPORTED_SUITES):
            with self.subTest(suite=suite):
                block = RUNNER.BlockState("a", {"id": "a", "model": "ministral-3:3b",
                                                "gguf": "/tmp/model.gguf", "suite": suite,
                                                "suite_args": [], "run_class": "smoke",
                                                "_campaign_name": "portable", "_run_id": "unit"})
                command = RUNNER.build_suite_cmd(block, runtime())
                self.assertIn("BENCHMARK_RECORDS_PATH=" + records, command)
                if suite == "bench-code":
                    self.assertIn("BENCHMARK_RECORD_SCRIPT=/benchmark-scripts/scripts/active/record_benchmark_result.py",
                                  command)
                self.assertIn("BENCHMARK_REFERENCE_OUTPUT=" + root + "/MODEL_BENCHMARK_REFERENCE.md", command)
                self.assertIn("BENCHMARK_SCOREBOARD_OUTPUT=" + root + "/model_library_scoreboard.json", command)
                if suite in RUNNER.DIRECT_RECORD_SUITES:
                    self.assertEqual(command[command.index("--records") + 1], records)
                    self.assertEqual(command[command.index("--reference-output") + 1],
                                     root + "/MODEL_BENCHMARK_REFERENCE.md")
                    self.assertEqual(command[command.index("--scoreboard-output") + 1],
                                     root + "/model_library_scoreboard.json")
                else:
                    self.assertNotIn("--records", command)

    def test_profile_alias_is_resolved_before_launch(self):
        profile = RUNNER._lookup_tuning("qwen3-coder:30b-a3b")
        self.assertIsNotNone(profile)
        self.assertTrue(profile["system_prompt"].strip())
        self.assertIn("ctx_size", profile["runtime"])
        self.assertEqual(RUNNER.TUNING_PROFILES_PATH.name, "model_tuning_profiles.json")
        self.assertEqual(RUNNER.TUNING_PROFILES_PATH.parent, ROOT)

    def test_registry_gguf_uses_imported_orchestration_model(self):
        self.assertEqual(
            RUNNER.registry_gguf("qwen3-coder:30b-a3b"),
            RUNNER.model_library.resolve("qwen3-coder:30b-a3b")["gguf_path"],
        )

    def test_multi_gpu_suite_command_quotes_device_list(self):
        config = {
            "id": "runtime",
            "model": "ministral-3:14b",
            "gguf": "/tmp/model.gguf",
            "suite": "bench-runtime",
            "suite_args": [],
            "run_class": "smoke",
            "_run_id": "unit",
        }
        block = RUNNER.BlockState("runtime", config)
        command = RUNNER.build_suite_cmd(block, runtime((1, 3), 11435))
        index = command.index("--gpus")
        self.assertEqual(command[index + 1], '"device=1,3"')
        gpu_ids_index = command.index("--gpu-ids")
        self.assertEqual(command[gpu_ids_index + 1], "0,1")
        self.assertEqual(command[command.index("--hardware-id") + 1], "rig-gpu_1_3-gpu1-3")

    def test_single_gpu_runtime_telemetry_uses_container_gpu_zero(self):
        config = {
            "id": "runtime",
            "model": "ministral-3:3b",
            "gguf": "/tmp/model.gguf",
            "suite": "bench-runtime",
            "suite_args": [],
            "run_class": "smoke",
            "_run_id": "unit",
        }
        block = RUNNER.BlockState("runtime", config)
        command = RUNNER.build_suite_cmd(block, runtime((2,), 11436))
        gpu_ids_index = command.index("--gpu-ids")
        self.assertEqual(command[gpu_ids_index + 1], "0")

    # Placement: omitted (the manager picks) or explicit pinned cards.

    def test_placement_is_pinned_cards_or_the_managers_choice(self):
        self.assertIsNone(RUNNER.block_gpus({}))
        self.assertEqual(RUNNER.block_gpus({"gpus": [3, 0, 1, 2]}), [0, 1, 2, 3])
        for gone in ("single", "split", "brain", "gpu_1_3"):
            with self.assertRaises(ValueError) as raised:
                RUNNER.block_gpus({"placement": gone})
            self.assertIn("use gpus", str(raised.exception))

    def test_parallel_campaigns_have_distinct_suite_containers(self):
        def block_for(run_id):
            return RUNNER.BlockState("m1_t1_bench_reasoning", {
                "id": "m1_t1_bench_reasoning", "model": "ministral-3:3b",
                "gguf": "/tmp/model.gguf", "suite": "bench-reasoning",
                "suite_args": [], "run_class": "smoke", "_run_id": run_id,
                "_campaign_name": "parallel",
            })
        first, second = block_for("run-one"), block_for("run-two")
        names = [RUNNER.suite_container_name(block) for block in (first, second)]
        self.assertEqual(len(set(names)), 2)
        for block, name in zip((first, second), names):
            command = RUNNER.build_suite_cmd(block, runtime())
            self.assertEqual(command[command.index("--name") + 1], name)
        stopped = []
        with tempfile.TemporaryDirectory() as tmp:
            self._patch(HISTORY_ROOT=Path(tmp), docker_stop=stopped.append)
            with patch.object(RUNNER.subprocess, "Popen", return_value=object()):
                for block in (first, second):
                    RUNNER.start_suite(block, runtime())
                    block.config["_log_file"].close()
        self.assertEqual(stopped, names)

    def test_load_request_names_only_what_the_block_sets(self):
        block = RUNNER.BlockState("b", {"id": "b", "model": "nemotron-3.5-bolt:74b-a9b"})
        cmd = RUNNER.load_cmd(block, "campaign-run-1")
        remote = " ".join(cmd[cmd.index("python3"):])
        self.assertIn("load-model nemotron-3.5-bolt:74b-a9b --use benchmark --json --owner campaign-run-1", remote)
        self.assertIn("--wait 7200", remote)
        for absent in ("--gpus", "--ctx", "--args", "--profile"):
            self.assertNotIn(absent, remote)
        pinned = RUNNER.BlockState("p", {"id": "p", "model": "m", "gpus": [0, 1, 2, 3], "ctx_size": 8192,
                                         "runtime_args": ["--reasoning", "on"], "wait_s": -1})
        remote = " ".join(RUNNER.load_cmd(pinned, "o"))
        self.assertIn("--gpus 0,1,2,3", remote)
        self.assertIn("--ctx 8192", remote)
        self.assertIn("--wait forever", remote)
        self.assertIn(shlex.quote("--args=--reasoning on"), remote)  # argparse accepts flag-like values via =
        self.assertNotIn("--args ", remote)

    def test_manager_answer_becomes_the_runtime(self):
        ok = FakeLoad({"state": "ready", "profile": "bolt-g0-1-2-3", "port": 11434, "gpus": [0, 1, 2, 3],
                       "ctx": 16384, "estimate": {"gguf_path": "/mnt/shared/models/b/Bolt-Q3.gguf"}})
        rt, gguf = RUNNER.finish_load(ok)
        self.assertEqual((rt.profile, rt.port, rt.gpu_ids, rt.ctx), ("bolt-g0-1-2-3", 11434, [0, 1, 2, 3], 16384))
        self.assertEqual(rt.container, "rig-remote-bolt-g0-1-2-3")
        self.assertEqual(gguf, "Bolt-Q3.gguf")
        refused = FakeLoad({"error": {"message": "busy: remote (ready)"}}, returncode=1)
        with self.assertRaises(RuntimeError) as raised:
            RUNNER.finish_load(refused)
        self.assertIn("busy: remote", str(raised.exception))

    # Scheduling

    def _common(self, **extra):
        return {"model": "qwen3-coder:30b-a3b", "gguf": "/tmp/model.gguf", "runtime_args": [],
                "suite_args": [], "run_class": "smoke", "_run_id": "unit", **extra}

    def _state(self, *blocks):
        return RUNNER.CampaignState(name="unit", run_id="unit", manifest_path="unit.json",
                                    blocks={b.block_id: b for b in blocks}, started_at=RUNNER.now_iso())

    def test_one_load_request_in_flight(self):
        a = RUNNER.BlockState("a", {**self._common(), "id": "a", "suite": "bench-pipeline"})
        b = RUNNER.BlockState("b", {**self._common(model="ministral-3:3b"), "id": "b", "suite": "bench-pipeline"})
        a.status = b.status = RUNNER.WAITING_GPU
        started = []
        self._patch(start_load=lambda block, owner: started.append((block.block_id, owner)) or object())
        sched = RUNNER.Scheduler(self._state(a, b))
        sched.try_start_load()
        sched.try_start_load()
        self.assertEqual(started, [("a", "campaign-unit")])
        self.assertEqual((a.status, b.status), (RUNNER.LOADING, RUNNER.WAITING_GPU))

    def test_refused_load_fails_the_block_with_the_managers_reason(self):
        block = RUNNER.BlockState("a", {**self._common(), "id": "a", "suite": "bench-pipeline"})
        sched = RUNNER.Scheduler(self._state(block))
        block.status, sched.loading_block = RUNNER.LOADING, "a"
        sched.load_proc = FakeLoad({"error": {"message": "won't fit on GPU [1]"}}, returncode=4)
        sched.check_load_complete()
        self.assertEqual(block.status, RUNNER.FAILED)
        self.assertIn("won't fit", block.error)
        self.assertIsNone(sched.loading_block)

    def test_resume_rejects_changed_input_before_touching_hardware(self):
        with tempfile.TemporaryDirectory() as directory:
            self._patch(HISTORY_ROOT=Path(directory))
            block = RUNNER.BlockState("a", {**self._common(), "suite": "bench-pipeline"})
            block.status = RUNNER.COMPLETED
            RUNNER.write_checkpoint(self._state(block))
            changed = RUNNER.BlockState("a", {**block.config, "limit": 10})
            with self.assertRaisesRegex(SystemExit, "changed checkpoint"):
                RUNNER.load_checkpoint(self._state(changed))
            self.assertEqual(changed.status, RUNNER.PENDING)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux campaign owner")
    def test_exclusive_owner_and_fresh_launch(self):
        with tempfile.TemporaryDirectory() as directory:
            self._patch(HISTORY_ROOT=Path(directory))
            state = self._state(RUNNER.BlockState("a", self._common()))
            with RUNNER.campaign_owner(state, "campaign-unit", fresh=True):
                with self.assertRaisesRegex(SystemExit, "already active"):
                    with RUNNER.campaign_owner(state, "campaign-unit"):
                        self.fail("duplicate admitted")
                RUNNER.write_checkpoint(state)
            with self.assertRaisesRegex(SystemExit, "already used"):
                with RUNNER.campaign_owner(state, "campaign-unit", fresh=True):
                    self.fail("old run accepted")
            with RUNNER.campaign_owner(state, "campaign-unit"):
                pass

    def test_completed_block_resume_keeps_log_and_runtime_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            self._patch(HISTORY_ROOT=Path(directory))
            first = RUNNER.BlockState("first", {**self._common(), "id": "first", "suite": "bench-pipeline"})
            first.status = RUNNER.COMPLETED
            first.started_at = "2026-11-27T03:08:00+00:00"
            first.ended_at = "2026-11-27T03:09:00+00:00"
            first.exit_code = 0
            first.identity = {"gguf": "Ministral-3-3B-Q4_K_M.gguf", "lease": "lease-1"}
            first.suite_log_path = Path("/mnt/shared/logs/first.log")
            RUNNER.write_checkpoint(self._state(first))
            restored = RUNNER.BlockState("first", {**self._common(), "id": "first", "suite": "bench-pipeline"})
            state = self._state(restored)
            self.assertTrue(RUNNER.load_checkpoint(state))
            entry = RUNNER.build_status_dict(state)["blocks"]["first"]
            self.assertEqual(entry["status"], RUNNER.COMPLETED)
            self.assertEqual(entry["runtime_identity"], first.identity)
            self.assertEqual(entry["log_path"], str(first.suite_log_path))
            self.assertEqual(entry["exit_code"], 0)

    def test_runtime_group_reuses_runtime_for_next_suite(self):
        common = self._common(runtime_group="model-a")
        first = RUNNER.BlockState("first", {**common, "id": "first", "suite": "bench-pipeline"})
        second = RUNNER.BlockState("second", {**common, "id": "second", "suite": "bench-knowledge"})
        scheduler = RUNNER.Scheduler(self._state(first, second), dry_run=True)
        first.status = RUNNER.COMPLETED
        first.runtime = runtime()
        self.assertTrue(scheduler.handoff_runtime(first))
        self.assertEqual(second.status, RUNNER.RUNNING_SUITE)
        self.assertEqual(second.runtime.profile, "m-g0")
        self.assertIsNone(first.runtime)

    def test_runtime_group_handoff_skips_completed_suites(self):
        common = self._common(model="model-a", runtime_group="model-a")
        first = RUNNER.BlockState("first", {**common, "id": "first", "suite": "bench-pipeline"})
        skipped = RUNNER.BlockState("skipped", {**common, "id": "skipped", "suite": "bench-knowledge"})
        last = RUNNER.BlockState("last", {**common, "id": "last", "suite": "bench-runtime"})
        skipped.status = RUNNER.COMPLETED
        scheduler = RUNNER.Scheduler(self._state(first, skipped, last), dry_run=True)
        first.status = RUNNER.COMPLETED
        first.runtime = runtime()
        self.assertTrue(scheduler.handoff_runtime(first))
        self.assertEqual(last.status, RUNNER.RUNNING_SUITE)

    def test_max_active_models_blocks_a_different_group(self):
        first = RUNNER.BlockState("first", {**self._common(model="model-a", runtime_group="model-a"),
                                            "id": "first", "suite": "bench-pipeline"})
        second = RUNNER.BlockState("second", {**self._common(model="model-b", runtime_group="model-b"),
                                              "id": "second", "suite": "bench-pipeline"})
        scheduler = RUNNER.Scheduler(self._state(first, second), dry_run=True, max_active_models=1)
        first.status = RUNNER.RUNNING_SUITE
        first.runtime = runtime((1,), 11435)
        second.status = RUNNER.WAITING_GPU
        scheduler.try_start_load()
        self.assertEqual(second.status, RUNNER.WAITING_GPU)

    def test_runtime_group_does_not_reuse_dead_runtime(self):
        common = self._common(runtime_group="model-a")
        first = RUNNER.BlockState("first", {**common, "id": "first", "suite": "bench-pipeline"})
        second = RUNNER.BlockState("second", {**common, "id": "second", "suite": "bench-knowledge"})
        scheduler = RUNNER.Scheduler(self._state(first, second))
        first.status = RUNNER.FAILED
        first.runtime = runtime()
        unloaded = []
        self._patch(served_model_id=lambda port: None, unload_runtime=lambda rt: unloaded.append(rt.profile))
        self.assertFalse(scheduler.handoff_runtime(first))
        self.assertEqual(second.status, RUNNER.PENDING)
        self.assertIsNone(first.runtime)
        self.assertEqual(unloaded, ["m-g0"])

    def test_shutdown_unloads_and_cancels_what_the_run_owns(self):
        block = RUNNER.BlockState("a", {**self._common(), "id": "a", "suite": "bench-pipeline"})
        block.status, block.runtime = RUNNER.RUNNING_SUITE, runtime()
        calls = []
        self._patch(unload_runtime=lambda rt: calls.append(("unload", rt.profile)),
                    cancel_owner=lambda owner, reason: calls.append(("cancel", owner)),
                    write_status=lambda state: None, write_checkpoint=lambda state: None)
        RUNNER.Scheduler(self._state(block)).shutdown()
        self.assertEqual(calls, [("unload", "m-g0"), ("cancel", "campaign-unit")])
        self.assertEqual(block.status, RUNNER.FAILED)

    # Runtime identity: campaign 20260820_modern_validation_l50_retry3 recorded three
    # brain models' results against a stale qwen3.6 server that was healthy on 11434.

    def _brain_block(self, block_id="brain-lane", gguf="/models/Qwen3.5-27B-Q4_K_M.gguf"):
        config = {
            "id": block_id, "model": "qwen3.5:27b", "gguf": gguf, "gpus": [0],
            "suite": "bench-pipeline", "runtime_args": [], "suite_args": [], "run_class": "smoke",
            "_run_id": "unit",
        }
        return RUNNER.BlockState(block_id, config)

    def _loaded_scheduler(self, block, served_gguf="Qwen3.5-27B-Q4_K_M.gguf", backend="llama"):
        scheduler = RUNNER.Scheduler(self._state(block))
        block.status = RUNNER.LOADING
        block.load_started_at = RUNNER.now_iso()
        scheduler.loading_block = block.block_id
        scheduler.load_proc = FakeLoad({"state": "ready", "profile": "qwen3.5-27b-g0", "port": 11434,
                                        "gpus": [0], "ctx": 16384, "model": block.model, "lease": "lease-1",
                                        "measured": {"backend": backend},
                                        "estimate": {"gguf_path": f"/mnt/shared/models/q/{served_gguf}"}})
        return scheduler

    def test_identity_mismatch_fails_lane_without_starting_suite(self):
        block = self._brain_block()
        scheduler = self._loaded_scheduler(block)
        unloaded, suites = [], []
        self._patch(
            served_model_id=lambda port: "Qwen3.6-27B-Q4_K_M.gguf",
            container_info=lambda name: {"running": "true", "id": "abc", "image": "runtime:test"},
            unload_runtime=lambda rt: unloaded.append(rt.profile),
            start_suite=lambda b, r: suites.append(b),
        )
        scheduler.check_load_complete()
        self.assertEqual(block.status, RUNNER.FAILED)
        self.assertIn("serves Qwen3.6-27B-Q4_K_M.gguf, expected Qwen3.5-27B-Q4_K_M.gguf", block.error)
        self.assertEqual(suites, [])
        self.assertEqual(unloaded, ["qwen3.5-27b-g0"])
        self.assertIsNone(scheduler.loading_block)

    def test_manager_loading_another_file_is_an_identity_mismatch(self):
        block = self._brain_block()
        scheduler = self._loaded_scheduler(block, served_gguf="Other.gguf")
        self._patch(
            served_model_id=lambda port: "Qwen3.5-27B-Q4_K_M.gguf",
            container_info=lambda name: {"running": "true", "id": "abc", "image": "runtime:test"},
            unload_runtime=lambda rt: None, start_suite=lambda b, r: object(),
        )
        scheduler.check_load_complete()
        self.assertEqual(block.status, RUNNER.FAILED)
        self.assertIn("the manager loaded Other.gguf", block.error)

    def test_healthy_port_without_owned_container_is_not_ready(self):
        block = self._brain_block()
        scheduler = self._loaded_scheduler(block)
        suites = []
        self._patch(
            served_model_id=lambda port: "Qwen3.5-27B-Q4_K_M.gguf",
            container_info=lambda name: None,
            unload_runtime=lambda rt: None,
            start_suite=lambda b, r: suites.append(b),
        )
        scheduler.check_load_complete()
        self.assertEqual(block.status, RUNNER.FAILED)
        self.assertIn("rig-remote-qwen3.5-27b-g0 is not running", block.error)
        self.assertEqual(suites, [])

    def test_matching_identity_starts_suite_and_records_evidence(self):
        block = self._brain_block()
        scheduler = self._loaded_scheduler(block)
        self._patch(
            served_model_id=lambda port: "Qwen3.5-27B-Q4_K_M.gguf",
            container_info=lambda name: {"running": "true", "id": "abc123", "image": "runtime:test"},
            start_suite=lambda b, r: object(),
        )
        scheduler.check_load_complete()
        self.assertEqual(block.status, RUNNER.RUNNING_SUITE)
        self.assertEqual(block.identity["observed"], "Qwen3.5-27B-Q4_K_M.gguf")
        self.assertEqual(block.identity["container_id"], "abc123")
        self.assertEqual(block.identity["profile"], "qwen3.5-27b-g0")
        status = RUNNER.build_status_dict(scheduler.state)
        self.assertEqual(status["blocks"]["brain-lane"]["runtime_identity"]["port"], 11434)
        self.assertEqual(status["blocks"]["brain-lane"]["gpu_slot"], "gpu_0")

    def test_registered_strata_alias_keeps_exact_gguf_identity(self):
        gguf = "Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00001-of-00002.gguf"
        block = self._brain_block(gguf=f"/models/{gguf}")
        block.config["_served_model_id"] = "qwen3.8-flash-next-q2_0"
        scheduler = self._loaded_scheduler(block, served_gguf=gguf, backend="strata")
        self._patch(
            served_model_id=lambda port: "qwen3.8-flash-next-q2_0",
            manager_profile_info=lambda profile: {"state": "ready", "backend": "strata",
                                                  "model": block.model, "port": 11434,
                                                  "gpus": [0], "ctx_size": 16384, "lease": "lease-1"},
            container_info=lambda name: self.fail("Strata must not require Docker"),
            start_suite=lambda b, r: object(),
        )
        scheduler.check_load_complete()
        self.assertEqual(block.status, RUNNER.RUNNING_SUITE)
        self.assertEqual(block.identity["gguf"], gguf)
        self.assertEqual(block.identity["requested"], "qwen3.8-flash-next-q2_0")
        self.assertEqual(block.identity["lease"], "lease-1")

    def test_strata_alias_rejects_a_stale_manager_lease(self):
        gguf = "Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00001-of-00002.gguf"
        block = self._brain_block(gguf=f"/models/{gguf}")
        block.config["_served_model_id"] = "qwen3.8-flash-next-q2_0"
        scheduler = self._loaded_scheduler(block, served_gguf=gguf, backend="strata")
        self._patch(
            served_model_id=lambda port: "qwen3.8-flash-next-q2_0",
            manager_profile_info=lambda profile: {"state": "ready", "backend": "strata",
                                                  "model": block.model, "port": 11434,
                                                  "gpus": [0], "ctx_size": 16384, "lease": "other-lease"},
            unload_runtime=lambda rt: None,
            start_suite=lambda b, r: self.fail("stale Strata runtime must not be used"),
        )
        scheduler.check_load_complete()
        self.assertEqual(block.status, RUNNER.FAILED)
        self.assertIn("owned Strata profile is not ready", block.error)

    def test_identity_alias_comes_only_from_registry(self):
        strata = RUNNER.resolve_block_config({"id": "s", "model": "qwen3.8-flash-next:q2_0",
                                                  "suite": "bench-pipeline", "_served_model_id": "spoof"}, {})
        self.assertEqual(strata["_served_model_id"], "qwen3.8-flash-next-q2_0")
        ordinary = RUNNER.resolve_block_config({"id": "o", "model": "qwen3.8:27b",
                                                    "suite": "bench-pipeline", "_served_model_id": "spoof"}, {})
        self.assertNotIn("_served_model_id", ordinary)

    def test_runtime_group_does_not_reuse_runtime_with_wrong_identity(self):
        first = self._brain_block("first")
        second = self._brain_block("second")
        for block in (first, second):
            block.config["runtime_group"] = "model-a"
        scheduler = RUNNER.Scheduler(self._state(first, second))
        first.status = RUNNER.COMPLETED
        first.runtime = runtime()
        self._patch(
            served_model_id=lambda port: "Qwen3.6-27B-Q4_K_M.gguf",
            container_info=lambda name: {"running": "true", "id": "abc", "image": "runtime:test"},
            unload_runtime=lambda rt: None,
        )
        self.assertFalse(scheduler.handoff_runtime(first))
        self.assertEqual(second.status, RUNNER.PENDING)
        self.assertIsNone(second.runtime)

    def test_identity_change_during_suite_invalidates_block(self):
        block = self._brain_block()
        scheduler = RUNNER.Scheduler(self._state(block))
        block.status = RUNNER.RUNNING_SUITE
        block.runtime = runtime()
        block.identity = {"requested": "Qwen3.5-27B-Q4_K_M.gguf"}

        class Finished:
            def poll(self):
                return 0

        block.suite_process = Finished()
        self._patch(
            served_model_id=lambda port: "Qwen3.6-27B-Q4_K_M.gguf",
            unload_runtime=lambda rt: None,
        )
        scheduler.reap_finished()
        self.assertEqual(block.status, RUNNER.FAILED)
        self.assertIn("results invalid", block.error)

    # Preflight

    def test_limit_policy_fails_during_preflight(self):
        with tempfile.NamedTemporaryFile() as gguf:
            config = {
                "id": "pipeline",
                "model": "qwen3-coder:30b-a3b",
                "gguf": gguf.name,
                "suite": "bench-pipeline",
                "suite_args": [],
                "run_class": "smoke",
                "limit": 1,
            }
            blocks = {"pipeline": RUNNER.BlockState("pipeline", config)}
            with self.assertRaises(SystemExit) as raised:
                RUNNER.validate_resolved_blocks(blocks)
            self.assertIn("does not support bounded", str(raised.exception))

    def test_runtime_group_requires_identical_runtime_settings(self):
        with tempfile.NamedTemporaryFile() as gguf:
            common = {
                "model": "qwen3-coder:30b-a3b", "gguf": gguf.name, "gpus": [0],
                "runtime_args": [], "suite_args": [], "run_class": "smoke", "runtime_group": "model-a",
            }
            blocks = {
                "first": RUNNER.BlockState("first", {**common, "id": "first", "suite": "bench-pipeline", "ctx_size": 4096}),
                "second": RUNNER.BlockState("second", {**common, "id": "second", "suite": "bench-knowledge", "ctx_size": 8192}),
            }
            with self.assertRaises(SystemExit) as raised:
                RUNNER.validate_resolved_blocks(blocks)
            self.assertIn("changes runtime settings", str(raised.exception))

    def test_block_takes_its_gguf_from_the_registry(self):
        block = RUNNER.resolve_block_config({"id": "b", "model": "qwen3-coder:30b-a3b", "suite": "bench-pipeline",
                                             "ctx_size": 16384, "batch_size": 64, "runtime_image": "x"}, {})
        self.assertTrue(block["gguf"].endswith(".gguf"))
        self.assertNotIn("batch_size", block)
        self.assertNotIn("runtime_image", block)
        self.assertNotIn("_gguf_mismatch", block)
        wrong = RUNNER.resolve_block_config({"id": "w", "model": "qwen3-coder:30b-a3b", "suite": "bench-pipeline",
                                             "gguf": "/models/other.gguf"}, {})
        self.assertIn("not the registry's", wrong["_gguf_mismatch"])


class UpstreamRunnerTests(unittest.TestCase):
    def test_direct_lm_eval_bypasses_local_patches(self):
        for run_class in ("full", "smoke"):
            cfg = dict(model="m:a", suite="bench-reasoning", run_class=run_class,
                       suite_args=["--upstream-lm-eval", "--tasks", "bbh,drop"], _run_id="demo")
            if run_class == "smoke":
                cfg["limit"] = 10
            cmd = RUNNER.build_suite_cmd(RUNNER.BlockState("a", cfg), runtime())
            self.assertEqual(cmd[cmd.index("--entrypoint") + 1], "lm_eval")
            self.assertNotIn("--system_instruction", cmd)
            self.assertNotIn("--tuning-profiles", cmd)
            self.assertEqual("--limit" in cmd, run_class == "smoke")
            self.assertIn("/results/upstream_m_a_campaign_a_demo", cmd)
            self.assertIn("--log_samples", cmd)

    def test_reject_mislabeled_scope(self):
        cfg = dict(suite="bench-reasoning", suite_args=["--upstream-lm-eval", "--tasks", "bbh"])
        for changes in (dict(run_class="full", limit=10), dict(run_class="smoke"),
                        dict(run_class="full", suite_args=["--upstream-lm-eval", "--tasks","foo"])):
            with self.assertRaises(ValueError):
                RUNNER.upstream_command({**cfg, **changes}, 1234, "test")


def test_public_comparison_requires_matching_scope():
    from scripts.active.compare_lm_eval import compare
    result = {"model_name": "m", "results": {"gsm8k": {"accuracy": 0.8, "accuracy_stderr": 0.03}},
              "n-samples": {"gsm8k": {"original": 100, "effective": 100}},
              "configs": {"gsm8k": {"dataset_path": "gsm8k", "test_split": "test"}},
              "n-shot": {"gsm8k": 5}, "versions": {"gsm8k": 3}, "task_hashes": {"gsm8k": "x"},
              "lm_eval_version": "0.4.11", "fewshot_as_multiturn": True,
              "chat_template_sha": None, "system_instruction_sha": None,
              "system_instruction": None, "chat_template": None}
    report = compare(result, result)
    assert len(report) == 1 and report[0]["score_delta"] == 0
    for change in [{"n-shot": {"gsm8k": 0}}, {"task_hashes": {}},
                   {"n-samples": {"gsm8k": {"original": 100, "effective": 10}}},
                   {"results": {"gsm8k": {"flexible": 0.9}}}]:
        row = compare(result, {**result, **change})[0]
        assert row["issues"] and "score_delta" not in row


if __name__ == "__main__":
    unittest.main()
