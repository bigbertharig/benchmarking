# Placement and memory-pool research

Benchmarking records placement measurements and publishes reviewed evidence.
Orchestration owns live fit, admission and executable placement. The rig is a
false unified memory pool: weights, experts, lookup tables, KV state, workspace,
RAM and storage have different access costs even when their capacities can be
combined.

The existing branch is sufficient for current scheduling and onboarding work.
New placement matrices are paused until a model, runtime, hardware change or
Orchestration decision requires another measurement.

## Start here

| Question | Canonical source |
|---|---|
| Architecture, model/chat separation and the false pool | [Model loading and chat placement](MODEL_LOADING_AND_CHAT_PLACEMENT.md) |
| Card topology, buses, measured splits and tier performance | [Rig performance](RIG_PERFORMANCE.md) |
| What a placement result can qualify | [Phase 9C qualification](MODEL_QUALIFICATION.md#what-each-test-unlocks) |
| Repeatable experiment contract | [Repeatable rig experiments](REPEATABLE_RIG_EXPERIMENTS.md) |
| Strata GPU/RAM/storage work | [Strata memory tests](STRATA_MEMORY_TEST_PLAN.md) and [runner guide](STRATA_RUNNER_GUIDE.md) |
| Expert tensors and PLE work | [Expert sharding research](EXPERT_TENSOR_SHARDING_RESEARCH.md) and [placement plan](EXPERT_TENSOR_PLACEMENT_TEST_PLAN.md) |
| Production handoff | [Model-library contract](MODEL_LIBRARY_CONTRACT.md) |

The long design document keeps the full experimental narrative. This index
organizes the receipts without replacing or rewriting them.

## Evidence chronology

| Period | Branch | Primary evidence |
|---|---|---|
| October 25–27 | Card/link baselines, fit calibration, context bounds and early split loads | [Rig performance](RIG_PERFORMANCE.md), [context campaign](reports/CONTEXT_CAPACITY_CAMPAIGN_2026-10-26.md) |
| November 3–7 | GPU/RAM/NVMe tiers, routed experts, KV residence and per-chat caches | [Strata memory tests](STRATA_MEMORY_TEST_PLAN.md), [KV/expert chat](results/runtime_experiments/kv_expert_chat_20261107/README.md), [KV matched placement](results/runtime_experiments/kv_matched_placement_20261107/README.md) |
| November 8–13 | Independent chats, preparation and handoff paths, dense/MoE splits and PCIe traces | [27B split trace](results/runtime_experiments/qwen27_split_trace_20261113/README.md), [GPU bottleneck study](results/runtime_experiments/gpu_bottleneck_study_20261112/README.md), [Qwen 35B three-chat run](results/runtime_experiments/qwen35_threechat_20261113/README.md) |
| November 18 | Shared-weight context stacking and saturation | [Qwen 35B context stacking](results/runtime_experiments/qwen35_q4_context_stacking_20261118/README.md), [Nemotron context sweep](results/runtime_experiments/nemotron_f16_context_sweep_20261118/README.md) |
| December 6–12 | Independent allocation, hardware identity and the false-pool production design | [Placement and chat-control review](reports/PLACEMENT_AND_CHAT_CONTROL_2026-12-06_12.md), [independent chat bindings](results/runtime_experiments/independent_chat_bindings_20261210/README.md) |
| December 17 | Managed churn, context tiers, production placement evidence and 64K speed controls | [Context tiers](results/runtime_experiments/context_tiers_20261217/README.md), [resident churn](results/runtime_experiments/resident_churn_20261217/README.md), [interactive placement](results/runtime_experiments/interactive_placement_20261217/README.md), [64K controls](results/runtime_experiments/speed64_20261217/README.md), [placement points](results/runtime_experiments/curve_check_20261217/README.md) |

## Findings carried into production

- Aggregate free memory does not determine a useful placement. Device speed,
  link topology, tensor access frequency and per-device buffers affect fit and
  throughput.
- Model weights and chat state are separate allocations. One resident model can
  serve independent chats when the runtime and admission profile explicitly
  support them.
- Context capacity, occupied depth and concurrent generation are separate
  measurements.
- The 3090 Ti is the preferred compute and hot-weight tier. Slower cards recover
  capacity at a measured latency cost; RAM and storage are distinct tiers.
- Exact reviewed measurements take precedence over advisory curves. Curves are
  useful for planning and require live fit before execution.
- A failed placement remains evidence. Incorrect output, incomplete cleanup or
  mismatched identity cannot qualify automatic selection.

## Resume rule

Start another placement experiment only when it resolves a named decision:

1. a new model or quant lacks a feasible Gate 8 recipe;
2. a runtime adds a component-placement capability;
3. hardware or link topology changes;
4. Orchestration needs evidence for a specific automatic choice; or
5. a measured production mismatch invalidates the current estimate.

Use Phase 9C for that result and publish its library update independently.
Ordinary model onboarding, application scoring and chat-capacity qualification
do not require reopening this research branch.
