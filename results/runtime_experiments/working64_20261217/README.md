# Repository agents at 64K per chat

December 17, 2026. Plan for useful input, context growth and a complete
answer before increasing concurrency. Start at 65,536 positions per chat.
When a request cannot fit, consider fewer agents, queued work or a verified
split placement. Keep short slots for diagnostics and bounded jobs.

## Native 9B recall on one RTX 3090 Ti

One weight load per model, independent markers at the start of each
prompt, 90% target fill, 512 output tokens allowed, cache disabled. All
slots returned their exact markers. The durations cover concurrent turns,
excluding loading. These samples establish working points, not saturation.

| Model and profile | Slots × capacity | Minimum actual prompt | Wall seconds | Free MiB after |
|---|---:|---:|---:|---:|
| [Qwen4 default](q4.json) | 2 × 65,536 | 56,550 | 44.57 | 948 |
| [Qwen3.8 interactive](q38.json) | 2 × 65,536 | 56,539 | 101.71 | 3,850 |
| [Inkling default](ink.json) | 4 × 65,536 | 56,644 | 281.09 | 2,432 |

[Earlier K2 Horizon trials](../onboarding_20261214/README.md) reached 23,040
positions on one card and 83,456 on a 3090 Ti plus GTX 1070, recalling at
74,090 input tokens. Manager currently applies the solo bound to split
requests. The 1070 has changed device index since that trial. Preserve the
bound until admission can match the hardware and split. These native slots
also remain distinct from dynamic KV workers.

## Audit of the original repository tasks

The [per-task records](usage.csv) come from replaying CPU tools against
the frozen 26930d3 fixture and checking the prompt and result hashes.
The window includes prompt and generated tokens. Peak total is the
largest single call. An output cutoff is a length finish. An absent final
answer can also result from exhausting the research rounds. Found means
the tools returned all required reference spans. Grounded additionally
requires a correct verdict and valid citations covering those spans.

| 16K run | Peak total | Final answers | Output cutoffs | Found | Correct | Grounded |
|---|---:|---:|---:|---:|---:|---:|
| Qwen4 | 5,326 | 24 | 0 | 19 | 22 | 17 |
| Qwen3.8 | 5,498 | 24 | 0 | 19 | 24 | 19 |
| Inkling | 6,170 | 17 | 1 | 17 | 17 | 13 |
| K2 Horizon | 4,521 | 24 | 0 | 13 | 18 | 8 |
| Nemo | 3,144 | 23 | 1 | 1 | 10 | 1 |
| Ministral | 1,987 | 24 | 0 | 4 | 14 | 1 |

Among the four finalists, 28 of 96 focused tasks lacked complete reference
material in retrieved results. Of 39 misses on grounded scoring, 11
occurred despite retrieving the required spans. Across eight open reports
peak usage was 6,784 tokens with zero output cutoffs. These observations
point to retrieval and finalization as separate issues. They do not show
a 16K context overflow.

## Qwen4 repository trial with wider retrieval

Use GitHub Analyzer's `scripts/blind_review.py ROOT --wide64 --only qwen4:35b-a3b`
and `scripts/score_blind_review.py ROOT KEY --wide64 --only qwen4:35b-a3b`.
Use a fresh fixture with the original frozen tasks, facts and corpus,
and pin the updated scripts in the manifest. Preserve the original run.
The scorer replays CPU searches and checks the lease, settings and results.

The new arm uses 65,536 positions and raises the result budget per round
from 3,200 to 19,200 characters for focused questions and from 2,100 to
12,600 for open reports. Both runs used GPU0, reasoning budget 512,
2,048 maximum generated tokens per turn and five focused or eight open
research rounds. The new scores stay outside the original ranking group.

| Qwen4, 24 questions | Original | Wider retrieval |
|---|---:|---:|
| Correct verdicts | 22 | 24 |
| Found all required evidence | 19 | 22 |
| Correct with required citations | 17 | 20 |
| Sum of distinct lines seen per question | 1,501 | 3,575 |
| Peak tokens in one call | 5,326 | 13,045 |
| Output cutoffs | 0 | 0 |
| Request seconds | 200.1 | 238.6 |

G04, G05 and G06 gained grounded credit. No question lost it. Both open
reports finished in both runs. The larger run peaked at 15,767 tokens
for open work. A 64K reservation gives room for longer follow-ups. No
call exceeded 16K, so this single paired run supports widening retrieval
but cannot establish a benefit from allocating more context alone.
