# Big Bertha | Project index | 13 December 2026

## Pi working copy

Start in ~/big-bertha on pi-wifi. [Pi workspace](../README.md) and [live report](../RESULTS.md) are the working references for GPU projects 1 and 5 from December 13 onward. Earlier guidance about desktop ownership applies to the historical snapshot and cross-product documents. Check the latest dated campaign and live leases before scheduling another GPU load. For other active sessions check their current checkout before editing.


Start a chat in the GPU Rig folder and name one brief. The opening paragraph is a ready-to-use assignment. Update the owning brief and its results directory when a run changes the evidence. Keep the original handoff immutable.

| Order | Project | Next useful result | Shared resources |
|---|---|---|---|
| 1 | [Chat memory](01-chat-pool.md) | [RAM parking and GPU resume](../campaigns/20261213-resume/README.md) passed. [Active sharing](../campaigns/20261213-busy/README.md) passed. [Admission and scheduling](../REPORT-20261213.md) passed in the native fixture. Next integrate Gateway and native checkpoints | GPU rig |
| 2 | [Routing](02-routing.md) | Two simulated clients, expiry and exactly-once reconciliation | Gateway registry and Orchestration contracts |
| 3 | [Desktop](03-desktop.md) | Independent cloud-only desktop and mobile recovery | Separate Gateway profile |
| 4 | [CPU fleet](04-fleet.md) | Repeat the six-board 28 versus 56 shard comparison in reverse order | Orange Pi workers |
| 5 | [Research](05-research.md) | [74B rebalanced](../campaigns/20261213-bolt/README.md), complete remaining depth tests and audit actual draft activation | Schedule GPU and CPU windows with 1 and 4 |

Projects 2 and 3 can start without GPU time. Use distinct Gateway worktrees and coordinate any shared settings or rollout edits. Project 4 can run alongside 1 with independent workers. Avoid simultaneous storage benchmarks. Project 5 owns comparative performance. Project 1 owns allocation and lifecycle correctness.

## Current evidence

- [Five-layout screen](../campaigns/20261213-portability/README.md) passed on CUDA and mixed Vulkan placements. Six parked sessions per model, identical short workloads and three scheduling repeats per policy. Test another host and independent, longer requests before promotion.
- The [December 13 queue](results/chat-pool/night/experiment-register.csv) covers 102 scheduled cases and a separate pilot. 87 scheduled passes, 2 failures, 3 dependent skips and 10 unstarted. The passing pilot explains the extra pass in [timings](results/chat-pool/night/pi/comparison.csv). Both original profiles were restored at 07:36 MST. [Terminal receipt](results/chat-pool/night/pi/terminal.json) / [watchdog log](results/chat-pool/night/pi/checks.jsonl).
- Host cache beat a spare 1060 for Qwen27. The small pair favored the spare. Choose placement by tested model and workload. Read the [comparison and constraints](01-chat-pool.md) before changing defaults.
- The earlier CPU session verified seven-board work at 2.18 MB/s over a 15-minute window and interrupted-claim recovery. The opt-in startup check passed 53 tests in the fleet suite. Use one slot per healthy board, exclude 10 and 15 pending validation and monitor temperature during dispatch. The current six-board recommendation uses 28 shards and one slot per board. See [fleet findings](04-fleet.md).
- The original [v4 index](sources/00_README.md) plus ten source files match the Downloads ZIP byte for byte. SHA-256 0e2a697d477f08e1b472f7b65579ace7962be0d1a669cfba71ac350885b63314. Source 01 defines the common architecture, 02 belongs to chat, 03 to routing, 04 and 05 to desktop and home cloud, 06 to fleet, 08 and 09 to research. 07 and 10 are references linked from the owning briefs.

## Operating agreement

Gateway owns identity, offers, routes, approvals and conversations. Harness owns tool execution, task requirements and journals. Orchestration admits work and owns local hardware and runtime lifecycle. Benchmarking owns recipes, quality evidence and promotion. Store shared data independently of compute. Keep authority in the owning product. See the [shared contract](../cross%20repo%20communication%20contract.md) and [historical threads](../PLANNED_THREADS_REVIEW.md).

Read the [access guide](../RIG_START_HERE.md). Before a live run, inspect revisions and working changes on each involved host, then run `ssh pi-wifi 'python3 ~/llm-gateway/tools/rigctl.py status'`. Check active jobs, claims, ownership, guard and recovery state. The overnight job is finished. Recheck availability before any new claim. No permanent test reservation is implied.

Each receipt should identify the command, checkout and local changes, fixture, machine and device identity, expected result, measurements, timestamps, exit, cleanup, decision and next unresolved case. Preserve failed runs under their original IDs. Use a new ID for retries. Keep private details and secrets out of public repos.

## Initial checkout snapshot before the December 13 experiments

| Repo | Pi | Desktop |
|---|---|---|
| Gateway | 1e1cd5c, ahead 2 | 7bb611f |
| Orchestration | 69733e4, ahead 2 | 66a99ff, ahead 1 with local edits |
| Benchmarking | 500dc20 | 5ead388, local edits and checkpoint |
| Harness | 4baa8e5 | 2c21546, ahead 1 |

Ahead counts use local tracking refs. Inspect differences before syncing. Pi code already checks explicit node identity and trusted route origins. Gateway had one control client at inspection. The October two-rig runs predate this service.

## Source recovery

The clean Pi llama.cpp branch feature/independent-chat-bindings ended at 3376eb34e022e5b695be1b1b632057ff2375d77c. [Private format patch](3376eb34e.patch) contains its 18-file change. Restore in a fresh llama.cpp checkout at 1579b02545274244eb159d204218d8dfab37baf0 with git am and the absolute patch path. SHA-256 matched the Pi export and git apply --stat parsed it. Restore and build remain untested.


## Follow-up on December 13

[HTTP and depth results](../campaigns/20261213-depth/README.md) and [live rig discovery](../campaigns/20261213-discovery/README.md). The two-slot server passed concurrent streaming, disconnect and history replay. The small models passed through 32K. Connect the authenticated Gateway and native checkpoint path next.
