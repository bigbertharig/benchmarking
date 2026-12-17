# One resource pool with different access costs

Reviewed December 17. This is the evidence index for the December 6–12 work, including experiments originally recorded outside Benchmarking. Dates use the local workday where possible. The original Pi chat timestamps are UTC. Later validation is listed separately.

## Design decision

The rig presents a “false unified memory pool” to callers. Orchestration can choose among compatible GPU memory, host RAM and storage. Each has a separate capacity, latency, transfer path and execution cost. A model can occupy several devices, and several chats can share a model. One resident model is the simplest instance of the same placement problem.

1. Register eligible devices with stable hardware identities, current backend mappings and topology. Visibility grants no allocation.
2. Bind each model once. Record model hash, runtime, quantization, actual tensor order and split, always-used weights, routed experts, lookup tables, compute buffers and shared overhead. Charge the model once per resident instance.
3. Bind each chat independently. Record reserved and occupied depth, attention KV, indexer keys, recurrent state, execution workspace and which device performs attention. Fixed slots already paid for their capacity at load. Attaching a new context requires a fresh reservation across every affected domain.
4. Hold pending allocations through timeouts. Verify instance and allocation identity before releasing anything. Clear a slot for reuse, detach a dynamic context to return its allocation, or unload a model after its consumers have drained. These operations release different resources.

## December 6–12 evidence

| Day | What was measured or changed | Consequence |
|---|---|---|
| 6 | One Qwen3.6 35B XL weight load on the 3090, three concurrent 65,536-token contexts on GPUs 1, 3 and 4. A fourth attached on GPU 5 without reloading. About 60K characters per input, 77–96 s prefill and 34–38 tokens/s per chat. Short source aliases recovered 3/3 citations on one retested slice after 7/9 initially. | Use CPU validation of evidence. Keep message size, generation cap and tokenized context separate. Orchestration cd9966b raised the first two to 1 MiB and 4,096. |
| 7 | The three-claim Qwen4 solo run took 24.343 s. The five-card split 7/11/8/8/7 took 138.274 s alongside Qwen3.8 27B, which took 67.944 s versus 67.916 s solo. Concurrent wall time was 138.462 s. Both produced 3/3 valid JSON. | Split service frees the fastest card at a cost. The comparison dispositions agreed, while individual model judgments varied. Different accompanying workloads prevent attributing the whole difference to PCIe. |
| 8 | Fixed-one, fixed-two and adaptive CPU admission produced the same semantic hash, 18,504 facts from 212 files over 14 shards and one parse error in each. Benchmarking b528db9 promoted Qwen4 for local analysis. | Deterministic preparation can be scheduled separately. Model approval does not qualify a particular chat backend. |
| 9 | Four Qwen4 requests on a resident single 64K slot completed serially in 422.768 s of summed request time, 4/4 valid JSON, zero validation errors. No worker reservations. Reboot test with two resident models left both Vegas idle. A separate Vega load served 7B and unloaded cleanly. | Count simultaneous active slots separately from requests. Ordinary slots stay inside the startup topology. See Orchestration 70fe1d2, 6ec142d, e091d1d, 4989165 and 3fe863d. |
| 10 | [Nine native lifecycle tests](../results/runtime_experiments/independent_chat_bindings_20261210/README.md) kept model placement fixed, advanced two contexts, destroyed the second, then advanced the first. Qwen4 on CUDA0–3 used 160 + 40 + 63.09 MiB for 8K secondary state on a 1060, or 80 + 20 + 63.09 MiB for 4K on Vega. The mixed 1070 plus two Vega weight test used Qwen2.5 Coder 14B. | Reuse the [preserved native patch](../archive/experiments/20261213/Big-Bertha-20261212/3376eb34e.patch) for dynamic placement research. One device per context. These measurements exclude other runtime overhead. |
| 11–12 | The node discussion and [independent binding design](../archive/experiments/20261213/Big-Bertha-20261212/sources/02_DYNAMIC_CHAT_MEMORY_POOL.md) separate registration, model ownership and chat lifetime. Orchestration fb8930b and 69733e4 establish stable accelerator and explicit node identity. | These are design and implementation records. No additional dated live placement matrix was located for those days. |

### Where the receipts live

- Pi shared drive under plans/shoulders/github_analyzer/experiments holds heretic_shared_35b_20261206.json, project_corpus_sweep_20261206.json and model_comparison_20261207, including concurrent_qwen27_g0_qwen4_g1-5/README.md.
- Pi shared drive under analyzer-runs holds 20261208-admission-{fixed1,fixed2,adaptive}/facts.json.receipt.json and 20261209-agent-lifecycle/qwen4-four-claims/summary.json. The December 9 peak and reload count come from the accompanying Pi chat.
- Benchmarking 9705569, f7f1bf7, 97312b0 and 980e11f cover tools and optional-suite methodology. The [settings sweep](IFBENCH_SETTINGS_SWEEP_2026-12-05.md) predates its commit. It measures output quality and limits independently of hardware placement.
- Orchestration docs/RUNTIME_DEVICE_ENVELOPE.md records the reboot and Vega controls. Gateway f70e609 and 60326d7 cover shared-chat reset and summary replay. Native KV restoration requires separate parity checks.

## Evidence on either side of the review window

December 4 Benchmarking d84b771 measured four and eight 16K Qwen4 slots with 1,813 and 579 MiB free respectively. All eight 14,055-token prompts passed in 41.72 seconds. The six-card 1M allocation in b0ac80c passed 110,550-token recall. The 90% depth run stopped. Allocated, occupied and verified depth are separate measurements.

The [December 13 campaign](../results/runtime_experiments/chat_pool_20261213/README.md) tested paired models, RAM, spare GPUs, restored GPU execution, scheduling and failure cases. For the 256-token pair, host execution finished in about 36 s versus 66 s sharing a spare. Smaller models reversed the ranking. At 2,048 tokens the time-sliced restored pair finished in 2.28 s versus 10.60 s with CPU attention. See also the [worker routing controls](../results/runtime_experiments/worker_routing_20261213/README.md).

## How to choose the next placement

Reuse the managed loading sequence for cold, resident and restart cases. Reuse the shared KV capacity probe for compatible attached contexts and the native churn probe for preallocated slots. Compare one resident model before adding another. Hold input hashes, output budget, quality checks, runtime and occupied depth constant. Change one placement at a time. Start with hot dense weights and attention, then route experts and lookup tables, then vary chat state and parking. Record per-device high water marks, RAM headroom, transfers and storage reads.

Reject wrong identity, output, isolation or cleanup. Among passing layouts compare first token and foreground tail latency, queue wait, total job time and throughput at matched concurrency. Include attach, prefill, restore and eviction when incurred. Publish distinct low-latency and capacity choices when the winner depends on demand. Missing or mismatched samples stay unranked. Never promote other models' KV coefficients, bare device ordinals or peak slot counts into scheduling defaults.

[December 17 follow-up](../results/runtime_experiments/native_chat_churn_20261217/README.md) covers Qwen4 slot churn, a failed overlap gate and two repository-reading agents.

[Resident Qwen4 attach and detach](../results/runtime_experiments/resident_churn_20261217/README.md) measures the cost and prediction differences when moving a child context between the weight card and a spare.
