# Qwen4 chat and public benchmark pilot

One managed Qwen4 35B-A3B slot on GPU 0 with 16,384 tokens ran the new
chat diagnostic and a separate settings comparison. The original baseline
passed 18 of 20 checks in 3.39 seconds. The first wrapper treated an
imperfect score as a failed job. The current runner preserves diagnostic
mismatches as results and fails if no usable answer comes back.

The [settings receipt excerpt](qwen4-review.json) retains the settings,
counts, elapsed request times, failures and answers requiring human review.
It omits passing deterministic turns. The repeated baseline got the name
Cal right but added Markdown. It also included an obsolete venue in a
summary. The pilot labeled both as mismatches. The current grader labels
Markdown around an otherwise correct short answer as a format mismatch.
The concise prompt passed 20 of 20 checks, including a relevant tip and a
clarifying question. Its use on fresh conversations remains unverified.
No model settings were promoted.

A separate one-question smoke used the native lm-eval 0.4.11 CLI, GSM8K
task version 3.0, five shots, the test split and the original strict and
flexible filters. The native receipt recorded one effective example out of
1,319. This verified the public runner and sample output only. It cannot
support a model quality comparison.
