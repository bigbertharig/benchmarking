# Qwen3.8 27B matched Phase 9 qualification

This campaign fills Qwen3.8 27B's remaining Phase 9 gaps with the same
qualification targets used for Ternary Bonsai 2.5 27B. Existing valid full
results were retained rather than rerun solely for symmetry.

## 9A: standardized intelligence

| Benchmark | Selected score | Sample count |
|---|---:|---:|
| GSM8K | 96.00% flexible / 54.00% strict | 50 |
| BBH | 91.04% | 1,350 |
| DROP | 94.00% flexible / 86.62 F1 / 78.00 EM | 50 |
| MMLU-Pro | 80.00% | 280 |
| IFEval | 92.00% | 50 |
| HumanEval+ | 90.24% | 164 |
| MBPP+ | 77.51% | 378 |

The first GSM8K/DROP attempt exposed a shared harness issue: the runner did
not read `reasoning_content`, which made otherwise parseable answers appear
unreadable. The corrected run enabled the fallback and allowed up to 8,192
generated tokens; it had zero unreadable answers. The failed methodology run
remains in the immutable record but is not selected by the scoreboard.

MMLU-Pro uses Qwen3.8's measured-better reasoning-off profile. A prior
reasoning-on 140-question result scored 77.86% and sometimes produced very
long answers. The new 280-question server-level reasoning-off run scored
80.00%, with zero extractor failures. The benchmark receipt explicitly records
the thinking setting so the result remains reproducible.

## 9B: concurrent chat capacity

Qwen3.8 retains its independently verified **2 x 64K** qualification on the
RTX 3090 Ti. Matching Bonsai's larger aggregate cases produced reviewed safe
fit failures rather than runtime or recall failures.

| Configuration | Result | Required / safely available VRAM |
|---|---|---:|
| 2 x 64K | Passed (existing qualification) | — |
| 4 x 64K | Does not safely fit | 23,977 / 21,721 MiB |
| 2 x 128K | Does not safely fit | 23,977 / 21,721 MiB |

`slots_4x64k_r2.json` and `slots_2x128k.json` preserve those fit decisions.
The 262K aggregate experiment allowance is separate from Qwen3.8's verified
226,048-token single-chat depth limit.

## 9C: fixed 64K throughput

The existing comparable fixed-workload qualification remains valid:
**31.86 decode tok/s** on the RTX 3090 Ti at 63,488 input tokens and 2,048
generated tokens. It uses the same workload represented in the Phase 9 matrix,
so no duplicate speed run was needed.

## 9D: Harness repository research

`repository_v2.json` is the sanitized reviewed receipt for the same
high-freedom 64K research-v2 policy used by Bonsai: 24 research rounds, 96 tool
calls, 65,536 evidence characters, 8,192 output tokens, and a 3,600-second
timeout.

| Metric | Result |
|---|---:|
| Tasks accepted | 23/24 |
| Correct answers | 22/24 |
| Required evidence found | 21/24 |
| Fully grounded | 16/24 |
| Output/context cutoffs | 0 |
| Total request time | 1,033.78 s |

This result belongs to comparison group
`harness_26930d3_64k_research_v2_24` and is directly comparable to Bonsai's
research-v2 receipt.

## Direct conclusion

Qwen3.8 remains the stronger standardized model and found more repository
evidence. Bonsai was slightly more correct in this application run, while
being much smaller, faster, and capable of twice the verified 64K concurrency.
Both have earned distinct roles; Bonsai is not a lossless replacement for
Qwen3.8, but its efficiency advantage is real.
