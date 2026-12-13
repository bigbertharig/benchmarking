# Big Bertha — architecture and engineering direction

**Date:** 2026-12-12  
**Status:** Discussion decisions and design direction; reconcile against the working tree before implementation.

## Core concept

Big Bertha began as an attempt to approximate a unified-memory inference machine using affordable discrete GPUs, system RAM and storage. Its economic target is roughly 50–100 GB of aggregate VRAM for less than $10,000 (target budget stated in discussion; not a priced or guaranteed configuration). Accept some loss in per-token speed in return for much greater capacity and incremental upgradeability. The software should discover the hardware and make efficient placement decisions rather than require users to manually manage every card.

This has grown into a broader architecture: a privately operated, expandable computing environment. Cheap hardware is the entry point, not a permanent constraint. A future Mac Studio, conventional server or other accelerator joins the environment instead of replacing existing equipment.

> Big Bertha never has a final hardware configuration.

The design has no intentionally fixed node-count ceiling. Actual capacity is limited by networking, scheduler throughput, storage, power, reliability and software scale; measure those limits rather than promise unlimited scalability.

## Architectural principles

- Pool and coordinate physical resources **within a machine**. Coordinate complete workloads **across machines**.
- Normal Orchestration runtimes remain machine-local; do not split models across ordinary fleet nodes, phones, Macs or GPU rigs using llama.cpp RPC. **Research exception:** a dedicated cooperative CPU inference appliance may internally shard a model across its own reserved nodes and present one self-contained inference resource to Gateway. This is a proposed experimental runtime, not supported fleet-wide model splitting. See [08](08_COOPERATIVE_CPU_INFERENCE_RESEARCH.md).
- Separate model binding (persistent weights) from chat binding (independent mutable state and context allocation). Shared spare-card allocation is the current experimental goal, not a completed feature.
- Hardware configurations are discovered, not predefined. Support mixed NVIDIA/AMD within the Linux machine, CPU-only execution where supported, and independent Apple/Android implementations.
- Unify the communications, not the physical hardware. Each implementation advertises capabilities and typed refusals rather than pretending every device supports the same operations.
- Modularize storage, compute, networking and applications. Allow components to be independently replaced or upgraded.
- Preserve knowledge/intelligence separation: data remains in its owning service or storage, while AI models and agent engines remain replaceable consumers.
- Use measured workload evidence to choose suitable compute. Optimize useful work per cost and energy, not just peak decode speed. Deterministic software should perform deterministic work when practical.

## Existing four-repository ownership

| Repository | Responsibility |
|---|---|
| [llm-gateway](https://github.com/bigbertharig/llm-gateway) | User interfaces, remote ingress, identities/accounts, conversations, operator policy, cross-machine scheduling, service selection and routing |
| [llm-harness](https://github.com/bigbertharig/llm-harness) | Agent loops, MCP, logical tools, grants, context, delegation, execution journals, recovery and receipts |
| [llm_orchestration](https://github.com/bigbertharig/llm_orchestration) | Machine-local discovery, model offers, fit, placement, reservations, lifecycle, hardware safety and recovery |
| [benchmarking](https://github.com/bigbertharig/benchmarking) | Reproducible measurements of models, runtimes, tools and hardware; optional evidence supplied to other systems |

Gateway can operate cloud-only without Orchestration. Harness can consume configured providers. Orchestration can operate standalone through its CLI/API. Benchmarking evidence is not live admission authority.

## Target topology (logical, not a network trust diagram)

```text
Phone / laptop / desktop / external application
                     |
                  Gateway
              /      |       \
      Cloud models   Harness   Fleet routing
                     |             |
            logical tools         +-- Linux Orchestration: mixed GPU rig
                     |             +-- Linux Orchestration: CPU/GPU server
                     |             +-- macOS Orchestration: unified memory
                     |             +-- Android Orchestration: mobile node
                     |             +-- CPU worker pods: deterministic tasks
                     |             +-- Cooperative CPU inference appliance (research only)
                     |
           NAS / knowledge / application APIs

Benchmarking supplies optional measured evidence to the relevant owners.
```

A physical node may host multiple roles, but each resource needs an authoritative owner. Do not let different controllers independently admit overlapping work against the same resource. Cross-machine model routing is planned in the published docs; see the portability handoff for the implementation gap.

## Native and software-defined capacity

| Resource | Native high-capacity machine | Software-defined alternative |
|---|---|---|
| Accelerator inference | Unified-memory system | Discrete mixed-GPU rig with explicit placement |
| CPU inference | High-RAM server | Dedicated cooperative CPU tensor-sharded appliance (research) |
| Deterministic processing | Multicore/high-RAM server | Independent CPU shards scheduled across worker pods |
| Storage | Local high-capacity drives | Network storage pools |

The common property is interchangeable logical resources, not interchangeable physical memory addresses. Independent CPU jobs are not distributed inference; both can use the same physical pod inventory subject to mutually enforced resource admission. The cooperative appliance owns its internal membership and synchronization; Gateway routes complete requests.

## Application layer

Big Bertha is infrastructure, not a replacement for every application. Home Assistant, NAS software, media servers, knowledge systems, Git hosting and other services retain their own responsibility and keep working when AI is unavailable. AI can combine data and call authorized tools across them. Public-hosted projects must be isolated from private storage, compute control and household devices.

## Sources / cross-checks

- [Gateway architecture](https://github.com/bigbertharig/llm-gateway/blob/main/ARCHITECTURE.md)
- [Orchestration control plane](https://github.com/bigbertharig/llm_orchestration/blob/main/docs/CONTROL_PLANE.md)
- [Harness framework](https://github.com/bigbertharig/llm-harness/blob/main/docs/HARNESS_FRAMEWORK.md)
- [Logical tool variants](https://github.com/bigbertharig/llm-harness/blob/main/docs/TOOL_EXECUTION_VARIANTS.md)
- [Benchmarking](https://github.com/bigbertharig/benchmarking)
