# Hardware and inference optimization — research audit and next experiments

**Date:** 2026-12-12  
**Suggested owner:** Benchmarking (measurement and research); Orchestration (validated runtime adapters, hardware admission and recovery).  
**Status:** Research handoff, not a deployment plan or a claim of new measured performance.

## 1. Objective and scope

Big Bertha aims to make affordable, heterogeneous hardware collectively useful: fixed model-weight bindings, independently allocated chats, explicit memory tiers, and complete workloads scheduled across independent resources. This document adds a complementary research lane: improve the effective performance and capacity of each component before or alongside placement optimization.

The existing GPU rig includes an RTX 3090 Ti (Ampere), GTX 1060/1070 (Pascal), and RX Vega 64 (GCN/gfx900 class). Confirm live inventory, physical UUID/PCI IDs, current power caps, driver and runtime pins before experiments. Platform-specific acceleration must not break existing mixed CUDA/Vulkan operation. A future Mac or other unified-memory node remains self-contained; the dedicated cooperative CPU ring is an isolated research exception (document 08).

**Evidence scope:** This audit inspected published Benchmarking files and selected December 4/10 commits, along with external project documentation and relevant code in the discussion. Local staging files and the inaccessible Pi were not inspected. No new tests, firmware changes, installations, Git pushes or production modifications were performed. External figures are author-reported and are not comparable to Big Bertha without matched controls. Some historical paths refer to local-only receipts; verify availability after recovery. Absence of a result in the reviewed files is not proof no experiment has ever been run.

## 2. Organize the research by optimization layer

| Layer | Question | References |
|---|---|---|
| Hardware/firmware | Can existing compute units run at a higher effective rate? | gpu-unlock |
| Driver and transport | Can device access, dispatch and transfers be improved? | NVIDIA kernel modules, CUDA/Vulkan, m10dis |
| Numerical kernels | Can attention, dequantization, GEMMs and reductions cost less? | llama.cpp, Strata RDNA2 fork, TensorFold, ExLlamaV3 |
| Representation | Can weights, KV, recurrent and indexer state use fewer bytes without unacceptable quality loss? | GGUF, FITQ, K8V4, FP8, mixed precision |
| Execution strategy | Can expert caching, drafting and overlap avoid repeated computation or reads? | Strata, BigMoeOnEdge, TensorFold |
| Placement | Can model and chat memory be allocated independently and reclaimed safely? | Big Bertha, elastic VRAM, RAM-backed KV |
| Cooperative computation | Can several CPUs or GPUs process one tensor in parallel efficiently? | m10dis, Carillon; document 08 |

Do not assume improvements multiply: extra compute throughput can expose I/O, cache, synchronization or power limits. A faster kernel can produce worse end-to-end latency. Keep a separate proof class for microbenchmarks, full model inference, quality and lifecycle behavior.

## 3. Audit: existing evidence to reuse

Links below refer to the reviewed Benchmarking master branch unless a commit is specified. Preserve existing fixtures and historical measurements instead of creating duplicate benchmark systems.

| Existing work | Recorded result | What it establishes / limitation |
|---|---|---|
| [GPU bottleneck study, Nov 12–13](https://github.com/bigbertharig/benchmarking/blob/master/results/runtime_experiments/gpu_bottleneck_study_20261112/README.md) | 35B Q4_1 chat worker at occupied 16K: 51.48 vs 58.51 tok/s (1060/1070); at 50K: 29.78 vs 36.45. | Kernel-dependent worker performance, not universal card ranking. Fixed 64-token windows. |
| Same study, pinned transfers | 0.4000 vs 0.3999 GB/s host-to-Pascal at 128 MiB; ~0.386 GB/s staged from 3090, no direct peer access reported. | Equal bulk link rates do not explain the worker speed difference. UUID-corrected receipts supersede mislabeled ordinal pilots. |
| Same study, 27B split | 3090+1070 about 20.78 tok/s; adding ~995 MiB on a 1060 reduced it to 19.50–19.81, larger share ~18.42–18.59. | Extra capacity is not free speed; added compute and transfer effects not isolated. |
| Same study, concurrency | At 50K, two 1060s ~31 tok/s per chat; mixed 1060/1070 main ~29.42, secondary ~31.00; follow-up traced longer gaps despite faster kernels. | Aggregate/per-chat throughput and scheduling gaps matter. CPU scheduling/CUDA API correlation still open. |
| [Expert tensor research](https://github.com/bigbertharig/benchmarking/blob/master/EXPERT_TENSOR_SHARDING_RESEARCH.md) | Coder Next 32K: 27.0→60.6 decode, full long request 158.3→150.3 s. Nemotron: 19.0→42.4, full request 170.8→157.8 s. | Whole-expert overrides, not within-expert tensor slicing. Decode gains are larger than end-to-end gains. |
| Same expert research, one real Qwen3.8 Q2_0 expert | One→five worker shards: resident 338→285 µs, RAM upload 3786→997 µs, NVMe 7176→4263 µs. | Component parity/latency only, sparse repeats. No demonstrated end-to-end m10dis+Strata speedup. |
| Same expert research, mixed-card Strata Q2 | One 3090 Ti: 80.3 effective tok/s (12.9 GiB file tier); plus five 1060s: 38.0 (2.5 GiB file tier). | Fewer file reads/greater VRAM capacity need not improve throughput. |
| [Strata memory plan](https://github.com/bigbertharig/benchmarking/blob/master/STRATA_MEMORY_TEST_PLAN.md) / [rig performance](https://github.com/bigbertharig/benchmarking/blob/master/RIG_PERFORMANCE.md) | Qwen3.6 35B XL/M matched short 16K decode 151.91/155.03; at 262K 90% depth six-card 11.69/11.71. XL two-card depth probe 18.83 vs 11.69 on six cards. | Use minimum measured-fast cards that fit; occupied context is different from allocated context. These are not Qwen4/FITQ results. |
| [Same storage study](https://github.com/bigbertharig/benchmarking/blob/master/RIG_PERFORMANCE.md#strata-gpuramsatanvme-placement-2026-11-03) | Matched Q2 expert-file cold SATA requests 31%/37% slower than NVMe; warm results did not preserve the order. | Existing method isolates expert-file storage and block I/O; one sample per placement. |
| [Fixed-50K Nov 11](https://github.com/bigbertharig/benchmarking/blob/master/results/runtime_experiments/q38_fixed50k_speed_20261111/README.md) | INT8 6.0–7.7 and K8V4 6.2–7.3 tok/s; valid MTP 6.1, 387/549 accepted (70.5%). | No established KV speed winner; actual drafting did not help this storage-bound workload. First MTP plan silently omitted live draft path and was excluded. |
| [Fixed-50K Nov 14](https://github.com/bigbertharig/benchmarking/blob/master/results/runtime_experiments/q38_fixed50k_speed_20261114/README.md) | 12→16 GiB expert budget: 822.16→765.07 s request, 350.53→323.38 GB NVMe reads, 11.85→7.79 GiB host available after load. | Repeats direction of Nov 11, lower I/O and shorter prefill, limited repeat count and less RAM headroom. |
| [RAM-backed KV Nov 8](https://github.com/bigbertharig/benchmarking/blob/master/results/runtime_experiments/model_loading_sequences/strata-q2-ram-kv-stream-20261108/q2_ram_kv_stream_detail/README.md) | 64K configured, 32K resident, 42,084 occupied prompt; 1115.5 prefill t/s, 62.9 decode for 41 tokens; follow-up cache_n=42,079, 38 newly processed. | Correct recall and prefix reuse beyond resident window with RAM streaming requested. No isolated KV bytes, multiple chats or nonstreamed A/B. |
| [Qwen4 integration](https://github.com/bigbertharig/benchmarking/blob/master/NEW_MODEL_INTEGRATION.md) / [Dec 4 commit](https://github.com/bigbertharig/benchmarking/commit/d84b7713dbd0d546e0f60f6c4ff98a94d76c14c5) | Native fixed 2/4/8 independent slots on one weight load; 8 near-depth chats returned distinct codes in 41.72 s. | Native fixed slots, not dynamically attachable independent devices. Local receipt paths recorded. |
| [Qwen4 1M split record](https://github.com/bigbertharig/benchmarking/commit/b0ac80cf6e20532ddfb8af9bbeca6069aeb523c2) | Six NVIDIA cards loaded 1,048,576 allocated context after rebalancing layers; 110,550-token recall passed; 90% depth stopped. K/V 10,880 MiB + indexer keys 2,720 MiB. | 1M capacity smoke, not near-full recall or production fit promotion. Indexer must be budgeted independently. |
| [Independent bindings Dec 10](https://github.com/bigbertharig/benchmarking/blob/master/results/runtime_experiments/independent_chat_bindings_20261210/README.md) | Nine short lifecycle passes, including CUDA/Vulkan cross-vendor and mixed weights. Qwen4 8K state 160+40+63.09 MiB on separate card. | One model object per test; not total context cost, multi-server fractional sharing or production API certification. Preserve unpublished local patch `3376eb34e`. |
| [AMD power sweep Dec 2](https://github.com/bigbertharig/benchmarking/blob/master/results/runtime_experiments/amd_power_cap_sweep_20261202/README.md) | 180 W vs 220 W retained 97.9%/98.8% of two Vega cards' decode throughput; ~18% lower reported card power. | Useful energy baseline; no policy change. Unexplained inter-card gap and upstream PCIe paths; not wall power. |
| [SDXL Nov 20 summary](https://github.com/bigbertharig/benchmarking/blob/master/results/vision/local-full144-sdxl-3090ti-20261120/summary.json) | 144/144 outputs, median 7.765 s, peak CUDA allocation 10,740 MiB. | Existing diffusion comparison fixture. Blind human quality review pending. |
| [GPU qualification](https://github.com/bigbertharig/benchmarking/blob/master/docs/GPU_QUALIFICATION.md) | Three-hour qualification design with diagnostics, prefill/decode soak, thermal and power transitions. | Reuse for driver/firmware A/B validation; not evidence that unlock has been tested. |

### Key audit conclusions

- MTP activation and I/O are already known issues, not new discoveries from the Reddit post. The verified MTP run reduced the expert cache from 5469 to 5147 slots and raised physical NVMe reads (389.7 GB vs 349.4–352.9 GB in K8V4 controls). Its acceptance rate alone was not a performance predictor. Reuse the fixed prompt and phase timings.
- RAM-backed KV is already demonstrated beyond the 32K resident window. The next question is isolation of actual allocation and performance under multiple independent conversations, not simply whether RAM KV is possible.
- Elastic allocation is complementary to, not a replacement for, the December 10 model/chat split: shrink/grow a cache within a runtime versus reserve/release chat capacity globally across resident models.
- Existing profiling shows that scheduling, dequantization and attention can dominate even when PCIe bandwidth is equal. Prioritize corrected physical-device identity and actual timelines.
- The installed Strata control 0.2.10/engine 0.1.56 rejected the exact Qwen4 Q4_K_M artifact on Dec 4; newer community branches are candidates, not the installed runtime. The reviewed record points to [PR 7774](https://github.com/Niko1221/Strata/pull/7774) for q4_lite/trunk conversion. Confirm newer upstream support and build/quant requirements before selecting a fork.

## 4. External leads and transferability

### A. GPU Unlock — direct Ampere experiment, separate from drivers

[Zagitta/gpu-unlock](https://github.com/Zagitta/gpu-unlock), [supported hardware and results](https://github.com/Zagitta/gpu-unlock#supported-gpus), [kernel module source](https://github.com/Zagitta/gpu-unlock/tree/main/kernel/gpu_unlock). GPL-2.0-only module/packaging; NVIDIA firmware retains its own terms. Repo reports RTX 30 support and experimental RTX 20/40 support; no Pascal or Blackwell support. The module changes hardware selectors before the unmodified NVIDIA driver binds, runs a reset, and modifies initramfs packaging. It is not a new inference engine or replacement driver. Pascal cards have no tensor cores.

Author reports 3090 Ti BF16 GEMM 88→157 TFLOPS at 450 W, 25–55% prefill and 30–55% diffusion gains across user reports, 0–15% quantized GGUF, no benefit for memory-bound decode or integer/FP8 math. These are workload-specific reports, not guaranteed gains. The project's stability assertions are not an independent safety audit. Actual rig power cap may be below the external test's 450 W. Do not increase it for a comparison. No verified Big Bertha GPU Unlock results found.

**Test plan:** review pinned source/firmware provenance, build and package changes, supported PCI ID, stock driver compatibility, Secure Boot/module-signing implications and rollback. Use physical console and a known-good boot option, with a local operator and backup; do not do boot changes remotely. First qualify only the Ampere card; retain proprietary NVIDIA driver for Pascal and mixed-device routing. A/B/A stock→unlock→stock under identical power and thermal settings. If failure, stop and recover locally. No persistent default until numerical correctness, full hardware health and rollback verified.

Reuse GPU qualification, runtime characterization and SDXL suite. Compare FP32-accumulating FP16/BF16/TF32 GEMMs, quantized prefill/decode at equal occupied context, SDXL fixed seeds/settings, and power/temperature/clock/error data. Add dense compute or fine-tuning only if useful. Distinguish GPU power from wall consumption; track energy per generated token/image. Run a mixed CUDA/Vulkan lifecycle regression before any promotion. Do not expect benefit on the 1060/1070 workers from a tensor-core unlock.

Official [NVIDIA open GPU kernel modules](https://github.com/NVIDIA/open-gpu-kernel-modules) are a separate project, Turing and newer. They are not a suitable blanket replacement for the existing Pascal-containing rig. Keep the normal proprietary driver unless a separate modern-only test machine justifies a compatibility study.

### B. Qwen4 TensorFold FITQ — runtime and representation reference

[Recipe repository](https://github.com/aktor-lab/Qwen4-TensorFold-FITQ), [benchmarks](https://github.com/aktor-lab/Qwen4-TensorFold-FITQ/blob/main/BENCHMARKS.md), [manual install](https://github.com/aktor-lab/Qwen4-TensorFold-FITQ/blob/main/docs/MANUAL_INSTALL.md), [engine pin](https://github.com/aktor-lab/TensorFold/commit/3accfe344afd72063d806594301e9d293e14a0a8). Reviewed recipe pin `3accfe344`; Zig + CUDA 13.x, optimized Blackwell sm_120/sm_121 paths, Apple Silicon also a target. Not a driver. No demonstrated compatibility with Ampere sm_86 or Pascal sm_61 in the reviewed recipe; do not force installation on this rig.

Author reports Qwen4 35B 3–6 bpw trellis packs, DFlash2, suffix drafting, FP8 KV, fused attention, cold expert offload and automatic context headroom. Examples: RTX 5060 Ti 16 GB with >=32 GB system RAM, 3 bpw, 128K reserved: 135.1 prose / 170.2 code t/s cold. DGX Spark 4 bpw 105.8/152 t/s, with disclosed 2200 MHz cap. RTX PRO 6000 4 bpw 302.4/544.2 t/s at single stream. Headline c=8 results are aggregate, not per-chat. Historical speed rows used prior quant/engine pins; read each receipt. `KL=0` for a speed optimization is not lossless quantization vs BF16; reported 4 bpw KL about 0.02187, 3 bpw 0.09213, separate tests and coverage. PLE/vision quantization not always included in quality eval.

**Build on:** our Qwen4 indexer accounting and fixed-slot experiments, quantization comparison framework, expert tiering and long-context retrieval tests. Study DFlash2 and suffix-copy verification, fused attention, offload and recurrent-state compression independently. Treat pack conversion, model-family support, and quantization accuracy as explicit gates. Run native TensorFold on a compatible future Blackwell or verified Apple implementation, not a prerequisite for current GPU work. Compare same checkpoint/quantization where possible; otherwise label it a representation/quality tradeoff rather than a clean engine speed comparison. Separate code copy, new prose, agent tasks and batch concurrency; include draft-disabled controls.

### C. Strata RDNA2 modifications — concrete near-term code research

[Reddit post](https://www.reddit.com/r/LocalLLM/comments/1ye6d8r/claude_sped_up_qwen_4_35b_a3b_from_25_to_94_toks/), [rdna2-elastic](https://github.com/Chaussure-sous-tes-pieds/Strata/blob/rdna2-elastic/docs/RDNA2_ELASTIC.md) (reviewed head `3a67e1afa6b3a76f1e3f1e674dea0cd575373cd3`), [rdna2-nuit3](https://github.com/Chaussure-sous-tes-pieds/Strata/blob/rdna2-nuit3/docs/RDNA2_NUIT3.md) (reviewed head `f15a547ab063d099a576a80a6de82992c98048b3`).

RX 6750 XT 12 GB, Ryzen 5600, 32 GB DDR4, Linux, ROCm, Qwen4 35B UD-IQ4_XS. The Reddit headline 25→94 t/s combines engine migration, configuration, MTP and kernel work. The fork's own more narrowly matched evidence is more useful:

- Elastic branch: official 0.1.75.1 resident vision configuration 76.9 t/s with wallpaper workload; elastic build off 77.1, elastic/on-demand vision 78.0. GPU-alone results ~85, 82.9, 86.2 respectively; full recipe up to 88.0. Expert slots 3324→4097, hit rate 86.8→89.8%; 15 shrink/grow cycles and three pictures, author reports no fault and unchanged answers. HIP VMM makes ~950 MiB available when vision is idle. Engine-only gain ~1–4%, not 3.76x.
- Nuit3: decode 91.2→93.8; 2.7K/13K/20K prompt rates 680/770/843→853/1200/1240. Prompt QSA kernels ported to HIP wave32, corrected 8-query-head group handling; 468 parity cases reportedly match. The old incorrect path had 7/24 recall; final recipe 24/24. rocBLAS tuning table improves matrix shapes for gfx1031. Some fusions were left off due to non-determinism/no gain. Exact token parity to the old path is not claimed; summation order changed. Author reports same output across two runs on six prompts.
- Quantizing draft experts saves ~390 MiB in the reported recipe; vocabulary subset and MTP-head quantization are additional changes requiring quality controls. Do not assume reduced draft vocabulary is language- or task-neutral.

**Hardware boundary:** RX Vega 64 is GCN, not RDNA2; do not apply gfx1031 ROCm recipes or assume HIP VMM/ROCm compatibility on the installed Vega driver. Existing tested Vega inference is Vulkan. The SM60-oriented attention kernel lineage may be relevant to Pascal but needs actual source/build review and parity tests; no proof it transfers. Inspect upstream current Strata and its recent merges before maintaining a fork. Test the smallest transferable change first.

**Build on:** Strata fixed-50K replay, native RAM-KV and existing Q4 chat fixtures; use telemetry and current mixed-runtime admission. If an RDNA2 card becomes available, establish official current upstream vs fork with identical quant/fixture; otherwise review allocation semantics and test supported CUDA elastic path first. No fork changes promoted solely on Reddit speeds.

### D. ExLlamaV3 — independent lead, lower-confidence claim

[ExLlamaV3 upstream](https://github.com/turboderp-org/exllamav3). A commenter in the same Reddit discussion reports Qwen4 35B ~100 t/s on a 3090 and RAM-streamed KV at 512K, keeping experts in VRAM. This is a self-report, not a verified patch or reproducible comparison in the material reviewed. Locate the specific fork/commit, verify model, EXL quantization, supported devices, actual occupied context and KV placement, then compare with current upstream and existing Strata/llama.cpp controls. Do not infer that a 512K configured window was fully occupied or that all weights fit simultaneously. The existing 42K RAM-KV test already provides a baseline principle.

### E. Existing expert placement and CPU research

Keep [m10dis](https://github.com/crgregersen/m10dis), [BigMoeOnEdge](https://github.com/Helldez/BigMoeOnEdge), [Strata](https://github.com/Niko1221/Strata) and [Carillon](https://github.com/lucapersichini/carillon) in the existing expert research lane. m10dis uses specialized PCIe topology and kernel/UVM patches; transfer its numerical strategy, not hardware-specific register operations. BigMoeOnEdge is an alternate tiered runtime with mobile support worth checking as Android work proceeds. Carillon is a specialized CPU cooperative endpoint, not a reason to add arbitrary network splits to normal Orchestration. See document 08 for ARM, memory and collective tests.

## 5. Proposed experiment queue — in priority order

| ID | Experiment / question | Existing case class or runner | Gate |
|---|---|---|---|
| OPT-00 | Restore reproducibility: inventory live hardware, current pins, effective draft settings, historical fixture availability; back up independent-chat patch. | hardware session + read-only checks | Baseline and recovery available |
| OPT-01 | MTP activation + acceptance audit for current Strata/llama.cpp; fixed 50K cold/warm, draft off/on, vary one parameter at a time. Include current Qwen4 only on explicitly supported engine. | service_replay, depth_replay | Actual draft path/counters, matched controls, quality and full-turn gain |
| OPT-02 | 3090 Ti tensor-core stock/unlock/stock, then LLM prefill/decode, SDXL, qualification. Independent experiment; only physically present. | component_probe, paired_replay, existing GPU qualification and vision manifests | Reversible boot, numerical parity, no stability or safety regression |
| OPT-03 | Profile shared-chat overhead: UUID-corrected 1060/1070 baseline, CPU/API timing, PCIe activity, two model servers competing for shared spare-card capacity. | paired_replay, chat_sequence | Admission/cleanup correctness and measured per-chat throughput |
| OPT-04 | Elastic expert-cache shrink/grow, controlled contention with another context or vision allocation; verify released memory and failure recovery. | service_replay, chat_sequence | No unaccounted VRAM or double reservations; exact or bounded numerical quality |
| OPT-05 | RAM-backed KV: matched streamed/nonstreamed, actual 32K+ occupation, multiple chats; larger contexts only after fit/recall gates. | depth_replay, chat_sequence | Correct final recall, isolate KV bytes and I/O, no guard violation |
| OPT-06 | Kernel and representation research: attention/dequantization trace, per-model MTP compression and suffix drafting, FITQ on supported hardware. | component_probe then service_replay plus quality suites | Same model/quant where possible; quality tradeoffs explicit |
| OPT-07 | Within-expert GPU shards and cooperative CPU inference. | component_probe, transfer_probe, separate full-model gate | ARM/network latency first; see document 08; no scale-up claim from one kernel |

OPT-02 can run independently of OPT-01 when a safe local window exists; do not delay the existing multi-model chat pool or multi-node integration merely to add experimental drivers. No installation or spending authorized by this note.

## 6. Reuse the existing benchmarking architecture

- [Repeatable rig experiments](https://github.com/bigbertharig/benchmarking/blob/master/REPEATABLE_RIG_EXPERIMENTS.md): reuse `model_fit`, `depth_replay`, `paired_replay`, `service_replay`, `chat_sequence`, `component_probe`, `transfer_probe`. `compile_experiment.py` and `run_model_loading_sequence.py` are the documented typed-case compiler/session backbone; verify current paths. Not all proposed adapters are implemented.
- [Experiment runner inventory](https://github.com/bigbertharig/benchmarking/blob/master/EXPERIMENT_RUNNER_INVENTORY.md): historical count of 43 entry points added since Nov 1 as of Nov 15. Some were retired. Use their receipts and fixtures; do not resurrect all scripts. Reuse managed launch path when possible.
- [Tier diagnostics](https://github.com/bigbertharig/benchmarking/blob/master/TIER_DIAGNOSTICS_AND_TEST_SERIES.md): `tier_trace.py`, phase marks, `run_cuda_link_probe.py`, UUID/PCI mapping, Nsight summary. The existing model-specific builds and saved states may still be required. Distinguish process I/O from physical block counters; distinguish link rate from measured bytes.
- [Expert runner guide](https://github.com/bigbertharig/benchmarking/blob/master/EXPERT_TENSOR_RUNNER_GUIDE.md) and [Strata runner guide](https://github.com/bigbertharig/benchmarking/blob/master/STRATA_RUNNER_GUIDE.md): use current runner selection rather than duplicating old one-off launchers.
- Orchestration remains the only hardware authority. Some older Benchmarking docs say Gateway Manager owns admission; interpret this as historical naming, use the extracted Orchestration control plane and current request facade. Gateway/Harness do not choose GPUs or manipulate firmware. Benchmarking publishes reviewed evidence; only explicit validated recipes enter Orchestration.

### Common measurement contract

For every comparison preserve hardware identity/topology; power/clock/temperature caps; driver, kernel and firmware state (including unlock status); code/image and model/pack hashes; actual runtime arguments, quantization, context reservation AND occupied tokens; batch/concurrency; fixture and sampling/draft settings; cache warmth, draft proposal/acceptance counters; total allocations and safety headroom by device, expert and KV tiers, cache hit rates and physical disk/network transfers; load time, prefill, TTFT, decode, full turn, per-user and aggregate throughput; energy per result where measurable; accuracy/recall, output hashes or appropriate tolerances; cleanup, failure and rollback receipts. Record unsupported measurements as null, not zero.

Run alternating or A/B/A matched cases with repeats, explicit drift tolerance, and identical prompt/output caps; include both fresh prose and repetitive code. Use independent cold versus warm requests and 4K/16K/50K or comparable occupied-depth fixtures; do not compare the headline from a short prompt to the long-depth result. Report rejected fits and failed controls. No promotion from isolated tensor/GEMM speed. Evaluate usefulness per dollar/energy and per complete workload, not just tok/s.

Historical host RAM gate on the original ~32 GB rig: at most 26 GB decimal new host-resident allocation and at least 4 GiB `MemAvailable` during work, no material swap growth; remeasure if hardware changed. Do not adopt a third-party 2 GiB free-memory example as local safe policy. Maintain independent thermal/lease guards. For boot-level tests hold local recovery access; no remote unattended changes.

## 7. Practical conclusion

Most of the foundational measurement work is already done. The immediate gains are likely to come from fixing or verifying execution settings, measuring actual bottlenecks, and borrowing isolated improvements. The most important new experiments are the safe Ampere unlock A/B, actual current Qwen4/Strata support and draft efficiency, elastic memory under contention, and rig-wide multi-model chat allocation. TensorFold and ExLlamaV3 are valuable references but not current production replacements. Keep the same design philosophy: modular, interchangeable, self-contained resources with evidence-driven improvements and no fixed final hardware configuration.


## Revision 4 addendum — Basalt

[Basalt architecture lessons](10_BASALT_ARCHITECTURE_LESSONS.md) adds explicit placement contracts, pooled chat pages, revocable peer expert copies, per-phase placement, preemption/restoration and batch parity gates to OPT-03/04/05/06. Use existing benchmark cases; do not add a second scheduler or assume an engine-local KV pool is a multi-model rig-wide allocator. Future Basalt testing requires compatible Blackwell main hardware; select Ampere/Ada peer builds may support certain models. No priority change, installation or new hardware tests.
