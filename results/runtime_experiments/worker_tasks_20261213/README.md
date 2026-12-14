# Short local workers under cloud supervision, 2026-12-13

## Executable tool tasks

Two preloaded llama.cpp servers ran in parallel with one 65,536-token slot
each. Qwen3.8-27B-UD-Q4_K_M used GPU 0 and Qwen4-35B-A3B-Q4_K_M used
GPUs 1 through 5. Model and placement vary together. These are descriptive
results for two deployments. Each row covers the same 14 tasks once, in
fixed order, at temperature zero with up to eight responses per task.

| Lane | Prompt | Cap | Task successes | Perfect | HTTP 500 | Seconds | Successes/min | Peak prompt |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Qwen3.8 | original | 256 | 3 | 2 | 4 | 276.4 | 0.65 | 1708 |
| Qwen4 | original | 256 | 2 | 2 | 1 | 203.4 | 0.59 | 985 |
| Qwen3.8 | explicit | 256 | 11 | 10 | 1 | 82.4 | 8.01 | 777 |
| Qwen3.8 | explicit | 512 | 12 | 11 | 0 | 89.0 | 8.09 | 777 |
| Qwen4 | explicit | 256 | 11 | 10 | 0 | 117.7 | 5.61 | 756 |
| Qwen4 | explicit | 512 | 11 | 10 | 0 | 127.6 | 5.17 | 756 |

Each output cap applies per response. The peak prompt includes template,
history and tools on reported turns. The windows are upper bounds checked
after generation. No inference about full 4K or 8K depth or KV sizing follows.
Times approximate elapsed seconds from runner start to summary file timestamp,
including failed attempts. Co-running lanes, warm caches and order can affect
timing. Throughput counts task successes per lane minute.

The [runner](../../../docker/bench-agent/README.md#short-worker-diagnostics)
used original prompts at worker-4k, then explicit metric formatting at
worker-4k and worker-8k. The baseline launcher stopped after 4K due to HTTP
errors. There is no original-prompt 8K comparison. The follow-up preserved
errors and continued after checking both slots. [Case data](matrix.json)
include every attempt. Missing turn data for HTTP failures stay unknown.
The final task and perfect execution checks were recomputed from saved traces
using the original scoring code. Both require visible output, a normal stop, no length finish
and measured usage within budget. Perfect execution additionally needs all
scored dimensions to pass. The induced failure on the recovery task makes a
perfect score impossible there.

- Both deployments tried Canada against a fixture expecting CAN. Explicit
  ISO alpha-3 codes and ungrouped digits changed 11 prompts without changing
  tools, expected values or scoring. The two instructions were tested together.
- The population answer 340,000,000 was correct but failed a literal match.
  Qwen4 also returned the right Fahrenheit value with a degree symbol on
  the clarified 4K task. Keep strict results and separate semantic checks.
- Both clarified 4K runs called a forbidden metadata tool before returning
  the right answer. A correct number alone cannot verify tool policy.
- HTTP 500 is an unresolved serving failure. Never treat it as a wrong answer
  from the model or omit it from the task denominator.

The explicit 4K and 8K comparison yielded 22 and 23 completed tasks out
of 28 respectively. The extra success came on the case that previously
returned HTTP 500. This is insufficient evidence for raising default caps.

## Supervised review

This session split work, sent only synthetic case evidence and checked every
answer with deterministic code. The Pi built the coding prompt and task
envelope with Harness contract v4, no tools, temperature zero. Direct
requests used the existing benchmark servers. Gateway advertised four
experimental candidates with none loaded. Its cloud-parent MCP admission,
routing and release were not exercised live. No leases were changed.

[Supervised receipts](supervised.json) contain timings, usage, expected
answers and strict verdicts. Only a normal stop and matching JSON pass.

| Assignment | Default 256 | Default 512 | Requested thinking off, 256 |
|---|---:|---:|---:|
| Identify original HTTP errors and lost perfect passes across 14 rows per model | 0/2 | 0/2 | 0/2 |
| Single-case reviews, two assignments per model | 2/4 | Unrun | 4/4 |

For the audit, the rows contained case ID, original status and clarified
status at 4K. A pass meant perfect execution. Each worker had to return
ordered arrays of baseline errors and regressions. Receipt labels are
`audit`, `retry` and `fast` respectively. The 27B deployment exhausted
both default caps. The 35B deployment gave incorrect lists. Disabling
thinking produced two visible but incorrect answers. Use code to aggregate.

For the four arrivals, each lane processed one assignment at a time. First
review the original population answer, then the clarified ambiguous-tool
answer. Given ID, answer, called tools and criteria, return ID, forbidden
calls and a numeric match after removing grouping commas. The supervisor
checked the full object. Both 35B assignments passed by default. Neither
27B assignment delivered a visible answer before the cap. The repeat with
`chat_template_kwargs.enable_thinking=false` passed all four in 6.31 s
versus 12.07 s originally. These were the same two examples on two models,
in fixed order. Warm cache and deployment differences limit inference.

Keep the main conversation and merge with the supervisor. Start with isolated
read-only reviews, an explicit output schema, bounded tools and a deterministic
check. Escalate missing or invalid evidence. Do not enable automatic routing
from this small sample. Next test held-out cases with randomized order through
Harness `delegate_task` on an admitted local candidate. Record queue time,
release, cancellation and failure cleanup. A 4K worker budget is independent
of the 16K minimum explicit shared reservation.

The Pi experiment folder is
`results/local/20261213/campaigns/20261213-workers`. It contains frozen
runners, launch scripts, traces, audits and receipts. Both benchmark batches
returned status 1 because they retained HTTP failures. The four-job review
finished successfully. Post-run checks found both server slots idle.
Benchmarking tests passed 34 checks across the runner, compiler and capacity
suite. Harness passed 24 gateway subagent checks.
