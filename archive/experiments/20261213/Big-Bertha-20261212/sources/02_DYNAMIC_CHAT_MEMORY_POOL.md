# Orchestration — independent model and chat bindings

**Date:** 2026-12-12  
**Status:** Prototype lifecycle demonstrated; multi-model pool and production integration remain to be tested.  
**Owner:** Orchestration; Benchmarking owns experimental receipts; Gateway consumes the resulting routes and capacities.

## Target behavior

Load Qwen3.8 27B onto the 3090-class card and Qwen4 onto approximately four other GPUs, subject to actual model fit. Keep both model weight placements resident. The remaining compatible GPUs form a common chat-capacity pool for both models. Neither server preclaims the entire pool. Admit chats on demand using measured memory and compute requirements; release each reservation when the chat is detached.

```text
Model A: fixed weights on selected cards --+
                                          +--> Orchestration-owned spare GPU pool
Model B: fixed weights on selected cards --+      GPU X: A chat, B chat (if capacity permits)
                                                 GPU Y: B chat
                                                 GPU Z: free
```

Minimum useful milestone: A and B can use the same spare card sequentially without either model reloading. Stronger milestone: both can hold independent chat state on the same card simultaneously, with safe capacity accounting. Multiple devices for a single chat's state are optional later work, not a prerequisite.

Distinguish **device registration** (eligible to use), **model binding** (persistent weights and runtime state) and **chat binding** (temporary context/state and execution resources). Registration must not confer exclusive ownership or imply the whole device is reserved. A physically new or backend-unregistered accelerator can still require a process restart. Do not attempt cross-host splitting.

## Last published state observed

GitHub repo metadata reported the following latest pushes during the conversation (Pacific time):

| Repository | Last push | Latest observed commit |
|---|---|---|
| Gateway | Dec 10, 11:08 AM | [`0316a860`](https://github.com/bigbertharig/llm-gateway/commit/0316a8602eccb814c5adbae144b1392aa43f6200) — Keep desktop conversation creation in sidebar |
| Orchestration | Dec 10, 11:08 AM | [`819d783c`](https://github.com/bigbertharig/llm_orchestration/commit/819d783c3e7034c3e781a136a3513078898ef3a0) — Record independent chat binding prototype |
| Benchmarking | Dec 10, 11:08 AM | [`500dc206`](https://github.com/bigbertharig/benchmarking/commit/500dc20675a673eba60910b597540feae26a4277) — Record independent chat binding matrix |
| Harness | Dec 9, 6:25 PM | [`4baa8e5f`](https://github.com/bigbertharig/llm-harness/commit/4baa8e5fc73c5f770b7ba28b00088667b70e148d) — Remove retired batch status tools |

**Preserve source first:** the receipt identifies llama.cpp b12977, base `1579b02545274244eb159d204218d8dfab37baf0`, local branch `feature/independent-chat-bindings`, local commit `3376eb34e`. The prototype was not pushed upstream according to that receipt. Check whether a private backup or later push exists; if not, archive the commit/patch and exact build instructions before changing it. The published docs do not establish that the patch itself is backed up remotely.

## What December 10 proved

Source: [independent chat binding matrix](https://github.com/bigbertharig/benchmarking/blob/master/results/runtime_experiments/independent_chat_bindings_20261210/README.md).

Each case loaded one model object, created context A and independently bound context B, advanced both, destroyed B, and advanced A again. All nine lifecycle cases passed the recorded attach/detach/survival markers and exit status criteria.

| Model | Context | Model binding | Chat binding | Recorded chat-owned state |
|---|---:|---|---|---:|
| Qwen3 1.7B Q4 | 16K | CUDA, 3090 Ti | CUDA | 1,792 MiB KV |
| Qwen3.8 27B Q4 | 8K | 3090 Ti | GTX 1070 | 512 + 149.62 MiB |
| Qwen4 35B-A3B Q4 | 8K | CUDA0–3 | GTX 1060 | 160 + 40 + 63.09 MiB |
| Nemotron 3.5 Bolt 74B-A9B Q3 | 8K | CUDA0–4 | GTX 1060 | 64 + 164.69 MiB |
| Qwen3 1.7B Q4 | 8K | 3090 Ti | Vega Vulkan | 896 MiB KV |
| Qwen3.8 27B Q4 | 4K | 3090 Ti | Vega Vulkan | 256 + 149.62 MiB |
| Qwen4 35B-A3B Q4 | 4K | CUDA0–3 | Vega Vulkan | 80 + 20 + 63.09 MiB |
| Nemotron 3.5 Bolt 74B-A9B Q3 | 4K | CUDA0–4 | Vega Vulkan | 32 + 164.69 MiB |
| Qwen2.5 Coder 14B Q4 | 4K | GTX 1070 + two Vegas | Weight-free GTX 1060 | 768 MiB KV |

Values represent observed KV/indexer/recurrent buffers, not total incremental runtime memory or guaranteed admission costs. The receipt does not prove two resident model servers sharing the same card, concurrency correctness, occupied-depth quality/speed or repeated cleanup. No such tests were rerun in this discussion.

## Published code review findings

The unpublished native prototype could not be inspected. These observations concern the published surrounding implementation, which predates its integration.

| File / location | Finding | Direction |
|---|---|---|
| [gpu_leases.py:194–276](https://github.com/bigbertharig/llm_orchestration/blob/main/shared/scripts/rig/gpu_leases.py#L194-L276) | GPU-ID overlap is rejected by the existing lease store | Preserve exclusive operations; add atomic, capacity-aware reservations for eligible shared chat resources |
| [kv_chat_control.py:1–165](https://github.com/bigbertharig/llm_orchestration/blob/main/shared/scripts/rig/kv_chat_control.py#L1-L165) | Singleton state, lock, container name and hard-coded model settings | Move to multiple model-server instance identities, per-instance lifecycle state and normalized profiles |
| [kv_chat_control.py:291–417](https://github.com/bigbertharig/llm_orchestration/blob/main/shared/scripts/rig/kv_chat_control.py#L291-L417) | NVIDIA-only discovery and parent GPU0 assumptions; actual free memory, safety margin, spread-first/tight-fit policy already exist | Use normalized accelerator inventory; move capacity planning to rig-wide owner; preserve measured policies |
| [kv_chat_control.py:520–705](https://github.com/bigbertharig/llm_orchestration/blob/main/shared/scripts/rig/kv_chat_control.py#L520-L705) | Requires idle rig to start shared service, foreign claims exclude cards, attach uses per-server worker GPU claims | Allow independent model servers with disjoint model bindings and global chat allocations; do not reserve all visible GPUs |
| [chat_runtime.py:33–114](https://github.com/bigbertharig/llm_orchestration/blob/main/src/rig_control/chat_runtime.py#L33-L114) | Singular `shared_kv_service`; explicitly refuses a second shared model; requested context is checked after attach | Expose instance-scoped readiness; propagate context requirement into admission before allocation |
| [llama_kv_chat_server.cpp](https://github.com/bigbertharig/llm_orchestration/blob/main/shared/scripts/rig/llama_kv_chat_server.cpp) | Older server has one persistent model, multiple context objects, attach/delete/reset/turn APIs and per-session locks; uses fixed GPU ordinals and selector function | Integrate new native per-context backend selection; validate concurrency and model-specific formatting/state handling |
| [accelerator_policy.py](https://github.com/bigbertharig/llm_orchestration/blob/main/shared/scripts/rig/accelerator_policy.py) | Normalized device IDs, backend capabilities, CUDA/Vulkan mapping receipts exist | Reuse for model and chat device resolution; runtime ordinals are process-local, not globally authoritative |
| [shared_chat_contract.py](https://github.com/bigbertharig/llm_orchestration/blob/main/src/rig_control/shared_chat_contract.py) | Model-specific serving gates and reservation validation already present | Generalize by model/server instance and capability; preserve validated placement and receipts |

The existing attach path clears reservations on exceptions. An HTTP timeout may occur after actual native allocation, so the new controller must reconcile uncertain outcomes instead of freeing capacity blindly. Audit the legacy selector's thread/global scope; old locks do not prove concurrent safety of the new binding API.

## Proposed implementation shape

- One authoritative machine-local allocator, with an exclusive lease path retained for destructive actions, dedicated benchmark runs and incompatible workloads.
- Record per-server identity, model binding, registered backend devices, observed overhead, and per-chat reservations. Separate visible/eligible devices from admitted devices.
- Admission transaction checks compatibility, requested context, all relevant memory domains (including parent/compute buffers), existing committed and pending allocations, safety headroom and observed driver state. Do not double-count already materialized reservations against reported free memory. Serialize competing requests.
- Record pending allocation before calling runtime; finalize only with verified attachment/placement. On uncertainty, retain reservation and reconcile by stable request ID. Release after verified detach and account for driver-retained memory.
- Expose instance-scoped offers and ready routes to Gateway. Preserve session identity, model identity, context capacity, cancellation and recovery semantics.
- Keep model weights fixed during chat attach/detach. Initial goal is one device per attached context, not live chat migration or live model resizing.

## Test sequence

| Gate | Experiment | Acceptance |
|---|---|---|
| A | Launch two resident models with compatible common spare devices visible | No exclusive reservation of the entire chat pool; measure startup backend overhead |
| B | A attaches to spare X, releases, then B attaches to X | No reload or changed weight binding in either server; verified cleanup |
| C | A and B attach on different spare cards simultaneously | Independent contexts, correct outputs, no admission conflicts |
| D | A and B attach on the same spare card simultaneously | Measured safe capacity, both progress; over-budget requests refuse without harming admitted chats |
| E | Repeat attach, advance, detach, reallocate at occupied depths | Stable memory usage, correctness against baseline, no leaks; measure prefill/decode and contention |
| F | Introduce concurrent requests, timeout, failed allocation, process loss and restart | No orphaned allocations, double accounting or stale release; unrelated contexts survive where possible |
| G | Production server/API and Gateway integration | Conformance, checkpoint/restore as supported, deterministic receipts and documented limits |

Start with smaller models/context for mechanics; then reproduce the intended Qwen27/Qwen4 resident layout and include mixed CUDA/Vulkan paths. Benchmark single-server and multi-server control runs, memory by device, throughput, latency, power and transfer overhead. Do not use throughput assumptions based only on short lifecycle receipts.

## Related sources

- [Runtime device envelope](https://github.com/bigbertharig/llm_orchestration/blob/main/docs/RUNTIME_DEVICE_ENVELOPE.md)
- [Orchestration control plane](https://github.com/bigbertharig/llm_orchestration/blob/main/docs/CONTROL_PLANE.md)
- [Portability](https://github.com/bigbertharig/llm_orchestration/blob/main/docs/PORTABILITY.md)


## Revision 4 — related Basalt research

See [10 — Basalt architecture lessons](10_BASALT_ARCHITECTURE_LESSONS.md#3-dynamic-chat-memory-state-slots-not-fixed-context-partitions). Its lazy page backing, fixed per-session state, shared scratch and swap preemption are useful subsequent design references. Keep the initial two-model independent-chat admission/release test unchanged. Basalt does not demonstrate our cross-model shared-card allocator; page-granular growth and preemption are separate later experiments.
