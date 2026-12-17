# Finalists and capacity checks, December 17, 2026

The four finalists come from GitHub Analyzer’s December 16
`experiments/finalist120-gAYyB0.md`. Qwen3.8 is the 27B finalist. K2 Horizon
is the 36B MoE. Nemo was the fifth candidate in Review40. Ministral is a
small control. All six have active baseline profiles.

| Model ID | Finalist120 first pass | Approved single-chat limit | Fixed slots tested | Minimum input per slot | Grounded /24 |
|---|---:|---:|---|---:|---:|
| qwen4:35b-a3b | 100 | 188,416 | [8 × 16K default](q4.json) | 8,663 | 17 |
| qwen3.8:27b | 95 | 226,048 | [6 × 16K interactive](q38.json) | 8,652 | 19 |
| inkling-2:mini | 107 | 349,440 | [8 × 16K](../phase9bc_20261215/README.md) | 12,604 | 13 |
| k2-horizon:36b-a4b | 95 | 23,040 | [2 × 8K](../phase9bc_20261215/README.md) | 6,304 | 8 |
| nemotron-3.5-bolt:74b-a9b | — | 16,384 | [2 × 8K](nemo.json) | 6,307 | 1 |
| ministral-3:3b | — | 16,384 | [2 × 8K failed](mini.json) | — | 1 |

## Interpreting the results

All six start at 16,384 in the registry. A size-based target can differ from
the approved default. A single-chat limit applies to the stated placement.
The fixed-slot column lists demonstrated configurations. No saturation
limit follows from a passing point. The inputs are measured recall depths.
A 16K slot reserves 16,384 positions including generated tokens.

The new 9B runs used managed native llama.cpp b12977 with a 512-token
output allowance. On the 3090 Ti, Qwen4 and Qwen3.8 targeted 55% fill
and took 25.97 and 40.17 seconds for their concurrent turns. Qwen4 had
584 MiB free after generation. Its tools_thinking profile retains separate
four-slot evidence. Nemo used GPUs 0,1,3,4 with 89/89 offload and took
206.18 seconds to load and 24.66 seconds to answer. The observed GGUF
confirms UD-Q3_K_XL. Ministral used GPU6, a GTX 1060 6GB. Both targeted
80% fill. Ministral also failed [2 × 4K](mini4k.json). Each time one
reply wrapped the label in Markdown and the other began with example
code. Both ladders stopped before four slots. The multi-GPU result stays outside single-GPU automatic selection.

The [November Nemo shared-KV test](../nemotron_f16_context_sweep_20261118/README.md)
used a separate expert placement and F16 worker KV. Two 262,144 and two
200K worker reservations fit. Parent memory blocked the fifth. Four
distributed workers produced 75–79 tokens/s combined on short replies.
This is a reason to retain Nemo for placement research. It does not
establish deep recall at those sizes on the current native runtime.

## Repository review

Use the [December 16 reference](../scenarios_20261217/README.md) for the
four finalists. Inkling reached 117/120 after retrying ten cutoffs in the
separate Finalist120 suite. On Review40 with a 512-token reasoning budget,
Nemo and Qwen4 both scored 59/60, taking 1,017 and 95.3 request seconds
respectively (GitHub Analyzer `experiments/review40-reasoning-CCBXAl.md`).

For [Nemo](nemo.csv) and [Ministral](mini.csv), verify the frozen
`blind-brokers-Ovu0Qk` manifest, load the default 16K profile and run
only the 24 claim tasks in order through `blind_review.review` with
the final flag false. Each starts fresh with CPU search and a 2,048-token
generation cap. Replay tool events and grade against the separate answer
key for commit 26930d3. Score one point only for a correct verdict with
reference coverage. Retain incomplete answers in the denominator. The two
open reports are excluded. Raw trace files remain on the rig in
`/data/bench-staging/ready17/<model>/`. Only grade columns are published.

| Model | Correct | Covered | Grounded | Cutoffs | Tool calls | Request seconds |
|---|---:|---:|---:|---:|---:|---:|
| Nemo | 10 | 1 | 1 | 1 | 66 | 422.08 |
| Ministral | 14 | 2 | 1 | 0 | 105 | 151.29 |

Hardware, warm state and concurrent work varied. Use the scores to compare
this task and treat timings as observations. Ministral released its review
lease while the manager was busy loading Qwen4. A separate managed unload
(`unload-7334da7e0fdf`) completed and GPU6 was verified free. The first
cleanup error remains in the raw record.

Use small workers for trials with mechanically checkable answers. Compare
correct results per minute and GPU cost against the same task on the main
model before deploying a pool. Ministral’s single grounded answer gives
little reason to use it for autonomous repository review.
