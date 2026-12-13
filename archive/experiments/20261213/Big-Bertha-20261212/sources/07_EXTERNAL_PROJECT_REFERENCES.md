# External software references — ideas worth retaining

**Date:** 2026-12-12  
**Status:** Research notes; no dependency adoption decision.  
**Purpose:** Keep useful implementation references without changing Big Bertha's architectural scope.

## localhost.ai

Repository: [Minhaj401/localhostai](https://github.com/Minhaj401/localhostai), MIT-licensed. During the discussion, the repo reported a December 11, 2026 latest push and described release v0.3.6. The managed coordinator is Rust, with a Ratatui terminal interface and Flutter Android app. The native runtime is pinned llama.cpp b12110 in the inspected README. Current code runs CPU inference and uses optional phone CPU RPC workers to host remote transformer layers and KV state. GPU-specific managed execution and standalone on-device inference are not implemented in the inspected workflow.

### What is interesting

| Source | Useful reference |
|---|---|
| [Rust planner](https://github.com/Minhaj401/localhostai/blob/main/core/src/plan.rs) | GGUF layer-size/KV estimates, memory headroom, local-first placement and clear shortfall reports |
| [Runtime launcher](https://github.com/Minhaj401/localhostai/blob/main/core/src/cluster.rs#L690-L765) | Native process startup, explicit RPC device order, layer split and runtime cleanup |
| [Android foreground worker](https://github.com/Minhaj401/localhostai/blob/main/app/android/app/src/main/kotlin/ai/localhost/localhostai/WorkerKeepAliveService.kt) | User-controlled native worker lifetime, notification, wake/Wi-Fi locks, explicit stop and cleanup |
| [Model installer](https://github.com/Minhaj401/localhostai/blob/main/core/src/managed.rs) | Resumable and verified downloads, immutable revisions, complete GGUF shard installation |
| [Technical guide](https://github.com/Minhaj401/localhostai/blob/main/PROJECT_GUIDE.md) | Pairing, capability discovery, health checks, runtime limitations and operations |
| [Conversation/performance guide](https://github.com/Minhaj401/localhostai/blob/main/docs/CONVERSATIONS_AND_PERFORMANCE.md) | Shared chat experience, memory and speed metrics, comparable local/RPC measurements |

The strongest lessons are packaging (one laptop executable and one Android APK), QR pairing, explicit opt-in device sharing, model installation UX and device lifecycle management. The source was inspected, but no local test or physical-phone benchmark was run. The project reports test counts and loopback RPC checks; those do not establish acceptable performance on actual phones.

### What not to copy

Do not adopt cross-machine model splitting as a Big Bertha requirement. With layer splitting, model weights can remain resident remotely, but every token depends on remote computation and data/synchronization round trips. Wi-Fi latency, device speed, thermal limits and disconnects become part of the inference critical path. Combining RAM can make a model fit without making it fast. The inspected launcher uses `--parallel 1` and the current planner is an estimate, not an enforced global reservation system. Raw RPC and LAN HTTP are unencrypted; the project's trusted-LAN assumption is not the Big Bertha remote access model.

Instead, make a phone an independent inference node implementing the common Orchestration contract. Allow the phone to work standalone/offline or opt in as a complete-model worker. See the platform handoff.

## Carillon and expert-tensor research (added in revision 2)

[Carillon](https://github.com/lucapersichini/carillon) is an MIT-licensed Rust CPU tensor-sharded inference prototype, public December 10, 2026. Unlike localhost.ai layer RPC, it distributes attention and slices of every expert, combines partial results via compressed butterfly all-reduce and uses speculative decoding. Its 64–74 tok/s headline is author-reported on 16 rented Zen 4 nodes with 4 vCPU/16 GiB each and bandwidth emulated at 1 Gbps, not on physical old PCs or ARM.

The relevant existing references are [m10dis](https://github.com/crgregersen/m10dis) (within-expert GPU tensor sharding), [BigMoeOnEdge](https://github.com/Helldez/BigMoeOnEdge) (expert streaming/cache tiers), and [Strata](https://github.com/Niko1221/Strata) (tiered expert execution). Big Bertha already recorded these in [Benchmarking external repos](https://github.com/bigbertharig/benchmarking/blob/master/EXTERNAL_REPOS.md). See [08_COOPERATIVE_CPU_INFERENCE_RESEARCH.md](08_COOPERATIVE_CPU_INFERENCE_RESEARCH.md) for the detailed comparison and gated test plan. Do not assume their implementations or transports are interchangeable.

## Android runtime references

- [llama.cpp Android build guide](https://github.com/ggml-org/llama.cpp/blob/master/docs/android.md): native runtime and build baseline.
- [Termux](https://termux.dev/): useful quick experiment environment before packaging an APK.
- [PocketLLM](https://github.com/Kimi-syl/PocketLLM): candidate reference for a phone-hosted OpenAI-compatible inference endpoint and mobile acceleration; verify current source, platform support and license before reuse.
- localhost.ai: Android lifecycle and pairing reference, not distributed model architecture.

## Personal agent and inference infrastructure systems

These projects were discussed as comparisons, not an exhaustive current feature audit. Evaluate exact versions and licenses before integration.

| Project | Relationship to Big Bertha |
|---|---|
| [OpenClaw](https://github.com/openclaw/openclaw) | Personal assistant and remote access; overlaps Gateway/Harness; potentially consumes Big Bertha inference rather than replacing hardware management |
| [Hermes Agent](https://github.com/NousResearch/hermes-agent) | Agent memory, skills, long-running workflow patterns; reference for Harness |
| [NanoClaw](https://github.com/nanocoai/nanoclaw) | Agent isolation and execution packaging reference; investigate actual sandbox boundary before reuse |
| [ZeroClaw](https://github.com/zeroclaw-labs/zeroclaw) | Lightweight always-on agent deployment; relevant to modest hardware |
| [GPUStack](https://github.com/gpustack/gpustack) | GPU inference scheduling and serving; closer comparison to Orchestration and multi-node inference management |
| [LocalAI](https://github.com/mudler/LocalAI) | Self-hosted inference, model lifecycle and worker routing; reference for standardized provider interface |

Big Bertha's distinction is the combination of separately owned remote access, agent execution, physical resource management and measured evidence. It need not compete directly with every agent platform. External agents can be consumers of standard APIs where compatible, and complementary storage/home services can remain external applications.

## Reference adoption rule

Borrow tested behavior, not whole projects by default. Document upstream license/revision, use a controlled experiment or conformance fixture, compare against current behavior, and keep ownership in the appropriate repository. Preserve Big Bertha's ordinary machine-local inference boundary, resource authority and separate Gateway remote policy. The dedicated cooperative CPU inference appliance described in 08 is a bounded research exception, not permission for arbitrary cross-machine splitting.

## Hardware and inference optimization (revision 3)

See [09_HARDWARE_AND_INFERENCE_OPTIMIZATION_RESEARCH.md](09_HARDWARE_AND_INFERENCE_OPTIMIZATION_RESEARCH.md) for GPU Unlock, TensorFold FITQ, the RDNA2 Strata fork, ExLlamaV3 and a source-linked audit of existing Benchmarking evidence. GPU Unlock is a boot-level Ampere experiment, not a replacement driver; TensorFold FITQ is a platform-specific inference/quantization reference. No new tests or deployments were performed.


## Basalt (revision 4)

[Basalt](https://github.com/jesdga95/basalt) — Blackwell-led runtime, explicit peer/split/pool modes, pooled session backing, reclaimable expert copies, phase-specific scheduling and model-specific conformance. Certain Ampere/Ada expert peers are supported in optional builds beside Blackwell; our current rig cannot run it directly. Full tensor mode is reserved, not implemented. See [document 10](10_BASALT_ARCHITECTURE_LESSONS.md) for the pinned source review and actionable lessons.
