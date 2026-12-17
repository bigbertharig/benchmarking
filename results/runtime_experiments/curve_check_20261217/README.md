# Matched 64K placement measurements

The 3090 Ti is GPU 0. The added GTX 1060 6 GB cards are GPU 1 or GPUs 1, 4 and 5.
Each cell shows aggregate decode tokens per second and, for splits, the percentage of solo speed retained.
Each placement has two uncached requests with 63,488 input tokens and 2,048 generated tokens.
The runtime flagged the exact window boundary. Both counts were verified for every request.
Rate is total generated tokens divided by total decode seconds. Prompt processing and load time are excluded.

| Model | Family | Solo | +1 GTX 1060 | +3 GTX 1060 | Model memory off 3090 Ti (+1 / +3) |
|---|---|---:|---:|---:|---:|
| gemma-4:26b-a4b | moe | 96.02 | 37.49 (39.0%) | 25.37 (26.4%) | 17.7% / 36.5% |
| gemma-4:31b | dense | 24.96 | 12.69 (50.8%) | 6.14 (24.6%) | 16.1% / 36.5% |
| qwen3.6:35b-a3b-xl | moe | 102.82 | 42.01 (40.9%) | 28.77 (28.0%) | 17.8% / 37.1% |
| qwen3.8:27b | dense | 31.86 | 16.26 (51.0%) | 9.84 (30.9%) | 18.6% / 38.0% |

![Speed retained by weight placement](placements.svg)

The Pi rebooted during the first Gemma 31B three-extra-card trial.
The rig continued inference, both requests completed, and lease release was verified.

Qwen 3.8 uses the interactive profile. The other models use default.
Three solo controls come from the same day's speed64_20261217 run.
Gemma 31B was measured solo here. Each comparison matched the model,
profile digest, runtime image, microbatch, workload, trial and tokenized input hash.

[Trial CSV](points.csv) is a snapshot of all reviewed measurements, including
earlier solo and GTX 1070 runs. Filter by the four model IDs above for this comparison.
Rebuild from the Benchmarking root with `python3 scripts/active/runtime_metrics.py --csv`.
The receipt column is relative to `results/runtime_experiments/`.
[predictions.json](predictions.json) preserves the initial four estimates before
the matrix expanded. Null speeds indicate a pending solo measurement at that time.

These are speed measurements for one slot, with the manager choosing layer splits.
Card count and offloaded weight fraction change together. Separate those variables
in follow-up experiments before interpreting either as the cause of the slowdown.
Keep both trials of a placement together when fitting, and validate on unseen models.
