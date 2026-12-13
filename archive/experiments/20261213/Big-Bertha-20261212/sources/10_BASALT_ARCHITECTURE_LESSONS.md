# Basalt — transferable inference architecture lessons

**Date:** 2026-12-12 (Pacific time). **Status:** source/documentation review; design inspiration only. No Basalt installation, hardware execution, or independent reproduction. Companion to [09 — Optimization research](09_HARDWARE_AND_INFERENCE_OPTIMIZATION_RESEARCH.md) and [02 — Dynamic chat memory](02_DYNAMIC_CHAT_MEMORY_POOL.md).

## 1. Source and scope

[Basalt](https://github.com/jesdga95/basalt) is a specialized inference engine descended from Strata. Review snapshot: commit `986919fed406afd71213e02418ae85f9875cac50` (2026-12-13 04:01:54 UTC, December 12 Pacific). Sources below are pinned to that snapshot. The objective is to borrow useful design patterns, not adopt a Blackwell-dependent engine as Big Bertha's core runtime.

**Compatibility correction:** the current [GPU configuration documentation](https://github.com/jesdga95/basalt/blob/986919fed406afd71213e02418ae85f9875cac50/docs/configuration/gpus.md#an-older-peer-card) permits selected Ada (`sm_89`) and Ampere (`sm_86`/`sm_80`) expert peers with optional build flags `PEER_ADA` and `PEER_AMPERE`, off by default. The main card must still be supported Blackwell (`sm_120` in these multi-GPU docs). Older peers are supported only for certain models and operations, not general layer splitting. Flash-Next, GLM-5.3-Flash, DeepSeek and Hy4-flash are named in the older-peer section; do not assume Qwen4 support on an Ampere peer. The architecture contributor document appears behind the configuration document on Ampere support, and the configuration page's opening summary omits sm_80; verify the specific build and model capability rather than treating either list as universal. Our RTX 3090 Ti could be a future expert peer beside a compatible Blackwell main; current 3090 Ti-led, Pascal and Vega configurations remain outside this path. No purchase recommended merely to run Basalt.

## 2. Most useful lesson: separate capacity, residency and execution policy

Basalt supports distinct modes selected explicitly by its caller. Its engine does not automatically select a mode.

| Mode | Actual role | Big Bertha implication |
|---|---|---|
| Single GPU | One complete model instance | Preserve simple fastest-fitting baseline. |
| `peer` | Main card handles the model, peers handle selected experts and/or prompt stages | Separate weight owner, expert compute, prompt stage and state roles. |
| `split` | Contiguous layer placement, local KV and recurrent state | Preserve existing llama.cpp layer split as distinct recipe. |
| `pool` (server) | Independent full-model replicas, request routing | Gateway-level affinity and queue policy; never confuse replicated serving with sharding. |
| `tensor` | Reserved name, refused by every model | Do not claim Basalt implements full tensor parallelism; retain m10dis/Carillon research. |

The same configuration vocabulary is used by server, CLI and benchmarks. `--gpu-plan` performs model/mode validation and outputs JSON without loading weights. Unsupported modes, too many cards, insufficient room and a peer with no useful assignment are explicit refusals. The shared implementation parses devices, normalizes shares, checks capabilities, distributes bytes/experts/stages, and emits before/after load reports. Model adapters declare supported modes and implement the model-specific operations. One mode per run; a mixed split+peer topology is not offered as a general mode.

**Proposed Big Bertha lesson:** extend existing placement contracts with machine-readable role/capability declarations and actual residency records. Keep physical UUID/PCI identity rather than importing Basalt's ordinal semantics. A plan is a candidate, not a reservation or a guarantee of speed. Gateway selects a logical offer; Orchestration alone admits and places it. Benchmarking compares measured recipes. Avoid a second allocator.

Sources: [multi-GPU architecture](https://github.com/jesdga95/basalt/blob/986919fed406afd71213e02418ae85f9875cac50/docs/architecture/multi-gpu.md), [GPU configuration](https://github.com/jesdga95/basalt/blob/986919fed406afd71213e02418ae85f9875cac50/docs/configuration/gpus.md). Code pointers from contributor docs: `include/basalt/model/adapter.hpp`, `src/model/multi_gpu.cpp`, `include/basalt/model/peer_hooks.hpp`, `src/model/split_hooks.cpp`, `include/basalt/core/card_link.hpp`. Code pointers are study targets, not a completed line-by-line source audit.

## 3. Dynamic chat memory: state slots, not fixed context partitions

The [continuous batching design](https://github.com/jesdga95/basalt/blob/986919fed406afd71213e02418ae85f9875cac50/docs/architecture/continuous.md) distinguishes logical slots from physically backed pages. For supported pooled-session models:

- Idle slots have essentially no allocated device-state payload; recurrent state and fixed session regions are mapped on first use and returned at release. Shared scratch belongs to the model, not every chat. Graph/window memory is accounted separately.
- KV cache cells grow in granules as positions are occupied. A full single-conversation context remains possible rather than being permanently divided by maximum concurrency. The configured context, occupied context, fixed session state and committed physical memory are separate quantities.
- Admission checks the whole prompt plus first decode window. Requests wait if the pool cannot back them; idle retained conversations can move to RAM or disk first.
- On supported paths, memory pressure preempts the newest running request by saving cells and running state to RAM; older preempted requests resume before new requests. It preserves state rather than rereading the prompt. This requires RAM headroom and transfer time, not free capacity.
- Pool limitations differ by model and placement. In particular the Qwen3.8-27B layer-split implementation is documented as not using this pool. Do not infer all multi-GPU modes have elastic allocation.

**What transfers:** our independent-chat prototype already separates model ownership and chat contexts. The next step is a resource contract that distinguishes logical reservation from physically committed pages and fixed/variable state. Dynamic allocation should eventually support reuse within a card and across model-server owners, subject to safe admission. Basalt's pool is an engine/model-level mechanism; it does NOT establish that two unrelated model servers share its allocator, or that chat state can migrate between arbitrary devices live. Big Bertha's rig-wide allocation layer remains a separate design and correctness problem.

**Existing evidence:** [nine independent-chat lifecycle tests, Dec 10](https://github.com/bigbertharig/benchmarking/blob/master/results/runtime_experiments/independent_chat_bindings_20261210/README.md); [RAM-backed KV, Nov 8](https://github.com/bigbertharig/benchmarking/blob/master/results/runtime_experiments/model_loading_sequences/strata-q2-ram-kv-stream-20261108/q2_ram_kv_stream_detail/README.md) (42,084 occupied tokens with 32K resident window); fixed native slots in Qwen4 integration. First certify two independent model servers concurrently sharing spare-card capacity with atomic admission and correct release. Page-backed per-chat growth, idle parking and active preemption are later independent gates, not prerequisites for initial two-model success.

## 4. Treat experts as evictable capacity when possible

Basalt's peer policy for Flash-Next and Qwen4 includes cold expert **copies**, not just additional unique weights. After placing experts absent from the main GPU, available peer space can hold copies of the main GPU's colder experts. When growing KV evicts a main-card expert, an existing peer copy can continue to serve it. Copies can themselves yield to needed capacity; when KV shrinks, the main GPU can refill. This provides a useful intermediate tier before a RAM fetch. It is conditional on supported model, peer and host budget. Basalt documents `peer-exclusive` as avoiding RAM duplication at the expense of this copy strategy.

**Proposed policy distinction:** pinned required weights; authoritative expert backing; revocable expert replicas; committed active chat state; idle/parked chat state; temporary scratch/transfer reserve. An authoritative copy must survive eviction and incomplete transfer. Reserve memory for copy-in-flight and restoration peaks. An eviction must not release an allocation until device work has synchronized and the owning runtime acknowledges it. Coordinate only between safe compute windows. Do not count cache duplicates as unique capacity. No forced eviction of a foreign process's state without an explicit runtime protocol.

Start with the existing Strata 12/16 GiB expert-budget comparison and actual Qwen3.8 fixed-50K fixture. [November 14](https://github.com/bigbertharig/benchmarking/blob/master/results/runtime_experiments/q38_fixed50k_speed_20261114/README.md) found 822.16 → 765.07 seconds request wall time and 350.53 → 323.38 GB NVMe reads when increasing the resident budget, at the cost of lower host headroom. [November 6 mixed-card matched run](https://github.com/bigbertharig/benchmarking/blob/master/results/runtime_experiments/strata_q38_mixed_matched_20261106/README.md) showed more cards and less file tier could still be slower. Test cache-only changes before combining with cross-model allocation. Maintain the established host reserve/lease guards; RAM spilling must be admitted too.

Source: [peer modes and copies](https://github.com/jesdga95/basalt/blob/986919fed406afd71213e02418ae85f9875cac50/docs/configuration/gpus.md#peer-mode), [continuous batching / experts in RAM](https://github.com/jesdga95/basalt/blob/986919fed406afd71213e02418ae85f9875cac50/docs/architecture/continuous.md).

## 5. Price work separately for prefill and decode

Basalt uses different placement logic for layer bytes, hot-expert placement, and prompt stages. A long prompt can pipeline chunks across cards while decode remains on the main card. In supported two-card configurations, prompt-stage tuning moves the split toward the main card when a slower peer holds up the pipeline. Some older peer paths limit the chunk size because their compute loses to Blackwell's native kernels. The docs describe a Flash-Next RTX 5090 + RTX 4080 example where a 512-row NVFP4 case gains 1.36x but larger cases lose (0.85x at 1,000 rows, 0.69x at 2,048); these are upstream reports, not our measurements. Prompt stages may be disabled when other chats decode. Do not apply those thresholds blindly to Pascal links or Vega.

This fits our [Nov 12 GPU bottleneck study](https://github.com/bigbertharig/benchmarking/blob/master/results/runtime_experiments/gpu_bottleneck_study_20261112/README.md): a 1070 improved a single 50K KV-worker decode by ~22%, yet mixed two-worker contention made the main chat slower; host-staged copies were ~0.386 GB/s at 128 MiB. Hardware ranking depends on operation, occupied context and concurrency. Reuse UUID-corrected traces and `run_cuda_link_probe.py`; measure transfer, compute, wait gaps, peak memory and wall time separately. Build per-operation calibrated profiles rather than one static speed score per card. For every phase compare against not using a peer. No automatic claim that parallel prompt stages are valuable on x1 PCIe.

## 6. Keep the shared scheduler generic; make model state explicit

Basalt's [batched decoding contract](https://github.com/jesdga95/basalt/blob/986919fed406afd71213e02418ae85f9875cac50/docs/architecture/batching.md) treats one request's speculative verify window as rows tagged by session/position. Multiple windows share weight execution; each session maintains its own cache, recurrent state, draft context, sampler and logits. A generic scheduler calls model-specific `decode_batch`, `decode_kept` and `draft_batch` hooks. Draft verification and committed-state boundaries are explicit. Window size/graph storage is budgeted; concurrency is not free even if inactive KV pages are not backed.

Its correctness contract checks fresh solo and batched executions in different orders, greedy and seeded sampling, cancellation, restoration and kernel parity. **Important qualification:** batch/placement bitwise identity does not generally hold when an expert switches between CPU and GPU kernels with different rounding. The docs explicitly acknowledge this; compare exact parity only for a fixed numerical path, and use reference logits, quality and recall tolerances for intentionally different arithmetic. Never excuse state leakage as rounding. For our mixed CUDA/Vulkan paths keep state isolation and numerical parity as different checks.

The [serving architecture](https://github.com/jesdga95/basalt/blob/986919fed406afd71213e02418ae85f9875cac50/docs/architecture/serving.md) uses explicit committed prefix boundaries for yielding/restoring prompt work, and reuse of complete unchanged pages with a separately copied mutable tail. It also counts capture peak memory in RAM admission. For our durable chats: version and validate the full state (attention/indexer KV, recurrent/convolution state, sampler/draft state where applicable), not only ordinary K/V. Check exact model/build compatibility and committed extent. Keep restoration from saved state separate from prefix recomputation in receipts. Long-prefill yielding is an optional scheduling research lead, not a proven feature of our runtime.

## 7. Reuse the same philosophy outside one inference engine

- Basalt replica `pool` favors session affinity or a recent longest prefix, but can choose a less busy replica when queue pressure is high. This is inspiration for Gateway's multi-node routing: compare prefix reuse against wait time. Do not move a live session between nodes without an explicit state transfer or reconstructable replay; keep node-loss and affinity semantics visible. Existing CPU/GPU swarm boundaries are unchanged.
- [Platform code boundary](https://github.com/jesdga95/basalt/blob/986919fed406afd71213e02418ae85f9875cac50/docs/architecture/platform-code.md): OS-specific code lives at explicit seams with an automated boundary checker and platform tests. Useful for the one-repo/multiple-implementations approach to Orchestration. Share contracts and conformance fixtures, not assumptions that Linux APIs work on macOS/Android.
- Keep Basalt's telemetry/capability approach: requested and actual placement, pool committed/free bytes, expert hits/copies/evictions, queue/running/preempted counts, draft counters and transfer wait. Never claim a hardware capability from a parsed flag alone. Preserve a separate resource authority for claims and leases.

## 8. Proposed extensions to existing Benchmarking queue

| Existing lane (doc 09) | Add one focused test or review | Evidence required |
|---|---|---|
| OPT-03 independent chat | First two-model sharing lifecycle, then incremental per-chat backing if runtime supports it | Fixed weight residency, per-owner reservation/commit accounting, same and different spare GPUs, release/reuse, no leakage or overbooking |
| OPT-04 elastic expert cache | Compare reserved vs reclaimable cache; add cold-peer replicas only if runtime supports them | Expert eviction correctness, transfer/wait, memory peak and real device release, hit rate and full-turn speed |
| OPT-05 RAM KV | Park and restore one chat, pressure with a second chat, then active preemption as distinct test | State/recall parity, RAM peak, first-token/resume latency, no recompute counted as restoration |
| OPT-06 kernels / batching | Solo vs interleaved windows, draft on/off; profile short and long prefill separately | Fixed-path parity and mixed-path quality gates, per-user and aggregate throughput, tail latency |
| OPT-07 expert sharding | Keep full tensor-shard experiment separate | Basalt `tensor` mode is unimplemented; use m10dis/Carillon as the relevant references |
| Future runtime qualification | Isolated Basalt on explicitly compatible Blackwell hardware; add older peer only with support verified | Pinned source/model/build, valid dry plan, observed placement, matched 1-card/peer/split or pool cases, cleanup |

Use existing `chat_sequence`, `paired_replay`, `service_replay`, `component_probe`, `transfer_probe` and `depth_replay` case classes. No new scheduler required. Start with current runtime capabilities and existing [repeatable experiments](https://github.com/bigbertharig/benchmarking/blob/master/REPEATABLE_RIG_EXPERIMENTS.md), [tier diagnostics](https://github.com/bigbertharig/benchmarking/blob/master/TIER_DIAGNOSTICS_AND_TEST_SERIES.md). Keep high-RAM/CPU cooperative, Apple and Android directions independent of this reference. No new priority overrides or production changes are implied.

**Conclusion:** Basalt validates the usefulness of separating logical sessions, physically resident state, expert copies, shared scratch and compute roles as architectural concepts. Its hardware-specific implementations are not Big Bertha implementations. Borrow explicit contracts, measured per-phase scheduling and reclaimable memory policies; preserve self-contained modular resources and the existing architecture.
