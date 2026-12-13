# Experiment workspace

Start in this checkout. Benchmarking owns the recipes, reusable measurements, comparisons and reviewed results. Use the [runner guide](../TEST_RUNNER_GUIDE.md), [inference research brief](INFERENCE_RESEARCH.md) and [chat-pool measurements](../results/runtime_experiments/chat_pool_20261213/README.md).

On the Pi, results/local is a local link to /media/bryan/shared/experiments/benchmarking on the external drive. Check the mount before writing. Store raw logs, models, host snapshots, private operator files and large receipts outside Git. For a new experiment, use a fresh dated run ID. Promote reproducible definitions and reviewed evidence to this repository. Never commit a live controller claim or copy an old machine's device ordinals into a new deployment.

    cd ~/benchmarking
    mountpoint -q /media/bryan/shared && readlink -e results/local
    git status -sb
    python3 -B results/runtime_experiments/chat_pool_20261213/verify.py

## Owning documents on the Pi

| Work | Edit |
|---|---|
| Benchmarks, cross-model comparisons, server versus swarm studies | ~/benchmarking/docs/INFERENCE_RESEARCH.md |
| Model lifecycle, GPU inventory, reservations and chat state | ~/llm_orchestration/docs/CHAT_MEMORY.md |
| Trusted origins and routing | ~/llm-gateway/docs/NODE_ROUTING.md |
| Standalone dashboard and mobile access | ~/llm-gateway/docs/DESKTOP_ACCESS.md |
| Worker admission and fleet operating decisions | ~/llm-gateway/docs/CPU_FLEET.md |
| Tool fixtures, journals and safe replay | ~/llm-harness/docs/REMOTE_SESSIONS_DESIGN.md |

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

All ten study commits through 443b2a6 are ancestors of Benchmarking master via f8f89d4. The exact tracked tree is frozen in archive/experiments/20261213. Earlier start guides, instructions to commit there and machine-specific runners are historical. Do not run the old Windows collector. Use git show 443b2a6:PRODUCT_REVISIONS_20261213.json for the first product handoff.

The raw evidence tree is results/local/20261213 on the Pi, visible to the rig under /mnt/shared/experiments/benchmarking/20261213. Earlier paths remain aliases for dated receipts. Keep new work out of that directory. To check the original source tree, compare git rev-parse 443b2a6^{tree} with git rev-parse f8f89d4:archive/experiments/20261213.
