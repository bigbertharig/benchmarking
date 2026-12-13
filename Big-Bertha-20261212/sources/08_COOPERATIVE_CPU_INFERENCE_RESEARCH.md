# Cooperative CPU inference — software-defined CPU capacity

**Date:** 2026-12-12  
**Status:** Research direction agreed in discussion; no new runtime tests, ARM ports or deployments performed.  
**Primary owner:** Benchmarking; experimental runtime owner to be selected after evidence. Gateway integration follows successful standalone validation.  
**Scope:** Existing standardized Orange Pi Prime pods; CPU-heavy servers as controls and additional independent inference nodes.

## Decision and scope

Big Bertha has no final hardware configuration. Native high-capacity machines and software-defined resource pools are complementary. A high-RAM CPU server is the CPU analogue of a unified-memory accelerator box in the sense that it provides a large locally addressable memory domain; a CPU swarm can approximate its capacity only for applications designed to partition their memory and work. It is not a shared physical address space, nor necessarily faster than one server.

Keep normal Linux, macOS and Android Orchestration inference machine-local. Do not revive arbitrary cross-machine layer RPC or couple the phone to the GPU rig. The new exception is a deliberately self-contained cooperative CPU inference appliance, which owns its internal membership, tensor placements, reductions, admission and recovery and exposes a complete model endpoint to Gateway. The appliance may span one or multiple physical pods. Gateway does not participate in per-token collective operations. This is a logical resource boundary, not a claim that a cluster is a single physical machine.

The existing standardized eight-node module remains unchanged: eight Orange Pi Prime boards (Allwinner H5, four Cortex-A53 cores, 2 GB RAM each, gigabit Ethernet), two five-port switches, one AC power plug and two Ethernet uplinks. The available inventory may be hundreds of boards; actual count and condition remain unverified. Do not design a new enclosure or power distribution as a prerequisite.

| Mode | Unit of work | Resource owner |
|---|---|---|
| Independent CPU worker swarm | Individual script or data shard | Gateway fleet scheduler; worker owns local execution |
| High-RAM CPU/GPU server | Whole inference runtime or suitable standalone CPU task | Machine-local Orchestration for inference; Gateway for deterministic fleet jobs |
| Cooperative CPU inference | Whole model request, internally split tensors | Dedicated ring/cluster runtime; Gateway routes complete requests |

Initially use exclusive pod membership between cooperative inference and general worker scheduling; no double counting memory or CPU slots. Measure any future coexistence separately. Native high-RAM servers can join the fleet without being forced into a ring. Mixed hardware within a ring is a later research branch, not required for the first version.

## Upstream research and what it establishes

### Carillon

[Repository](https://github.com/lucapersichini/carillon), MIT, public repository created December 10, 2026. Rust numerical engine. The current Qwen3.6-35B-A3B path partitions attention heads, within-expert neurons and output head rows. Embeddings, norms and routers are normally replicated; optional split embeddings exist. Each node computes its share of every layer and combines partial outputs using authenticated UDP butterfly all-reduce. The model's draft head and optional copying-based speculation amortize communication. This is fundamentally different from assigning consecutive layers to remote llama.cpp RPC workers.

Author-reported results (not reproduced by Big Bertha):

| Test | Result | Condition |
|---|---|---|
| 16-node single chat | 64.1–73.9 tok/s | 16 rented AMD EPYC Zen 4 nodes, 4 vCPU/16 GiB each, emulated 1 Gbit/s; speculative decoding |
| Coding with thinking | 56.6 tok/s | Same class of ring, 20 tasks, 1,024 output tokens each |
| 8 simultaneous users | 18.2 tok/s each | Ring without drafts for this concurrency |
| 4K prompt | 195 tok/s | 16-node ring |
| Single 64-vCPU server | 81.2 decode / 395 prefill tok/s | Same model, official Q4 GGUF, total cores and RAM matched; best settings swept |
| Single server, 8 users | 11.0–15.1 tok/s each | Drafts on/off |
| llama.cpp RPC | 13.9 decode, 50 prefill, 2.4 tok/s/user at eight users | Same rented 16 machines, 15 RPC workers + head; one untuned run |
| 2/4/8-node rings | 22.9 / 37.3 / 48.0 tok/s | Different node RAM/vCPU configurations; not a clean fixed-hardware scaling curve |

The cloud network was rate-limited, not a physical home or office switch; latency and loss characteristics cannot be assumed equivalent. No physical old-PC or ARM performance demonstration was documented. The current ring runs Qwen3.6; the project also reports prior Nemotron Nano and OLMoE work. Qwen4 is planned, not demonstrated in this snapshot. The exact float-reference check and lossy integer/4-bit wire quality checks have different scopes; neither proves universal long-context equivalence. The ring's exact/reference path is not the same as its fastest quantized wire path.

Source: [results](https://github.com/lucapersichini/carillon/blob/main/docs/results.md); [performance index](https://github.com/lucapersichini/carillon/blob/main/docs/benchmarks/performance-index.md), especially PERF-359, 360, 365, 400, 401, 404, 256, 261, 264, 308, 331. [Architecture](https://github.com/lucapersichini/carillon/blob/main/docs/architecture/overview.md).

### Existing Big Bertha research

| Method | Source | Distinction |
|---|---|---|
| Whole-expert placement | Big Bertha llama.cpp overrides | Move complete expert tensors to selected devices; routing can create imbalance |
| Within-expert sharding | [m10dis](https://github.com/crgregersen/m10dis) | Slice intermediate rows of each expert across GPUs; central RTX owns attention/router; specialized PCIe P2P/multicast. Mathematical analogue to Carillon's expert partitioning, different transport and attention ownership |
| Expert streaming and hot/cold cache | [BigMoeOnEdge](https://github.com/Helldez/BigMoeOnEdge), [Strata](https://github.com/Niko1221/Strata) | Select memory/storage tiers; not equivalent to parallel CPU tensor execution |
| Cooperative tensor sharding | Carillon | Every node computes part of attention and every selected expert; collective combines partials |

Big Bertha's published [expert tensor research](https://github.com/bigbertharig/benchmarking/blob/master/EXPERT_TENSOR_SHARDING_RESEARCH.md) reports whole-expert Coder Next 32K decode 27.0 to 60.6 tok/s and Nemotron 32K 19.0 to 42.4 tok/s. End-to-end long request times improved much less (158.3 to 150.3 s; 170.8 to 157.8 s respectively). Real Qwen3.8 Q2_0 single-expert 1-to-5-worker control: 338 to 285 us resident, 3786 to 997 us RAM upload, 7176 to 4263 us direct NVMe. These are expert microbenchmarks, not full-model row-sharding speed. The combined Strata/m10dis full-model path was not established in that research note.

References: [external repository pins](https://github.com/bigbertharig/benchmarking/blob/master/EXTERNAL_REPOS.md), [placement plan](https://github.com/bigbertharig/benchmarking/blob/master/EXPERT_TENSOR_PLACEMENT_TEST_PLAN.md). Earlier Big Bertha research checkouts: BigMoeOnEdge `930b2c9`, m10dis `71c69e3` as of 2026-11-15; preserve pins and check updates independently. Do not copy m10dis's specialized kernel/UVM/page-table modifications to ordinary hardware.

## What needs deeper research

### 1. Real network collective latency, not just link bandwidth

[allreduce.rs](https://github.com/lucapersichini/carillon/blob/main/crates/mesh-engine/src/allreduce.rs) implements recursive doubling, grouped exchanges, and variants for longer messages. Ordinary doubling takes log2(N) exchange stages (8 nodes: 3; 16: 4; 32: 5; 64: 6), rather than a serial N-hop chain. Grouped exchanges use three partners per stage to reduce stage count at the expense of more messages. Larger powers of two are not proof that the full model, converter, geometry or supervisor supports them. Current product ring sizes are 2/4/8/16.

For the 40-layer Qwen3.6 example with roughly two reductions per layer, a plain 16-node butterfly implies about 320 dependent exchange stages per forward pass, before extra operations. At 50 microseconds per stage, a communication-only illustrative floor is 16 ms per pass (not per accepted generated token when drafting). At 200 microseconds it is 64 ms. Real grouped/packed collectives, payload serialization, compute overlap, variance and drafting change this substantially. These numbers illustrate why measured p95/p99 and actual model-shaped reductions matter; they are not predicted Pi performance.

Measure real collective shapes (e.g. hidden width 1024 and 2048, small decode rows and batched prefill), FP32/FP16/4-bit wire, codec CPU cost, RTT, jitter, retransmission/loss and tail latency. Test 2, 4, 8 within one switch group/pod and 16 across pods if feasible. The existing two-switch pod topology has two separate uplinks: inter-group traffic may bottleneck differently from local traffic. Measure the actual fabric and the slowest node. A 10G core may relieve shared uplink contention but does not make a 1G Pi NIC faster or remove collective latency. Do not buy networking hardware before this baseline.

### 2. Per-node memory floor and sharding geometry

Carillon reports node memory of 25.3 GB (2), 19.2 GB (4), 10.3 GB (8), and estimates about 6 GB for 16 (actual 16-node peak not recorded; file size 5.3 GiB). The 35B configuration is not a fit for 2 GB boards. Nominal aggregated physical RAM: 8 boards 16 GB, 16 boards 32 GB, 32 boards 64 GB, 64 boards 128 GB; not allocatable model capacity.

Use actual per-node estimates: sharded weights + replicated weights + KV/recurrent state + working buffers + communication/codec scratch + OS and service reserve. Include load/conversion peak, mmap/page cache behavior, flash/disk needs and transient duplication. Identify head and intermediate-width divisibility, quant block alignment, replicated KV groups and maximum useful shard count. Larger rings may be limited by head geometry and replicated state rather than raw available bytes.

[Bundle converter](https://github.com/lucapersichini/carillon/blob/main/crates/mesh-model/examples/qwen36-ring-bundle.rs) exposes `--split-embedding`; [ring.rs](https://github.com/lucapersichini/carillon/blob/main/crates/mesh-engine/src/qwen36/ring.rs) implements it with an additional exchange. This is a concrete memory-vs-latency control. Do not assume it is default or sufficient to fit. Build bundles on the larger server, not on a 2 GB Pi. Measure whether the older 4/5-bit expert format, integer packing or smaller architecture can lower the per-node floor; generic GGUF Q4 weight size is not Carillon runtime RSS.

### 3. Model-independent principles versus model-specific implementation

[ADR 0097](https://github.com/lucapersichini/carillon/blob/main/docs/adr/0097-low-bit-weights-what-is-tested.md) records OLMoE-1B-7B low-bit research. [ADR 0098](https://github.com/lucapersichini/carillon/blob/main/docs/adr/0098-a-qwen3-moe-model-what-is-built-and-tested.md) records earlier Qwen3-30B-A3B adapter work and why newer hybrid Qwen architectures need a distinct adapter. OLMoE is the first small real-weight candidate (about 7B total, 1B active; ~4–5 GB conventional Q4 weights). Earlier OLMoE paths may not use the current Qwen3.6 tensor ring: verify before reusing, adapt as needed. Tiny synthetic MoE is the first smoke test, not evidence of useful inference. Other MoEs can use the same mathematical approach only with matching router, attention, expert, tokenizer, positional encoding, state and quantization support. Speculation requires compatible draft mechanisms; do not assume OLMoE has the same draft head. Validate against same checkpoint and reference, not merely a coherent answer.

### 4. ARM performance and native high-RAM controls

Cortex-A53 has ARM NEON but not the EPYC Zen 4 AVX2/FMA/VNNI path used in the reported experiments. Portable fallback is not proof of acceptable performance or a successful ARM build. Compile/test the scalar reference first, profile hot quantized dot products and packing, then investigate AArch64 NEON optimizations appropriate to this CPU (do not assume later ARM dot-product extensions). Benchmark resident memory bandwidth, compute, thermal throttling and steady power. Compare against the existing CPU-heavy server (GPU inventory not confirmed; explicitly disable acceleration for CPU-only control), a conventional llama.cpp quantized baseline, and independent worker throughput. The useful metric is complete work per watt/dollar and latency, not just total cores or aggregate RAM.

## Gated experiment plan

| Gate | Work | Pass / evidence |
|---|---|---|
| 0 | Pin upstream, inspect model paths, ARM build dependencies and licenses; record actual pod inventory and topology | Reproducible checkout, compiler flags and compatibility map; no live service changes |
| 1 | One Pi scalar and synthetic MoE build; compare against reference | Correct outputs within predefined tolerance, no OOM, record peak RSS and timings |
| 2 | Physical LAN collective test 2/4/8 nodes | Correct reductions, p50/p95/p99, bytes, codec time and loss; derive plausible latency floor and stop if unsuitable |
| 3 | One real small-model expert; compare whole-expert placement with row shards | Same weights, inputs, precision and output tolerance; per-node bandwidth, throughput and imbalance measured |
| 4 | Model converter and memory admission for small MoE (OLMoE candidate); try split vs replicated embeddings | Explicit per-node fit incl. runtime/OS reserve; reject unsupported geometry; no swap dependence unless separately tested |
| 5 | Full small-model inference on 4/8 nodes or larger only if needed | Matched logits/quality, prefill/decode, context, concurrency, latency, RSS, thermal and energy receipts |
| 6 | Repeat on 16 nodes/two pods where useful; compare with one high-RAM server and independent jobs | Paired runs, warm/cold, same model/quant/context/draft settings where possible; note non-equivalent comparisons |
| 7 | Reserve a ring as one logical appliance; expose existing OpenAI-compatible API through an adapter | No overlapping scheduler claims; node loss invalidates route; bounded restart and session recovery; no silent duplicate result |

Separate result classes: synthetic kernel, real expert, full model, and deployed appliance. Do not extrapolate full-model tokens/s from an expert microbenchmark. For collective and full-model tests use matched wire precision, measured quality, explicit draft on/off, short and occupied long context, single and multi-user. Record per-node RSS including peak and system available RAM, CPU time, per-link traffic and wall-power if instrumented. For larger rings check geometry, converter and supervisor limits before implementation. Failed experiments count as evidence; no commercial performance claim until physical hardware runs demonstrate it.

## Integration after validation

```text
Gateway (whole model request, offers, admission result, routing)
  +-- normal Orchestration node: GPU rig / high-RAM server / Mac / Android
  +-- independent CPU workers: existing deterministic fleet scheduler
  +-- dedicated cooperative CPU inference appliance (research)
        +-- owner / supervisor (membership, shard manifest, health, leases)
        +-- reserved pod(s): internal tensor execution and reductions
```

The cluster is a separate logical runtime boundary, not a generalization of every Orchestration backend. Reuse versioned control semantics for capability/ready/health/load/unload and typed failures where appropriate. Initial integration can be a protected OpenAI-compatible endpoint and adapter; full resource admission, leases, model offers, lifecycle and recovery require explicit conformance. Gateway has no right to repurpose a worker while a ring holds its reservation. A lost peer can invalidate the entire inference runtime; do not promise transparent live KV migration or fault tolerance. Existing Carillon supervisor recovery evidence on stand-in nodes does not demonstrate full real-model physical-network recovery. Keep raw inference and peer endpoints private; audit transport and trust before exposure.

## Non-goals

No forced changes to the current GPU chat binding experiments, no mixed Apple/NVIDIA/AMD cross-host execution, no general-purpose distributed shared memory, no arbitrary model compatibility or 70 tok/s promise for old boards, no new hardware standardization work, no business-market validation. Keep the existing CPU Analyzer and authorized security use cases independent of this research. Adopt external code only after license/revision review and comparison against the existing baseline.
