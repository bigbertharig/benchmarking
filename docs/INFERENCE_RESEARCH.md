# Inference optimization and cooperative compute

**Owner** `benchmarking`. Historical evidence paths below are relative to `~/benchmarking/results/local/20261213/` on the Pi. For new runs use a new dated folder under `~/benchmarking/results/local/` after verifying the external drive is mounted.

## Project 5 ? Current experiment queue

The [dual-worker replay](../results/runtime_experiments/dual_workers_20261213/README.md)
compared 27B with Qwen4 35B and checked 4B with 7B. Prefer the faster
eligible deployment until observed queue and service time justify overflow.
The cache-specific route reduced median time by 13% on changed prompts
with the same score as 27B alone. Its accuracy improvement on familiar
questions did not transfer. Treat this as a benchmark hypothesis.

1. Repeat the [warm worker comparison](../results/runtime_experiments/worker_routing_20261213/README.md)
   with unique inputs and alternating order. Compare verified completions
   per minute including failed calls, retries and supervisor effort.
2. Extend the [format trial](../results/runtime_experiments/worker_contract_20261213/README.md)
   to new repository tasks. Require isolated behavioral checks on patches.
   Do not promote an endpoint from syntax scores alone.
3. On a second inventory repeat 32K and 64K controls, thermal checks and
   pressure tests. Keep the fixed 50K regression separate. Verify actual
   draft activation before attributing any speculative decoding gain.
4. Extend the [CPU placement and clock comparisons](../results/runtime_experiments/cpu_decode_20261213/README.md).
   Alternate run order, record frequency residency, use several held-out prompts
   and add a single-host CPU control when available.

The [project map](EXPERIMENT_WORKSPACE.md#five-active-projects) links the
other owners. Older overnight results below are historical evidence.
Defer further parked-chat campaigns.

Benchmarking owns experiment design, recipes, quality and promotion evidence. Orchestration verifies placement, memory, claims, guard and recovery. Use the current Benchmarking REPEATABLE_RIG_EXPERIMENTS.md and TIER_DIAGNOSTICS_AND_TEST_SERIES.md. Reuse chat_sequence, paired_replay, service_replay, component_probe, transfer_probe and depth_replay.

## What the overnight campaign answered

Status by case (`project/results/chat-pool/night/experiment-register.csv`) lists the pilot and all scheduled names, inputs, prerequisites and receipts. Per-model timings (`project/results/chat-pool/night/pi/comparison.csv`) repeat whole-case energy on multiple rows. Sum energy only once per receipt. Controlled prompts establish short token parity. They do not establish long-context recall, production latency or general rankings.

- **Large pair.** cuda4 passed Qwen27 on GPU 0 with Qwen4 on 2/3/4/5, leaving GPU 1 for shared chat. At 2,048 prefilled tokens the shared 1060 delivered 1.02/1.18 tokens/s. cuda5-serial on one Vega delivered 0.45/0.57. Weight layouts and attach concurrency differ. Repeat with one change at a time. Check CPU-mapped tensors too.
- **Mixed weights.** mixed14 placed Coder 14B on the 1070 and two Vegas. Compare coder-control on three NVIDIA cards and split-vk, hybrid-pair and balanced for Qwen4. At 4,096 tokens mixed14 shared decode reached 1.18 for Qwen27 and 4.54 for Coder. Keep per-user and aggregate measures separate.
- **Flash request.** At 2,048, Qwen27 spare decode was 1.19 on and 1.18 off. Qwen4 was 1.56 and 1.28. Trace actual kernels and repeat before drawing a conclusion. Flash attention and speculative drafting are independent controls.
- **State placement.** Paired host (`campaigns/20261213-paired/README.md`), default GPU resume (`campaigns/20261213-resume/README.md`) and active chat tests (`campaigns/20261213-busy/README.md`) passed. The next gate is independent client traffic.
- **74B recovery.** Original failure (`project/results/chat-pool/night/gpu/heavy/a.log`) requested 6,526.07 MiB on 6,144 MiB CUDA4. The Bolt retry (`campaigns/20261213-bolt/README.md`) passed through 2,048 tokens using 54/17/8/5/5 layers on CUDA 0/2/1/3/4. Compare RAM parking with the slow spare before promotion.
- **Unstarted at cutoff.** Resume q4-fast, q27-faon, park, dual-vega and q27-ram at 4,096. Then q27-faon, park and q27-ram at 8,192. Finally ram-d16384 and ram-d32768 use the small model. Confirm real history depth, memory fit and output room before advancing. Reuse the queue configurations with fresh identifiers and preserve original results.

## December 13 recovery and placement follow-up

[Tracks A and B](../results/runtime_experiments/gpu_ab_20261213/README.md)
cover 97 native paths and 48 HTTP arrivals. The post-stop token difference
reproduced on all three original Llama peer paths, including one without
a second save. Keep strict 32K peer parity on hold. At 64K the local
checkpoint preserved the sequence, but the answer ended early. Across the
sampled costs, short turns favored RAM, longer ones favored the peer and
the 16-token decision depended on parking. Extra arrivals on single-slot
servers mostly added queue latency. Repeat on the [next rig](NEW_GPU_RIG.md)
before changing defaults. Test actual long answers, interrupted processes,
intermediate turn lengths and multi-slot admission next.

## Context workload ladder

Select by task lifetime as well as size. These are proposed test envelopes,
not observed usage percentiles or runtime defaults. The same model can serve
either role. A large document can need a long window for a single short task.

- **Spawned workers.** Start a fresh task, supply only task-specific material,
  return a checked result, then release its slot and KV state. Keep reusable
  weights warm when appropriate. Use 1, 2 and 4 simultaneous arrivals against
  the same task set. Compare cold and warm readiness, queue delay, time to
  first useful output, completed correct tasks per minute, peak memory and
  release on completion, cancellation and failure. Reject cross-task leakage.
  Include bounded tool loops. Do not require a saved worker checkpoint.
- **Main conversations.** Start substantial local conversations and repository
  agents at 64K per chat. Keep 32K as a matched control. Check answer quality
  and actual input usage before increasing concurrency.
  Preserve history separately from any inference cache. Compare replay from
  history with checkpoint restore only for a local session likely to resume
  after eviction. Measure save, restore, replay, cache memory and correctness.
  Cloud conversations cannot establish local GPU cache demand.
- **Paused workers.** Test checkpointing separately for an approval wait,
  long external tool, interrupted task or preemption. Count returns to the same
  worker after eviction. A new task, another local decode step or a main chat
  follow-up does not count. Compare against replay and restart costs before
  adding automatic parking. Keep run and tool journals independent of KV state.

For future workload estimates, aggregate by role, local versus cloud backend,
task identity and outcome. Count pauses, evictions, resumes after eviction
and delay buckets. Do not collect prompt bodies. Until those data exist,
report the worker reuse rate as unknown.


[Optional workload definitions](examples/context_workloads.json) use 1K = 1,024 tokens.
These are planning targets. No job is scheduled. Count every prompt token
after applying the template, including system text, history and tool messages.
Reserve the remaining space for all generated tokens, including reasoning.

| Total window | Formatted prompt | Output cap | Use |
|---|---:|---:|---|
| 4K | 3,840 | 256 | Short spawned worker |
| 8K | 7,680 | 512 | Worker with tools or longer input |
| 16K | 15,360 | 1,024 | Quick screen |
| 32K | 30,720 | 2,048 | Routine |
| 64K | 62,464 | 3,072 | Routine long answer |
| 128K | 126,976 | 4,096 | Extended qualification |
| 256K | 257,024 | 5,120 | Capacity test only |

For the routine depth comparison, reuse the 32K run and add a 64K control
with 63,488 prompt tokens and the same 2,048 output cap. Keep the task,
model, placement, runtime configuration and cache policy fixed. If feasible,
keep the same allocated slot size across both inputs. Compare time to first
content and decode speeds over equal-length generated prefixes. Report early
stops, generated length and answer quality separately. Never force ordinary
answers past their stop token to hit the cap. Keep a short-answer workload
for long prompts too. Short diagnostic slices remain useful for timing
state transfers but cannot establish sustained generation performance.

Check the model's supported context and actual per-request slot capacity
before admission. Skip unsupported cases. Reserve any additional backend
overhead explicitly and record adjusted counts. Reject silent truncation or
context shifting. Report exact input depths separately when replaying older
experiments. A 65,536-token input plus 3,072 output needs at least 68,608
positions. The previous 50,000 + 3,000 workload remains a separate baseline.

### Which tests to migrate

| Reused test | Decision |
|---|---|
| New placement comparisons, tier replay, shared KV capacity | Select a named ladder profile where the question is input depth or generation length. Keep the matched 2K output control across 32K and 64K. |
| [Executable agent tasks](../docker/bench-agent/README.md#short-worker-diagnostics) | Opt in to worker-4k and worker-8k. Keep original prompts and separate any clarified assignments. Test two independent lanes before queueing more workers. |
| Onboarding and diagnostics | Keep short readiness, tool protocol and thermal checks cheap. Use the ladder for optional depth qualification. Record actual slot size and skip unsupported points. |
| Fractional retrieval in `capacity_run.py` | Keep 10/25/50/75/90 percent and 160 decode tokens. This measures retrieval relative to supported capacity. |
| Fixed 50K + 3K, transfer timings, 96-token child canary and published suites | Preserve exact settings, scores and historical labels. Add a separately named comparison if the question changes. |

The [first supervised worker trial](../results/runtime_experiments/worker_tasks_20261213/README.md)
found that precise assignments helped at a fixed cap. Both deployments missed
the full status audit. Keep aggregation deterministic and verify each answer.

The [routing trial](../results/runtime_experiments/worker_routing_20261213/README.md)
tested four deployments, eight live slots on one 27B load and three live
cloud-parent Gateway calls. Repeated warm bursts were 1.97x faster with
eight clients than with one. Confirm on distinct requests before promotion.
Prefer supervised local edits with checks and deterministic log processing.

For short tool-free delegation, [the response format comparison](../results/runtime_experiments/worker_contract_20261213/README.md)
supports explicit JSON object or Python expression requests. Check field
types, variable names and semantics independently even when parsing succeeds.

Defer further parked-chat work. Prioritize bounded local assignments supervised
by a cloud parent. Keep the parent responsible for decomposition, checking the
returned evidence, retry decisions and the final merge. Restrict workers to
their own inputs and the least tool access required. Distinguish direct
benchmark requests from admitted Gateway children and record queue time
separately from execution before enabling automatic scheduling.

## 50K input and 3K generation

The [long report trial](../results/runtime_experiments/long50_20261213/README.md)
completed on the two admitted Qwen deployments. A separate Llama 3.2 3B
replay compared the same 50K checkpoint on the weight GPU, a spare GPU
and host RAM. Only the host replay matched the weight GPU across all
3,000 token IDs. The peer diverged during visible output at token 203.
Keep peer migration out of strict-parity routing. Compare logits at a
fixed prefix and repeat across devices before attributing a cause.
The earlier 4-48 token results describe short turns only.

## Optimization register

| ID | Status and next controlled test | Decision |
|---|---|---|
| OPT-00 | Partial. Private patch restored into a temporary index with an exact tree match. Verify an independent build, pin engine, model, inventory, actual device UUID order, fallback and recovery. | A clean independent replay reproduces placement and output. |
| OPT-01 | Open. Repeat November fixed-50K Strata and llama.cpp controls, draft disabled/enabled. Inspect accepted/proposed tokens, actual draft path, expert slots, NVMe reads and time per phase. Vary one draft setting at a time. | Promote only a repeatable full-turn gain at matched quality. The recorded Strata control rejected this Qwen4 artifact. Verify compatibility first. |
| OPT-02 | Deferred to an attended physical recovery window. Isolate the 3090 Ti GPU Unlock question from driver changes. Compare stock/candidate/stock with compute, numerical, LLM and SDXL qualification. | Require reversible recovery, stability, temperature and correctness. Keep out of overnight batches. |
| OPT-03 | Native sharing demonstrated. Profile 1060/1070 by UUID, attention, dequantization, CPU/API wait, transfers and prefill versus decode. | Attribute time by phase. Existing PCIe samples (`project/results/chat-pool/night/pi/pcie.csv`) cover only later steps. Correlation alone cannot explain slow decode. |
| OPT-04 | Open. Compare fixed expert cache with shrink/grow under a second chat or vision allocation. Add revocable cold-peer replicas only when supported. | Verify physical release, hit rate, transfer stalls, refill, failure recovery and unchanged quality. |
| OPT-05 | Partial. [Two-model tier replay](../results/runtime_experiments/gpu_replay_20261213/README.md) passed 48 windows through 32K. [Matched saves](../results/runtime_experiments/gpu_replay_20261213/repark/README.md) favored RAM for 16-token turns followed by parking at 4K and 16K. Isolate the 32K post-stop Llama divergence before promotion. Match streamed and nonstreamed RAM KV at genuinely occupied 32K+, multiple conversations, parked state and active preemption. | Check recall, memory attribution, resume latency and recomputation against the earlier Strata RAM study. |
| OPT-06 | Partial. [Independent GPU groups](../results/runtime_experiments/gpu_overlap_20261213/README.md) saved 24.98% median time for two matched 4K requests. See the [streaming replay](../results/runtime_experiments/gpu_replay_20261213/README.md) for 42.7% lower median pair time with matched token counts and mixed instruction compliance. Trace kernels and batching, solo versus interleaved prefill, draft on/off, suffix drafting, compression and FITQ. Review TensorFold, Strata RDNA2 and ExLlamaV3 independently. | Test supported hardware and formats only. Report numerical tolerance, mixed-path quality, energy and latency distributions. |
| OPT-07 | Partial. The CPU ring, GGUF fit probe and mixed tensor and layer pipeline have separate runners. Compare whole-expert placement, within-expert row shards, streamed hot/cold caches and a cooperative CPU ring. | Keep GPU shards, CPU collectives and full-model evidence separate. |

Basalt is a design reference. Distinguish a single instance, peer expert work, contiguous layer splits and routed replicas. Its reviewed tensor mode was unimplemented. Separate logical context capacity from resident state and scratch. Price prefill, decode and transfer independently. Any new runtime qualification starts with a pinned compatible device, dry plan, single-device control, observed placement and cleanup.

## Cooperative CPU inference

[Q4, Q8 and NEON comparison](../results/runtime_experiments/cpu_q4_wire_20261214/README.md) · Four-bit activation transfers cut another 47% of Q8 traffic. With pooled threads the Q4 and Q8 medians were 1.445 and 1.453 tok/s on 4B, and 0.489 and 0.551 on 8B with repeated cooling pauses. Q8 matched more FP32 predictions. Keep FP32 as the reference.

[Compression results](../results/runtime_experiments/cpu_compression_20261214/README.md) · At 648 MHz with four workers, 4B rose from 1.117 to 1.441 tok/s with Q8 and thread reuse. Q8 changed predictions. The FP32 baseline led the 8B run with repeated cooling pauses.

The [ring](../tools/opt07/ring/README.md) links Carillon mesh-engine at
9f838724. The [fit probe](../tools/opt07/fit/README.md) measures residency
only. The [layer pipeline](../tools/opt07/pipeline/README.md) now supports
multi-turn chat with separate decode tuning. Use actual frequency residency
and the fitted speed CSV for clock studies. The gates below are evaluation
criteria. Working prototypes alone do not establish comparative wins.

OPT-07 is a separate research track. [Decode rankings](../results/runtime_experiments/cpu_decode_20261213/README.md) show a benefit over sequential CPU stages on the same boards. Four-way 4B reached 1.187 tok/s versus 0.299 sequential. Seven-board 14B reached 0.219 tok/s in groups of one, four and two. With 15 and 16 excluded, three pairs reached 0.206 tok/s and passed a two-turn check. Token choices can change with placement. The single-host comparison and MoE gates remain open. Reserve the whole pod exclusively and keep independent CPU jobs (`llm-gateway/docs/CPU_FLEET.md`) off those boards during trials. Gateway would route a complete request to one endpoint. Benchmarking owns comparisons.

| Gate | Evidence needed to proceed |
|---|---|
| 0. Inventory | Pin model license, ARM toolchain, runtime, topology, usable RAM and rollback procedure. Set latency and numerical error budgets before testing. |
| 1. One board | Compare a synthetic mixture-of-experts layer with a scalar reference. Check NEON kernels against explicit tolerances and measure peak resident memory. |
| 2. Network | Measure correct reductions on 2/4/8 boards within and across switches. Test widths 1024 and 2048, prefill and decode, FP32, FP16 and 4-bit transport. Record codec error, jitter, slowest peer and p50/p95/p99 latency. Stop if the per-layer budget fails. |
| 3. Real expert | Compare a whole expert with row shards using matched inputs and precision. Include communication and synchronization. |
| 4. Fit | Evaluate a small candidate such as OLMoE. Carillon 35B exceeds one board's 2 GB. Budget split or replicated embeddings, weights, KV, scratch and OS per board. Check head geometry and quantization block alignment. Convert on a larger host. |
| 5. Full model | Match context, quantization and draft settings. Compare logits, quality, time to first token, prefill, decode and energy against a reference. |
| 6. Scale | Compare two pods at 16 boards with a single CPU-only llama.cpp server and the opportunity cost of independent jobs. Record total cost and power. |
| 7. Integration | Require exclusive leases, a private endpoint, cancellation, peer-loss recovery and duplicate prevention before exposing an appliance through Gateway. |

Report synthetic, collective, expert and full-model measurements separately. Retain failed gates and stop before larger trials when correctness, memory or latency fails.

Compare Carillon and m10dis geometry, BigMoeOnEdge streaming and ordinary whole-expert placement separately. Record replicated KV groups, conversion peaks, transient copies, prefill/decode synchronization, cold and warm runs, authenticated routing and explicit state replay after node loss.

## Measurement contract

Use matched A/B/A repeats with fixture hashes, explicit drift tolerance, fresh prose and repetitive code. Record driver, build and model pins, physical topology, power and clocks, flags, quantization, context capacity and occupied depth, concurrency, memory by domain, disk/network traffic, warm state, load, time to first token, prefill, decode, total turn, quality, energy and cleanup. Missing counters are unknown. The archived original 32 GB rig guideline was at most 26 GB decimal new host allocation, at least 4 GiB available and no material swap growth. Recheck before scaling. The overnight emergency monitor used a lower threshold and does not certify this admission policy.

Research audit and historical baselines (`project/sources/09_HARDWARE_AND_INFERENCE_OPTIMIZATION_RESEARCH.md`) / CPU appliance (`project/sources/08_COOPERATIVE_CPU_INFERENCE_RESEARCH.md`) / Basalt (`project/sources/10_BASALT_ARCHITECTURE_LESSONS.md`) / External leads (`project/sources/07_EXTERNAL_PROJECT_REFERENCES.md`).

## Bolt handoff

The controller receipt (`campaigns/20261213-bolt/terminal.json`) confirms all four depths passed and both services returned ready.

## Hardware portability

Five-layout screen (`campaigns/20261213-portability/README.md`) passed on CUDA and mixed Vulkan placements. Six parked sessions per model, identical short workloads and three scheduling repeats per policy. Test another host and independent, longer requests before promotion.

## Follow-up on December 13

HTTP and depth results (`campaigns/20261213-depth/README.md`) and live rig discovery (`campaigns/20261213-discovery/README.md`). Both small models passed exact retrieval and two checkpoint cycles through 32K. The historical overnight queue still describes different offload configurations. Extend to unrelated document prompts and large models.

### Mixed accelerators and selective worker dispatch

[Placement trials and matched queue replay](../results/runtime_experiments/mixed_workers_20261213/README.md)
cover NVIDIA plus AMD with and without CPU layers on three models. Host
layers cost throughput in every timed pair. Separately, all 208 scored
synthetic review requests passed. The adaptive queue gave Qwen4 one of
eight jobs per batch. It helped batch completion in two matched mixes,
with a tie in the third. Short-first 27B had the lowest median of mean
job completion times in those mixes. On a seeded planner repair, JSON
mode fixed formatting but missed a zero divisor once. Keep routing
experimental until held-out tasks verify correctness and retry costs.

## December 14 analyzer review

[Eight repository claims](../results/runtime_experiments/worker_reviews_20261214/README.md)
showed a shared false verdict even with matching citations. Reading the
literal in code resolved it. On the remaining seven claims, adaptive
dispatch reduced median batch time from 9.81 to 8.73 seconds, with one
wrong citation across four repetitions. The 27B queue had perfect
citations on that subset. Keep deterministic checks first and retain
27B as the baseline. Test selective second opinions on unresolved claims
with measured correction costs before changing service defaults.
