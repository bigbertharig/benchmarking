# Ternary Bonsai 2.5 27B Phase 9 qualification

This campaign evaluates `ternary-bonsai-2.5:27b` after its Gate 8
qualification. Phase 9 branches are independent exploratory qualifications;
none changes the Gate 8 readiness decision.

## 9A: standardized intelligence

The comparable finalist matrix ran on the RTX 3090 Ti with 64K context and
the pinned `llama-runtime:b12977` runtime. The two earlier campaign attempts
were stopped deliberately: one expanded beyond the established finalist
sample counts, and one used secondary GPUs that made completion impractical.
Neither partial attempt contributes a published score.

| Benchmark | Score | Sample count |
|---|---:|---:|
| GSM8K | 90.00% | 50 |
| BBH | 88.96% flexible / 86.59% strict | 1,350 |
| DROP | 74.00% flexible / 70.36 F1 / 68.00 EM | 50 |
| MMLU-Pro | 72.14% | 280 |
| IFEval | 86.00% prompt-strict / 90.79% instruction-strict | 50 |
| HumanEval+ | 88.41% | 164 |
| MBPP+ | 76.72% | 378 |

The immutable per-case records are in
`../../model_benchmark_records.jsonl`; the derived scoreboard and methodology
history preserve the selected comparable values and all alternate metrics.

## 9B: concurrent chat capacity

All valid cases use one RTX 3090 Ti and independently verify near-end recall.
The 262K runtime allocation is aggregate slot capacity, not a claim that a
single 262K chat passed Gate 8 depth validation.

| Configuration | Status | Receipt |
|---|---|---|
| 2 x 64K | Passed | `slots_2x64k_r4.json` |
| 4 x 64K | Passed | `slots_4x64k_r3.json` |
| 2 x 128K | Passed | `slots_128k_r2.json` |

The original receipts document the pre-review context-limit rejection. The
combined 64K receipt later failed only because another scheduled job acquired
GPU0 between its successful 2-slot case and its 4-slot case; it is retained as
scheduler evidence rather than represented as a failed model result.

## 9C: fixed 64K throughput

`speed64_r4.json` contains three independent fixed-workload trials on the RTX
3090 Ti: 63,488 input tokens and 2,048 generated tokens per trial.

- Mean decode: **45.64 tok/s**
- Mean prefill: **1,159.28 tok/s**
- Individual decode rates: 45.69, 45.62, and 45.61 tok/s
- Cleanup: passed

## 9D: Harness repository research

`repository_v2.json` is the sanitized reviewed receipt for the high-freedom
64K research-v2 policy. It pins the research implementation, scorer, private
fixture identity, tool policy, model load, and cleanup while excluding private
answers and repository contents.

| Metric | Result |
|---|---:|
| Tasks accepted | 24/24 |
| Correct answers | 23/24 |
| Required evidence found | 19/24 |
| Fully grounded | 15/24 |
| Output/context cutoffs | 0 |
| Total request time | 741.53 s |

This score belongs to comparison group
`harness_26930d3_64k_research_v2_24`. It must not be ranked directly against
the older five-round Harness group; other finalists need a research-v2 rerun
for that comparison.
