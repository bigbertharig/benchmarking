# Model integration helpers

## Ownership and portability

These scripts are the active managed-rig experiment adapters. Their Gateway/Orchestration
dependencies are explicit migration work, not prerequisites for all Benchmarking suites.
Benchmarking owns experiment definitions, measurements and results. Orchestration owns
physical admission, power policy, leases and runtime effects. Private imports and direct
sibling-script calls must become supported operations; managed failures must not silently
fall back to unleased execution. See [implementation status](../../README.md#implementation-status).
Endpoint-only evaluation and hardware experiments have separate prerequisites and receipts.

## Matched warm placement

Use `--profile` to select a registered single-slot profile. The default
is `interactive`. Use the [qualification guide](../../MODEL_QUALIFICATION.md)
for fixed-slot testing, task scores and promotion into the model library.

Use a rigctl-compatible controller command and a host with `rig observe`,
Docker and Python 3. The local controller and remote observations must refer
to the same machine. Select two or more eligible CUDA cards after checking
current inventory. Each trial holds only its own managed deployment and
releases it before trying the next. The example uses Bash variables and
requires a fresh output directory.

```sh
python3 scripts/integration/interactive_placement.py \
  --control-json '["rigctl"]' --rig-host "$RIG_SSH_ALIAS" \
  --library model_library_export.json --model qwen2.5-coder:7b \
  --comparison-id "$RUN_ID" --gpus "$FIRST_GPU" "$SECOND_GPU" \
  --output "results/runtime_experiments/$RUN_ID"
```

Use `--rig-host local` when the controller runs directly on the rig. A
different executable or wrapper can be supplied as a JSON argument array.
No managed-load failure falls back to a direct launch. Verify the output
and save a README.md describing the run before following the
[review and export contract](../../MODEL_LIBRARY_CONTRACT.md#matched-interactive-placement-trials).
The runner records experimental measurements and cannot publish them.

Small tools for NEW_MODEL_INTEGRATION.md Phases 4-7, written during the October 2026 brain
candidate integration. Run them on the rig (they talk to rig-local runtime ports and read
`/mnt/shared`). Model loads go through `run_runtime.sh`, which holds the rig-wide load lock; the
lanes load through the harness (llm-gateway `docs/MANAGER.md`, "Model loads").
The playbook now uses whole-number phases for new imports. Helper filenames and old receipts retain
their historical phase numbers; `LANE_START_AT=4.5` and `LANE_STOP_AFTER=3` remain accepted aliases.

Shared measurement and ordered series setup: [Tier diagnostics and test series](../../TIER_DIAGNOSTICS_AND_TEST_SERIES.md).

| Script | Phase | What it does |
|---|---|---|
| `litmus.py [port]` | 4 | The three litmus checks (555, JSON, code), no system prompt, temperature 0 |
| `runtime_char.py <model> <port> <gpus> <load_s> <source> <out.json> [k=v ...]` | 5 | 768-token decode with 1 s GPU sampling; writes a `results/runtime_experiments/` record |
| `chat_readiness.py` | 6 / 7 | Run 20 chat turns or use `--calibrate` to compare settings |
| `structured_answers.py` | 7 | Check JSON shape, evidence and citations before application replay |
| `phase4.sh <model> <tag> [port]` | historical | bench-pipeline (whole), bench-code (first 50 HumanEval), bench-reasoning limit 10 with raw samples |
| `p45.sh <model> <tag> <gguf> <ctx> "<off args>" "<on args>"` | 7 | Legacy helper: thinking off vs on, geoimport output budget, pipeline and geoimport; starts runtimes itself, so use only on an otherwise idle rig. The manager lane runs the thinking A/B with `LANE_START_AT=7` |
| `smoke_reasoning.sh <model> <run> [flags]` | historical | bbh + drop limit 10 with raw samples against :11434, for prompt or flag A/Bs; legacy direct-runtime helper |
| `bbh_misses.py <run> ...` | 9A | Classifies BBH misses: wrong answer vs missing answer phrase vs likely cut |
| `run_worker_lanes.sh <lane-list> <model> [model ...]` | 3-6 (7 on request) | Works through a queue of models on several lanes in parallel under one thermal guard; a lane is one card (`1`) or a card group (`1+3`, one model split across them), and each takes the next model as soon as it is free. Logs in `/mnt/shared/logs/benchmarks/worker_lanes_<ts>/` |
| `worker_lane.sh <gpu-group> <queue-file>` | 3-6 (7 on request) | One lane (used by the above): load through the manager, litmus, runtime record, Phase 6 chat checks, then pause with the model loaded. Holds a rig claim `lane-<group>` for the run. `LANE_STOP_AFTER=5` stops after Phase 5 runtime characterization; `LANE_START_AT=7` compares chat settings, or JSON with `LANE_EXPERIMENT=structured` |
| `harness_lease.sh acquire\|renew\|release` | - | Lease a GPU from the rig manager (llm-gateway on the Pi, `rigctl` over ssh). Unreachable manager: runs without a lease, audited as `no-lease` by `run_runtime.sh` |
| `run_model_context_bounds.py <model> --compact-gpus ... --ceiling-gpus ... --run-id ... --output ...` | 2 | Manager min/max fits and real full-offload load/unload checks on the smallest useful and longest-context card groups; checkpoint, summary, and terminal receipt. Start with `rigctl run-start` |
| `run_ram_offload_comparison.py --output ... [--model GGUF] [--ctx N] [--only-mode 3090_full] [--gpu-layers N]` | hardware experiment | Default: compare Qwen3.5 4B at the same prompt, 32K context, and batch in CPU/RAM only, 20 layers on one 1060, fully on one 1060, and fully on the 3090. Optional model/context flags support targeted smokes. With `--only-mode 3090_full --gpu-layers N`, use a recorded partial 3090 placement for a larger model; `--visible-gpus 0,1,2,3 --tensor-split <split>` selects a comparable full-GPU leg. These explicit placements disable llama auto-fit and record host available memory/swap before and after load. `--load-timeout` extends readiness wait. Direct llama-server runs are experimental and do not change published profiles; timings, logs, and terminal receipt are saved. Acquire a manager lease before starting. |
| `run_strata_qwen36_probe.py --output DIR [--expert-vram GiB]` | hardware experiment | Launch the verified Qwen3.6 XL GGUF in Strata on leased GPU 0, send two fixed requests, sample GPU/host memory and host-wide NVMe counters, save engine logs and terminal receipt, then stop Strata. |
| `run_strata_qwen36_sweep.py --output DIR` | hardware experiment | Sequential Qwen3.6 expert-VRAM budgets 16, 8 and 0 GiB, with checkpoints and memory-pressure stop gates. Start through `rigctl run-start` after acquiring a GPU 0 lease. |
| `download_strata_qwen38_q2_0.py` | hardware experiment | GPU-free, resumable download of the pinned Qwen3.8 Flash-Next Q2_0 GGUF shards to rig NVMe; verifies sizes and SHA-256, writes a durable terminal receipt. Start through `rigctl run-start`; see `STRATA_MEMORY_TEST_PLAN.md`. |
| `run_strata_qwen38_probe.py --output DIR [--resident-budget-gib GiB]` | hardware experiment | After the Qwen3.8 Q2_0 download passes, launch Strata on leased GPU 0 with default or bounded RAM-resident experts, capture request timings, GPU/host memory, engine process I/O and host-wide NVMe counters, then stop the engine. |
| `run_strata_qwen38_sweep.py --output DIR` | hardware experiment | Sequential Qwen3.8 resident expert RAM budgets of 12, 8, 4, and 0.1 GiB, each through the probe and each stopped before the next. A literal zero was rejected in the 2026-11-03 receipt, so 0.1 GiB is the near-mapped case for repeats. Use one GPU 0 manager lease and review the checkpoint/terminal receipts. |
| `run_strata_qwen38_placement.py --output DIR [--data-dir DIR] [--context N] [--resident-budget-gib GiB] [--depth-fractions 0.1,0.9] [--evict-expert-cache]` | hardware experiment | Compare Qwen3.8 Strata GPU/RAM/file placement and long-context recall. A prepared `--data-dir` can put its expert pack on SATA SSD; GGUF source remains at the pinned NVMe path. Targeted cache eviction is available for cold-read comparisons. Captures physical SATA and NVMe reads, process I/O, memory, responses, logs and terminal receipt. Acquire a manager GPU lease first. |
| `run_qwen38_allcard_llama.py --output DIR --model GGUF --only-mode four_gpus\|five_gpus\|all_gpus [--ctx N] [--kv-type q8_0] [--depth-fractions 0.1,0.9] [--resident-ngram --memory-limit-gib N]` | hardware experiment | Run the same Qwen3.8 GGUF across 3090 plus three, four or five 1060s, recording layer placement, GPU and host memory, timings and optional depth probes. `--resident-ngram` disables lazy lookup reads, puts the lookup in a CPU buffer, and requires a no-swap Docker memory cap; an OOM or guard kill is recorded as a failed fit. Each mode gets its own managed run and terminal receipt. |
| `probe_host_ram_budget.py --output DIR [--target-gb-decimal 26] [--min-available-gib 4]` | hardware experiment | GPU-free, managed test of resident host RAM headroom. Touches private anonymous pages in 256 MiB steps, records `MemAvailable` and swap, and uses a conservative 4 GiB headroom gate. The measured 26 GB decimal planning limit is in `RIG_PERFORMANCE.md`. |
| `rig_limit_test.py check\|run --output DIR [--scan small\|deep\|off] [--gpus all] [--storage-dir DIR]` | hardware survey | Reuses `rig observe`, CUDA links, guarded RAM and bounded direct-I/O storage; the default small synthetic work scan adds model-free weights, experts, KV and lookup. Saves per-stage receipts and `START_HERE.md`. See [RIG_LIMIT_TEST.md](../../RIG_LIMIT_TEST.md) and [SYNTHETIC_WORK_SCAN.md](../../SYNTHETIC_WORK_SCAN.md). |
| `run_synthetic_work_probe.py --preset small\|deep --gpus IDS --output DIR` | portable work probe | Standalone measurement core for a caller that already owns the GPU lease; builds `synthetic_work_probe.cu` on source change. The integrated rig survey is the normal entry point. |
| [task_status.py](TASK_STATUS.md) | optional client status | Return IDs, state and counts for a managed campaign. A durable client watch lets the launching turn end immediately. |
| `wait_for_campaign_completion.py <history>/<campaign>/<run>/status.json` | campaign completion | Waits for the managed campaign's atomic terminal status using Linux inotify, with a 30-minute filesystem fallback. Prints a `CAMPAIGN_COMPLETION_ALERT` JSON receipt and exits 0 only when every block completed; no model or GPU polling. Keep one active tool cell waiting on this command to deliver the alert to the agent. |
| [task_status.py](TASK_STATUS.md) | optional client status | Return IDs, state and counts for a managed campaign. A durable client watch lets the launching turn end immediately. |
| `wait_for_campaign_completion.py --kind terminal <run-dir>/terminal.json` | experiment completion | Uses the same event-driven 30-minute-fallback wait for a benchmark runner's atomic `terminal.json`; emits `BENCHMARK_TERMINAL_ALERT` and exits nonzero on failure. |
| `capacity_run.py <model> --gate8 --ctx N --gpus .. --fractions 0.1,0.9 --allow-eos` | 8 | Enforce fixed-context 10%/90% final-answer recall and cleanup; writes an actionable `gate8_diagnosis`, blocks promotion on failures, and unloads. Without `--gate8`, it remains an observational capacity/placement tool. Start it with `rigctl run-start` |
| `resolve_model.py <model>` | - | Registry settings as shell assignments; explicit `--runtime-path` asks Orchestration for a host-resolved path |
| `probe_template.py <samples.jsonl>` | 6 | Shows how the loaded model's chat template ends the prompt and what it generates first (thinking-control diagnosis) |

Notes:
- Thinking runs must pass `--gen-kwargs "max_gen_toks=<N>,until=</s>"`: task stop sequences also fire
  inside thinking text and return empty answers.
- `p45.sh` removes every running runtime container before each load; do not run it while another
  benchmark is using the rig.

## Live GPU inventory after the 1070 swap (2026-11-12)

Generic benchmark admission now scans `nvidia-smi` at run time through `hardware_inventory.py`: GPU IDs, UUIDs, names, VRAM, use and power. The sequence runner validates requested IDs against that scan; `run_model_context_bounds.py` accepts any discovered nonnegative GPU ID. Power checks use the rig's model-based `hw_power.py` plan, so a 1070 keeps its own default cap. Direct Docker placement must use UUID device selection and confirm VRAM movement; host `nvidia-smi` indexes are not safe as `CUDA_VISIBLE_DEVICES` ordinals. `run_ram_offload_comparison.py` performs both checks and can retain the last successful container with `--keep-loaded`. The all-card Qwen3.8 helper now scans the available card set and uses UUID Docker selection too.

Historical campaign manifests and named model recipes may intentionally pin specific GPU groups and tensor layouts. Those are experiment definitions, not a claim that every worker is a 1060 or that the rig always has six cards. Review their groups when hardware changes. The manager's general placement path uses observed VRAM; the shared-chat worker path now discovers any free card with at least 6,000 MiB instead of iterating fixed IDs.

## Installed Orchestration inspection client

Implemented 2026-11-24. `orchestration_client.py` consumes the public
[inspection CLI](https://github.com/bigbertharig/llm_orchestration/blob/main/docs/CLI_INSPECTION.md).
`hardware_inventory.check_planned_power` invokes `rig inspect power`; it no longer runs
another checkout's `hw_power.py`. Missing telemetry, unknown versions, wrong identities,
incomplete GPU coverage and nonzero exits fail the benchmark preflight. No repair or
unleased fallback is attempted. GPU inventory sampling remains Benchmarking telemetry;
Orchestration supplies the authoritative power-plan comparison.

The default command is `["rig"]`. `BENCHMARK_ORCHESTRATION_COMMAND` accepts a nonempty JSON
argv array for an installed local executable/wrapper, for example `["/opt/rig/bin/rig"]`.
It is invoked without a shell with a 20-second deadline. A custom remote wrapper must own
SSH argument quoting/authentication and preserve the response/exit contract. Do not supply
credentials in the command or rely on a sibling source-tree path as an installation contract.

`resolve_model.py MODEL` uses the Benchmarking registry path and requires no runtime service.
`resolve_model.py MODEL --runtime-path` explicitly resolves that path on the configured
runtime. It no longer discovers a shared-tree `agents/config.json` or imports `brain_core`.
The managed `prompt_ab.sh` caller selects runtime resolution and propagates failure before
shell assignments are evaluated. Other managed launchers still have separate portability
work; this change does not claim all integration scripts are standalone.

The registered `capacity` and `test_infrastructure` suites passed 32 tests. A real
producer/consumer roundtrip verified existing and missing paths with separate environments.
Update the runtime CLI before deploying these consumer helpers on a host; an older CLI
fails explicitly rather than falling back to private script paths.


## Managed model placement

Use managed_model.py fit MODEL [--ctx N] [--gpu-ids ID,ID] to preview
Orchestration's placement, load to obtain a ready profile and port, and
unload PROFILE_ID after the endpoint test. Card IDs are optional: omit
them for normal automatic placement. For a card experiment, use IDs from
Orchestration's inventory. Benchmarking records the selected card IDs and
measures the endpoint; Orchestration owns admission, backend, power policy,
leases, and launch.

Set BENCHMARK_ORCHESTRATION_CONTROL_COMMAND to a JSON argv array for the
authenticated rig-control executable, or use the default ["rig-control"].
The control command obtains its token from its existing environment.
