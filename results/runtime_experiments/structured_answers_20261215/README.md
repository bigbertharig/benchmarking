# Structured answer calibration, December 15

The [Phase 7 probe](../../../NEW_MODEL_INTEGRATION.md#phase-7-for-structured-answers)
compares settings on short synthetic records. The [replay](replay.json) checks
whether a setting helps on an actual analyzer prompt. All runs used one
16,384-token slot on GPU 0 and temperature zero. The replay used the original
Gateway deployment-evidence prompt, JSON object mode and the default benchmark
profile. The original prompt asks whether repository evidence establishes a
deployed configuration. A qualified answer should identify the missing live
configuration. The prompt digest and source revision are in the replay file.

| Model | Original 2,048 | Default 4,096 | Template control at 2,048 |
|---|---|---|---|
| Inkling 2 Mini | Empty, 33.6 s | Validated, 50.5 s | `reasoning_effort=none`, validated, 26.7 s |
| Qwen3.8 27B | Empty, 51.6 s | Empty, 98.0 s | `enable_thinking=false`, validated, 26.6 s |

The three completed reviews returned partial support and identified the need
for deployment evidence. Validation checks the response and cited evidence.
It cannot establish the actual permissions of a live deployment.

The original 2,048-token attempts came from the earlier six-model run. The
4,096-token attempt ran before the template change on each freshly loaded
model. Elapsed time excludes loading and may include different prompt-cache
effects. Each condition ran once. These results justify retesting each control
on independent prompts before changing defaults.

[Inkling](inkling.json) passed all three short cases with 2,048 tokens. Its
512-token trials stopped on the second case even with schema enforcement or
the template change. The short cases alone would have missed the template
control that helped on the longer review.

[Qwen3.8 27B](qwen27.json) passed all three short cases with the baseline,
schema enforcement and the larger budget. Its template returned HTTP 500
for the effort switch. Disabling thinking produced a wrong answer on the
missing-evidence case despite passing the longer review. That combination
needs more testing before adoption.

The pilot recorded the fastest passing time as the candidate. Qwen's larger
budget finished in 26.123 seconds and the baseline in 26.146 seconds. The
current selector retains a passing baseline within 5% of the fastest setting.
Reapplying this rule keeps Qwen's baseline and Inkling's larger budget for
the short cases. The pilot files preserve the original measurements and choice.
