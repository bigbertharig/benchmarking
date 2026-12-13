# Gateway and Orchestration — multi-node and platform expansion

**Date:** 2026-12-12  
**Status:** Common control protocol implemented; multi-node inference and additional platform implementations need current acceptance tests.  
**Owner:** Gateway for cross-machine routing; Orchestration for machine-local control.

## Decisions

1. Keep ordinary model execution inside one physical machine. No cross-machine tensor, layer or KV splitting among normal fleet nodes in the supported system. Whole model instances and sessions can be routed to different nodes. A dedicated cooperative CPU appliance is a separate research exception: it may manage its own internal tensor sharding and expose one logical endpoint (see [08](08_COOPERATIVE_CPU_INFERENCE_RESEARCH.md)). This does not change the Linux/macOS/Android platform implementation plan.
2. Keep mixed AMD/NVIDIA support on the same Linux rig. CPU inference and system RAM are part of the existing Linux implementation; a CPU-heavy server with a GPU or no GPUs is an inventory difference, not a separate product.
3. Apple Silicon and Android are self-contained inference nodes. Do not pursue mixed CUDA/Vulkan/Metal execution across hosts.
4. Initially keep one Orchestration repository with independently installable platform implementations. Share schemas, semantics and conformance fixtures. Do not require all implementations to use the same language or build system. Split repositories later only when release, dependency, licensing or maintainership needs justify it.

## Already implemented

The November 25 extraction established `orchestration-control/1`, an authenticated `POST /v1/control` request/response envelope with a stable request ID, operation name, arguments and typed result/refusal. Operations include capabilities, snapshot/status, model management, route preparation and shared-chat operations. The owner records writes durably and requires reconciliation after uncertain transport failures; Gateway does not blindly replay mutations.

Orchestration runs independently and owns the actual hardware. Gateway maintains conversations and ready routes, not GPU allocations. Its existing config contains `ORCHESTRATION_URL`, `ORCHESTRATION_CONTROL_TOKEN`, matching model prefix, and `UPSTREAM_HOST` for inference routing. Published docs describe a single active Orchestration client. The existing CPU fleet scheduler has already demonstrated multi-node claims, retries, capacity offers and telemetry.

Sources: [control-plane guide](https://github.com/bigbertharig/llm_orchestration/blob/main/docs/CONTROL_PLANE.md), [Gateway architecture](https://github.com/bigbertharig/llm-gateway/blob/main/ARCHITECTURE.md), [fleet bringup](https://github.com/bigbertharig/llm-gateway/blob/main/docs/FLEET_SCHEDULER_BRINGUP_20261202.md).

## Existing two-rig evidence

The user recalls running Orchestration on the desktop and GPU rig and having the Pi check both. The public record confirms the earlier Windows/WSL2 desktop-worker and GPU-rig tests on October 19, 2026. Both independent models completed a six-custom-test benchmark with identical scores and 18/18 GPU samples each; GTX 1060 rig duration 3:06, GTX 1070 desktop 2:23. Concurrency and network fault/reconnect test paths exist; the notes record intermittent desktop request loss even without deliberate disconnection.

These tests predate the extracted November 25 control service. The [multi-node runtime ownership document](https://github.com/bigbertharig/llm-gateway/blob/main/docs/MULTI_NODE_RUNTIME_OWNERSHIP.md) dated December 2 explicitly describes multi-node inference routing as future work. A later local test may exist, but its receipt was not found. Re-run through the current contract rather than redo the older experiments unnecessarily.

References: [multi-rig tests](https://github.com/bigbertharig/llm-gateway/blob/main/docs/multi_rig_tests.md), [desktop worker](https://github.com/bigbertharig/llm_orchestration/tree/main/shared/scripts/desktop_worker). The historical cross-machine RPC proposal in `multi_rig_tests.md` is superseded by the decision above for supported operation.

## Minimal multi-node integration

- Named node registry: node identity, endpoint, trust configuration, inference route and capability status. Preserve the legacy single-node path during migration if useful.
- Expiring, versioned offers: model/profile, supported capabilities, context/slots, readiness, health and load estimates. Gateway should not interpret raw CUDA/Metal IDs to make fleet decisions.
- Persist selected node, server instance and chat binding with every applicable session. Keep model identities separate from physical node IDs.
- Route complete requests to the selected node. Respect existing hardware admission and owner-scoped cancellation. Failover of a live chat requires restoring its state or replaying its durable conversation; never imply seamless KV migration between machines.
- Reconcile uncertain requests with original request IDs; avoid double completion and stale release. Node disappearance invalidates offers but does not prove that already-started work stopped.

### Test sequence

| Test | Acceptance |
|---|---|
| Two independent Linux services | Gateway sees and distinguishes both current `orchestration-control/1` endpoints |
| Concurrent model loads and chats | Each machine admits only its own resources; routes stay correctly bound |
| Node disconnect/reconnect | Other node remains usable; stale offers refuse; uncertain work reconciles |
| Scoped release | One model/chat/node can stop without affecting unrelated resources |
| CPU-only Linux | Discovery with zero GPUs is valid; CPU model load, inference, unload and RAM admission work |
| CPU-heavy Linux + GPU | Verify actual accelerator inventory and support; CPU-only, partial offload and GPU-resident paths as available |
| Mac | Identify hardware; run equivalent lifecycle/offer tests, then compare CPU and Metal when supported |

The available CPU-heavy test server may have an A100 (user recollection, not confirmed). Do not infer its VRAM, device type or capacity until inventory is observed. Linux GPU-free support has architectural precedent but still needs explicit end-to-end acceptance; remove assumptions that require `nvidia-smi` on every host.

## Platform implementations

### Linux — existing implementation

Support discrete CUDA/Vulkan devices, mixed vendor execution where validated, host RAM, CPU execution, NVMe and storage-backed runtime options. Treat zero GPUs, a single GPU and many GPUs as different discovered inventories. Existing runtime mappings and placement/admission infrastructure remain the basis. CPU inference belongs here; independent deterministic CPU jobs remain Gateway fleet workloads, even when hosted on the same machine. Coordinate resource limits if both roles coexist.

### macOS — native local runtime

Borrowed older Mac Minis are the initial test opportunity. First establish Intel vs Apple Silicon. Intel Macs can validate packaging, communication and CPU inference without proving Apple Silicon Metal support.

A native llama-server with a small Orchestration adapter should be sufficient for the first integration. Apple Silicon does not need the discrete-card chat placement algorithms: account for the single shared physical memory domain and OS headroom rather than adding CPU RAM and GPU memory together. Model loading/unloading, multiple model admission, context reservations, health and request recovery still matter. GPU-free and unsupported operations should return explicit capabilities/refusals.

### Android — optional independent node and SDK

The phone can be an ordinary client of Gateway, a standalone local inference environment, or an opt-in inference worker. It never contributes part of a model to another machine. Prefer CPU baseline first, then Vulkan where supported. Mobile GPU/NPU support must be measured rather than assumed; no NPU work is required for the first prototype.

Suggested layering:

```text
Android app (minimal status / controls / optional chat UI)
  -> Orchestration Android SDK / local service
     -> contract-compatible lifecycle, admission, model catalog, receipts
     -> native llama.cpp runtime (JNI or supported native integration)
     -> Android memory, thermal, battery, storage and lifecycle APIs
```

The SDK can expose a local app-facing interface and, when explicitly enabled, authenticated private-network control/inference endpoints. A foreground service with appropriate Android permissions and explicit user control can support active remote work, but background lifetime and OS restrictions need testing. Do not assume Tailscale alone authenticates privileged application actions. Local/offline inference should work without Gateway. Shared access by multiple apps should go through an authoritative service rather than each SDK instance independently admitting the same memory.

The OPPO Reno12 5G was discussed as a candidate with RAM expansion to nominally 24 GB (12 GB physical plus up to 12 GB storage-backed, subject to actual device configuration). Do not count expansion as physical RAM or guaranteed allocatable capacity. Compare actual RAM, mmap/page-cache behavior, swap/pressure, CPU vs Vulkan, dense vs MoE, occupied context, sustained throughput, thermals and battery energy. Start with small GGUFs; larger MoE models are capacity experiments, not performance claims. Keep files and inference local unless an external provider is explicitly selected.

First Android milestone: package native llama.cpp; load a small local GGUF; expose local inference API; implement core capabilities/status/load/ready/unload and request identity; connect Gateway once its node support is ready. Do not build a full agent harness or elaborate mobile UI first.

## Repository organization

Conceptual, not a demand to immediately restructure existing files:

```text
llm_orchestration/
  contracts/          # versioned wire schemas and capability semantics
  common/             # reusable control logic where language/runtime permits
  linux/              # existing implementation, CUDA/Vulkan/CPU/RAM/NVMe
  macos/              # native launcher, Metal/unified memory and CPU
  android/            # SDK, JNI/runtime, service, APK, independent Gradle build
  tests/              # shared conformance fixtures plus platform-specific suites
```

Share request identity, lifecycle state transitions, offer and reservation semantics, error/recovery vocabulary, and tests. Hardware discovery, memory accounting, launchers, telemetry, thermal policies and packaging remain platform-specific. Multiple independent distributions can come from one repository. Kotlin/C++ Android code need not import Python or copy Linux code verbatim.

The current [PORTABILITY.md](https://github.com/bigbertharig/llm_orchestration/blob/main/docs/PORTABILITY.md) already supports versioned platform/accelerator adapters and common control logic. Update older architecture documents that still imply cross-host inference or stale platform status once the decision is adopted.
