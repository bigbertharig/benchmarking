# Matched 64K placement measurements

The 3090 Ti is GPU 0. The added GTX 1060 6 GB cards are GPUs 1, 4, 5 and 6.
Each cell shows aggregate decode tokens per second and, for splits, the percentage of solo speed retained.
Each placement has two uncached requests with 63,488 input tokens and 2,048 generated tokens.
The runtime flagged the exact window boundary. Both counts were verified for every request.
Rate is total generated tokens divided by total decode seconds. Prompt processing and load time are excluded.

| Model | Family | Solo | +1 | +2 | +3 | +4 |
|---|---|---:|---:|---:|---:|---:|
| gemma-4:26b-a4b | moe | 96.02 | 37.49 (39.0%) | failed load | 25.37 (26.4%) | — |
| gemma-4:31b | dense | 24.96 | 12.69 (50.8%) | — | 6.14 (24.6%) | — |
| qwen3.6:35b-a3b-xl | moe | 102.82 | 42.01 (40.9%) | 34.01 (33.1%) | 28.77 (28.0%) | 24.82 (24.1%) |
| qwen3.8:27b | dense | 31.86 | 16.26 (51.0%) | 12.05 (37.8%) | 9.84 (30.9%) | 8.81 (27.7%) |

The Qwen measurements now cover every mixed placement from zero through four
added GTX 1060 6 GB cards. Measured model memory outside the 3090 Ti was
17.8%, 29.9%, 37.1% and 44.4% for Qwen 3.6, and 18.6%, 29.7%, 38.0% and
43.7% for Qwen 3.8. The two trials at every new successful placement agreed
within 0.4% in decode rate.

![Speed retained by weight placement](placements.svg)

The Pi rebooted during the first Gemma 31B three-extra-card trial.
The rig continued inference, both requests completed, and lease release was verified.

Gemma 26B at +2 passed fit planning, but llama.cpp did not finish launching
within the managed 15-minute window. Orchestration released the lease and the
rig returned to seven free GPUs. The five-card slow pool without the 3090 Ti
was also tested with Qwen 3.6, but its imported profile permits only 8K on that
placement. Orchestration correctly refused the requested 64K run. Both failed
receipts are retained beside the successful measurements and are excluded
from reviewed runtime metrics.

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
Card count and offloaded weight fraction still change together. The new intermediate
points make the relationship much clearer, but they do not isolate card count,
weight fraction, link topology or architecture as independent causes.
Keep both trials of a placement together when fitting, and validate on unseen models.
