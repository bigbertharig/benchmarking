# Short worker output formats, 2026-12-13

The normal Harness v4 report asks for evidence and verification even when
a caller wants only a machine-readable answer. Harness 629d5d5 keeps that
default and adds a tool-free local `result_format` option. Gateway ab21ba9
imports the schema. Use `json_object` for named fields or `python_expression`
for a single expression. The supervisor must still verify content.

## Strict task successes

| Deployment | Report | Revised wording | Explicit format | Unseen report | Unseen explicit |
|---|---:|---:|---:|---:|---:|
| Qwen3.8 27B, GPU 0 | 9/12 | 9/12 | 12/12 | 5/8 | 6/8 |
| Qwen4 35B A3B, GPUs 1?5 | 2/12 | 9/12 | 10/12 | 0/8 | 7/8 |

The first 12 prompts requested six Python expressions and six JSON objects.
For each case the first two variants alternated order. The proposed wording
told the model to prioritize explicit output requirements and otherwise
give evidence. It was not adopted. The third run used a separate explicit
format ending without the report instructions. Qwen4 generated 1,394 tokens
with the original prompt and 107 with the explicit format across 12 requests.
This primarily measures interface compliance. A correct value inside Markdown
fails an output-only task.

The eight unseen cases used the Harness MCP adapter and project loop with
fixture admission and roster, forwarding only the synthetic prompts to the
two real benchmark endpoints. The explicit run came first, followed by the
report control with an output-only instruction appended to each objective.
Both used the same tasks and scorer. All 16 explicit replies passed syntax.
Three were wrong. Both models missed the active jobs list. The 27B called
casefold on a string literal instead of the variable. Use code to aggregate
state transitions. Never execute a worker expression to check its syntax.

The two deployments had one warm 65536-token slot each. Benchmark calls
requested temperature zero, seed 42, thinking off and the worker-4k cap of
256 output tokens. Model and hardware differed together. This small fixed
sample supports an optional contract improvement. It cannot establish a
general model ranking, a routing threshold or a full-window speed result.

## Live Gateway check

Two more [live calls](live.json) used the actual cloud-parent Harness MCP
adapter and GPU 0 published 27B profile. Both returned the correct value,
with stable roster and exit zero. The tasks were a Python identity test on
cached and a JSON configuration extraction for port 8181 with debug off.
Qwen4 was evaluated on the benchmark endpoint only. No routing or sampler
defaults changed.

## Recheck

Run `python3 -B validate.py` in this folder. It evaluates [104 synthetic
responses](cases.jsonl) against fixed JSON and syntax tree expectations
and checks both live outcomes. The Pi experiment directory
`results/local/20261213/campaigns/20261213-contract` holds the trial runners,
prompt snapshots, private MCP receipts, manager logs and restoration checks.
