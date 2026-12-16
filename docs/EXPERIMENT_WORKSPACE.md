# Experiment workspace

Start in this checkout. Benchmarking owns the recipes, reusable measurements, comparisons and reviewed results. Use the [runner guide](../TEST_RUNNER_GUIDE.md), [inference research brief](INFERENCE_RESEARCH.md) and [chat-pool measurements](../results/runtime_experiments/chat_pool_20261213/README.md).

On the Pi, results/local is a local link to /mnt/shared/experiments/benchmarking on the external drive. Check the mount before writing. Store raw logs, models, host snapshots, private operator files and large receipts outside Git. For a new experiment, use a fresh dated run ID. Promote reproducible definitions and reviewed evidence to this repository. Never commit a live controller claim or copy an old machine's device ordinals into a new deployment.

    cd ~/benchmarking
    mountpoint -q /mnt/shared && readlink -e results/local
    git status -sb
    python3 -B results/runtime_experiments/chat_pool_20261213/verify.py

## Hardware planning

Use the [home infrastructure plan](hardware_upgrades.md) for the measured
storage baseline, modular drive bank, network options and future EPYC server.
The [implementation order](hardware_upgrades.md#implementation-order) puts
storage and recovery first. The older GPU and Threadripper proposals are
linked under the combined server design. Keep historical USD prices separate
from the current CAD planning estimates.

## Pi and desktop workflow

Work in the four Pi checkouts. Run experiments and tests there, commit in
the owning checkout, review the outgoing history and push to its GitHub
origin. The desktop GPU Rig folder is a connection point and optional local
mirror. Pull from GitHub only when a desktop copy is needed. Never publish
a stale desktop worktree over current Pi history.

From the desktop GPU Rig folder, use `git -C llm-harness status -sb` before
`git -C llm-harness pull --ff-only`. Substitute the desired checkout.
If local work is present or histories diverge, preserve it and compare
first. Keep private profiles, keys, local results and archives out of Git.
The archived Windows brief paths are historical. Use this map from the Pi.

## Five active projects

Use this map for new sessions. The December 12 briefs in the archive preserve
the original questions. Update the linked owner documents as evidence changes.

| Project | Latest result | Next useful work |
|---|---|---|
| 1 ? [Chat memory](https://github.com/bigbertharig/llm_orchestration/blob/main/docs/CHAT_MEMORY.md) | Two warm models served eight workers. CUDA order is pinned and mixed CUDA/Vulkan placements check actual buffers with and without host layers. Both workers recovered after cancellation. | Repeat under memory pressure on another rig. Parking remains paused. |
| 2 ? [Routing](https://github.com/bigbertharig/llm-gateway/blob/main/docs/NODE_ROUTING.md) | Live cloud-parent delegation reached a local child. Harness now supports structured results. | Exercise two nodes with the same model, expiry, retry and stable ownership. |
| 3 ? [Desktop access](https://github.com/bigbertharig/llm-gateway/blob/main/docs/DESKTOP_ACCESS.md) | Per-user profiles and opt-in mobile routing are implemented. | Verify isolated desktop startup and recovery before enabling a second dashboard. |
| 4 ? [CPU fleet](https://github.com/bigbertharig/llm-gateway/blob/main/docs/CPU_FLEET.md) | [CPU and GPU rankings](../results/runtime_experiments/cpu_decode_20261213/README.md) include sequential, paired and four-way inference. Six boards ran 14B at 0.206 tok/s and passed follow-up chat. Exclude 15 and 16. | Repeat under sustained cooling and compare a single host on identical histories. |
| 5 ? [Inference research](INFERENCE_RESEARCH.md) | [Two model pairs compared](../results/runtime_experiments/dual_workers_20261213/README.md). Equal slot occupancy slowed both pairs at width eight. | [Selective dispatch](../results/runtime_experiments/mixed_workers_20261213/README.md) helped two of three matched mixes. [Source reviews](../results/runtime_experiments/worker_reviews_20261214/README.md) found a shared error. Measure retry cost and evidence quality on unseen claims. |

For a new GPU host, start with [Orchestration alone](https://github.com/bigbertharig/llm_orchestration/blob/main/docs/NEW_GPU_RIG.md).
For local child behavior use [Harness](https://github.com/bigbertharig/llm-harness/blob/main/docs/HARNESS_FRAMEWORK.md).
Keep independent CPU and GPU work separate and coordinate shared storage load.

### Credits and update sources

Use the owning register for [Benchmarking](../EXTERNAL_REPOS.md),
[Orchestration](https://github.com/bigbertharig/llm_orchestration/blob/main/EXTERNAL_REPOS.md),
[Gateway](https://github.com/bigbertharig/llm-gateway/blob/main/EXTERNAL_REPOS.md)
or [Harness](https://github.com/bigbertharig/llm-harness/blob/main/EXTERNAL_REPOS.md).
The [source register](../EXTERNAL_REPOS.md) and [research notes](INFERENCE_RESEARCH.md)
explain the early design choices. A new dependency or borrowed design needs
a credit, canonical source and role. For imported code add its exact revision,
paths, notices and local modifications. Preserve the upstream attribution in
the owning repo even when another repo runs the experiments.

## Owning documents on the Pi

| Work | Edit |
|---|---|
| Benchmarks, cross-model comparisons, server versus swarm studies | ~/benchmarking/docs/INFERENCE_RESEARCH.md |
| Model lifecycle, GPU inventory, reservations and chat state | ~/llm_orchestration/docs/CHAT_MEMORY.md |
| Trusted origins and routing | ~/llm-gateway/docs/NODE_ROUTING.md |
| Standalone dashboard and mobile access | ~/llm-gateway/docs/DESKTOP_ACCESS.md |
| Worker admission and fleet operating decisions | ~/llm-gateway/docs/CPU_FLEET.md |
| Tool fixtures, journals and safe replay | ~/llm-harness/docs/HARNESS_FRAMEWORK.md |

Each product remains independently usable. The four checkouts are the only working repositories. No new Git initialization is needed for an experiment.

## From a measurement to a placement decision

1. Benchmarking owns the experiment. Compare the existing policy with a
   candidate using identical inputs, alternate the order, and measure the
   complete user operation. Check token or answer quality, memory release,
   service restoration and tail latency. Keep failed and inconclusive cases.
2. Benchmarking publishes reviewed observations. For a reusable profile, bind
   results to a verified inventory generation, card topology, model artifact,
   engine build and flags, concurrency, occupied context and output budget.
   Keep identifiers such as local card numbers scoped to the original run.
3. Orchestration evaluates eligible local placements. Replay those observations
   offline first. Leave the current policy in place on missing data, regressions
   or disagreement. Before enabling a change, compare predicted and observed
   outcomes on independent workloads, check headroom, validate failure recovery,
   and keep a rollback path. A benchmark result can never grant a reservation.
4. Gateway selects a trusted node and owns authentication, routing, affinity
   and conversation history. Test Gateway if an optimization changes advertised
   capacity, endpoint identity, queueing, cancellation, retries or continuity.
   Harness owns task execution, tool calls, approvals and the run journal.
   Test Harness if an interrupted turn could lose progress or repeat a tool call.
   A placement-only change should keep both interfaces stable.

The [matched re-parking study](../results/runtime_experiments/gpu_replay_20261213/repark/README.md)
illustrates the handoff. Benchmarking can validate its data independently.
Passing a local Orchestration checkout to the verifier adds an optional offline
comparison. Production services do not need the experiment checkout.

## December 13 evidence

The original study history, host logs and raw receipts are retained privately. Public summaries use anonymized device labels and illustrative paths. Original hashes identify the private inputs and may differ from sanitized files.

Store new raw evidence under ignored results/local/ and review summaries before sharing.

Historical compressed logs are held privately. Device labels such as
GPU-fixture-01 preserve comparisons within this export. Paths and network
addresses in historical examples are illustrative. Recheck model paths,
worker aliases, mounts and inventory before reusing a campaign.
