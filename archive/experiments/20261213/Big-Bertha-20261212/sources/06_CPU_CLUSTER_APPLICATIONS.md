# CPU clusters — existing appliance and application ideas

**Date:** 2026-12-12  
**Status:** Existing hardware standardized; scheduler and analyzer pilot demonstrated; additional applications are brainstorming.  
**Owner:** Gateway + Harness for engineering; business team owns marketing and customer validation.

## Existing eight-node appliance (user-confirmed)

The original hardware is the Skycoin-era eight-board stack. It is already physically standardized; do not treat a new enclosure, PSU or switch as a prerequisite to using or selling it. The available inventory may contain hundreds of boards and existing switches, wiring and PSUs; actual inventory is not yet counted in this handoff.

- Eight Orange Pi Prime boards; Allwinner H5, four Cortex-A53 cores each, 2 GB RAM per board, gigabit Ethernet, no native PoE. This is 32 CPU cores and 16 GB of distributed RAM per pod, not one shared-memory machine.
- Two five-port gigabit switches, each serving four boards and an uplink. Existing external connections: one power plug and two Ethernet cables. The aggregate uplink capacity can be up to 2 Gbps across the two groups, not a single 2 Gbps link for every node.
- Centralized 5 V power for the boards, existing separate switch supply/conversion. Original article describes a Mean Well LRS-150F-5 and 64 GB microSD per board. Confirm actual deployed cards and PSU ratings where needed; the nameplate is not measured consumption.
- Physical standardization is complete. Preserve the existing module. Multiple pods may be combined, independently deployed at customer sites, or used individually; the inventory is not intended to become one enormous swarm by default.

Original build reference confirmed by user: [DIY Skycoin Miner Build Guide](https://medium.com/@spencerdaemore/diy-skycoin-miner-build-guide-b9ba9aaf77ac); [accompanying video supplied by user](https://youtu.be/DybSK8WJiXE). The article is the recorded source for original configuration, not a substitute for inspecting the actual units.

## Existing internal use cases

1. **GitHub Analyzer:** code/repository indexing, language facts, static analysis, evidence and model synthesis. CPU workers handle deterministic shards. This is the principal demonstrated vertical workload.
2. **Authorized security analysis / penetration testing:** user reports an internal workflow using ARTEX. The actual integration was not inspected and may be private. Public vision notes mention ARTEX as a reference, not proof of the private implementation. Restrict all assessment to explicitly authorized assets, scope, rates, approvals and logs; worker parallelism must not expand authority.

## What has already been built

The [CPU worker cluster vision](https://github.com/bigbertharig/llm-gateway/blob/main/docs/CPU_WORKER_CLUSTER_VISION.md) identifies research libraries, observatories, testing, file processing, scientific computing, edge services, network monitoring and specialized accelerators.

The [fleet scheduler bringup](https://github.com/bigbertharig/llm-gateway/blob/main/docs/FLEET_SCHEDULER_BRINGUP_20261202.md) documents an opt-in SQLite job queue, worker heartbeats, capability matching, claims/renewal/reassignment, idempotency, rejection of stale completions, telemetry, and adaptive concurrency. It was tested on two physical CPU workers; no general-purpose persistent agent on every Pi was demonstrated by the initial probe.

The December 8 analyzer experiment on one worker processed 14 language-fact shards at one and two admitted slots:

| Slots | Estimated aggregate source bytes/s | Result |
|---|---:|---|
| 1 | 160,434 | 18,504 facts |
| 2 | 289,498 | 18,504 facts |

The adaptive run selected two slots from historical measurements. All three runs produced byte-identical merged JSON. This is about 1.80× throughput for that workload/node, not a general per-node performance constant or evidence of eight-node linear scaling. The current [analyzer swarm runner](https://github.com/bigbertharig/llm-gateway/blob/main/tools/run_analyzer_swarm.py) supports repository index and language-fact shards. An eight-node sustained-load and customer deployment benchmark remains to be confirmed.

## External application ideas (not market validation)

| Application | Suitable CPU work | Potential users |
|---|---|---|
| Continuous research library / observatory | Fetch admitted sources, detect revisions, hash, clean, extract metadata, validate links | Researchers, GIS teams, nonprofits, businesses |
| Document indexing and processing | Independent file parsing, deduplication, classification preparation, indexing | Archives, knowledge centers, consultancies |
| Software test farm | Parallel independent tests and ARM builds | Developers and education |
| Infrastructure monitoring | Health checks, certificate expiry, authorized configuration validation | IT teams, home cloud operators |
| Geospatial data processing | Independent data validation, transformation and source monitoring | GIS companies and research teams |
| Scientific parameter sweeps | Small independent trials, simulations that fit each board | Labs, schools |
| Distributed sensors / edge services | Telemetry, local event processing, DNS, queues and caching | Smart homes, agriculture, small businesses |
| Private AI support | Deterministic tool calls, preprocessing, agent-support tasks | Local AI and business second-brain deployments |
| Distributed computing education | Real multi-node Linux scheduling, reliability and network exercises | Schools, universities, homelabs |

Favor workloads with small independent shards, resumable steps, compact data movement and predictable memory requirements. Some browser automation, heavy OCR, GPU-centric work and large individual workloads are a poor fit for 2 GB boards. Avoid ordinary cross-machine LLM layer RPC as a default workload. A dedicated cooperative tensor-sharded CPU inference appliance is now an explicit research candidate, separate from independent deterministic worker scheduling; see [08](08_COOPERATIVE_CPU_INFERENCE_RESEARCH.md). Search-provider quotas are shared and must not be multiplied across workers. The Harness research design separates URL discovery, admitted fetch, and local processing; local processing is the natural high-fan-out stage.

## Optional cooperative inference mode (research)

The existing eight-node appliance may eventually offer two modes: independent jobs or cooperative inference. Multiple standardized pods could be reserved together as a self-contained inference resource. Gateway must not independently schedule deterministic work into a reserved ring unless the ring owner explicitly exposes safe spare capacity; start with exclusive pod membership. No changes to the physical design are prerequisites. The current Carillon 35B configuration does not fit 2 GB Orange Pis; smaller MoE/ARM experiments and real LAN measurements must precede any customer claim.

## Platform rather than business plan

User is focused on technology; business colleagues handle positioning, sales and validation. The desired offering can be the complete Big Bertha package, not only the existing CPU stack: Gateway, Harness, Orchestration, Benchmarking, optional GPU/CPU compute, storage and networking. Different customers may start with different subsets, using the same contracts and expanding later. A customer without GPU hardware can run cloud-only Gateway; a CPU pod customer can use deterministic workloads without local LLM inference.

Do not create separate codebases for every marketed application. Logical tools can have validated `cpu_single`, `cpu_swarm`, `llm`, or `gpu_script` variants, chosen by workload, evidence, available capacity and policy. The software should expose stable application contracts and report the implementation used. Use the measured scheduler to improve concurrency, not speculative core-count marketing.

## Sources

- [Logical execution variants](https://github.com/bigbertharig/llm-harness/blob/main/docs/TOOL_EXECUTION_VARIANTS.md)
- [Search/research direction](https://github.com/bigbertharig/llm-harness/blob/main/docs/SEARCH_RESEARCH_TOOL_DIRECTION.md)
- [Harness upgrade roadmap](https://github.com/bigbertharig/llm-harness/blob/main/docs/HARNESS_UPGRADE_ROADMAP.md)
- [Gateway work organization](https://github.com/bigbertharig/llm-gateway/blob/main/docs/WORK_ORGANIZATION_DIRECTION.md)
