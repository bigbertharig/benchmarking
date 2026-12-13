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

## December 13 evidence

All ten study commits through 443b2a6 are ancestors of Benchmarking master via f8f89d4. The exact tracked tree is frozen in archive/experiments/20261213. Earlier start guides, instructions to commit there and machine-specific runners are historical. Do not run the old Windows collector. Use git show 443b2a6:PRODUCT_REVISIONS_20261213.json for the first product handoff.

The raw evidence tree is results/local/20261213 on the Pi, visible to the rig under /mnt/shared/experiments/benchmarking/20261213. Earlier paths remain aliases for dated receipts. Keep new work out of that directory. To check the original source tree, compare git rev-parse 443b2a6^{tree} with git rev-parse f8f89d4:archive/experiments/20261213.
