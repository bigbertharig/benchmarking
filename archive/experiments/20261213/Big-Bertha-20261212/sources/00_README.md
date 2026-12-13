# Big Bertha — engineering discussion handoff

**Discussion date:** 2026-12-12  
**Purpose:** Transfer the architectural decisions, implementation observations, experiment priorities and infrastructure ideas from the discussion to the working machines. These are proposed handoff notes, not changes to the existing repositories or confirmation that any new work has been deployed.

## Read in this order

| File | Subject | Suggested destination / owner |
|---|---|---|
| [01_ARCHITECTURE_DIRECTION.md](01_ARCHITECTURE_DIRECTION.md) | Modular private cloud, machine boundaries and product ownership | Cross-project architecture / Gateway |
| [02_DYNAMIC_CHAT_MEMORY_POOL.md](02_DYNAMIC_CHAT_MEMORY_POOL.md) | Independent model/chat bindings, shared spare GPU capacity, code findings and test plan | Orchestration + Benchmarking |
| [03_MULTI_NODE_AND_PLATFORM_PORTABILITY.md](03_MULTI_NODE_AND_PLATFORM_PORTABILITY.md) | Multi-node routing, Linux, Apple, Android, repository boundaries | Gateway + Orchestration |
| [04_DESKTOP_GATEWAY_REMOTE_ACCESS.md](04_DESKTOP_GATEWAY_REMOTE_ACCESS.md) | Independent cloud-only desktop Gateway and second mobile dashboard | Gateway |
| [05_HOME_CLOUD_INFRASTRUCTURE.md](05_HOME_CLOUD_INFRASTRUCTURE.md) | NAS, networking, home server, smart home and mini-racks | Infrastructure / operations notes |
| [06_CPU_CLUSTER_APPLICATIONS.md](06_CPU_CLUSTER_APPLICATIONS.md) | Existing Orange Pi appliance, fleet work and potential applications | Gateway + Harness / business brainstorming |
| [07_EXTERNAL_PROJECT_REFERENCES.md](07_EXTERNAL_PROJECT_REFERENCES.md) | Localhost.ai, remote agent systems, Carillon and useful upstream references | Cross-project research notes |
| [08_COOPERATIVE_CPU_INFERENCE_RESEARCH.md](08_COOPERATIVE_CPU_INFERENCE_RESEARCH.md) | Self-contained CPU tensor-sharded appliance; Carillon, m10dis and existing evidence; ARM/network/memory experiment gates | Benchmarking first; Gateway integration later |
| [09_HARDWARE_AND_INFERENCE_OPTIMIZATION_RESEARCH.md](09_HARDWARE_AND_INFERENCE_OPTIMIZATION_RESEARCH.md) | GPU Unlock, TensorFold FITQ, Strata RDNA2, ExLlamaV3 and audit of existing runtime experiments | Benchmarking + Orchestration |
| [10_BASALT_ARCHITECTURE_LESSONS.md](10_BASALT_ARCHITECTURE_LESSONS.md) | Basalt source review: explicit placement modes, pooled chat state, revocable expert copies and per-phase scheduling | Benchmarking + Orchestration / Gateway |

**Revision 4 (2026-12-12):** adds Basalt as an architectural reference; extends existing experiment lanes without changing priorities or adopting a runtime.

**Revision 3 (2026-12-12):** adds the hardware and inference optimization audit and proposed test queue. No new hardware tests or installations. See document 09.

**Revision 2 (2026-12-12):** adds cooperative CPU inference as an explicitly isolated research exception to the ordinary machine-local inference rule. No cross-machine splitting for normal Orchestration nodes, phones, Macs or GPU rigs. See document 08.

## Immediate handoff priorities

1. Recover local access to the Pi; do not weaken the intended remote access policy simply to work around the lockout.
2. Verify local Git state and preserve the unpublished llama.cpp independent-chat prototype (recorded local commit `3376eb34e` on `feature/independent-chat-bindings`) in an appropriate controlled repository or reproducible patch. The experiment receipts are already published; do not confuse them with a source backup.
3. Continue the two-model shared spare-card experiment in `02_DYNAMIC_CHAT_MEMORY_POOL.md`.
4. Recheck two Orchestration instances using the current control protocol; earlier desktop/rig tests are documented but predate the extracted service.
5. Set up the separate cloud-only desktop Gateway and private mobile dashboard without altering the original Pi deployment.
6. Test the borrowed Macs as independent inference nodes; identify Intel versus Apple Silicon first. Consider Android after the platform contract is stable.
7. Add the cooperative CPU-inference research lane when resources permit: ARM build, collective latency, memory screen and small-model comparison first. This does not block existing chat-pool or portability work.

8. Review document 09 for optimization experiments; preserve the existing chat-pool and portability priorities. Test boot-level GPU Unlock only with physical recovery access.

## Status vocabulary

- **Recorded:** present in a repository or user-confirmed discussion fact.
- **Tested:** repository describes a completed experiment; this handoff did not rerun it.
- **Proposed:** desired behavior, implementation direction or future experiment.
- **Unknown:** insufficient evidence, unpublished source, or no live access.

The repository observations refer to the GitHub default branches and documents inspected during the discussion. The Pi was unavailable remotely by the end of the discussion. No new runtime tests, deployments, Git commits or security policy changes were made as part of these notes.
