# Routing short worker assignments, 2026-12-13

## Decisions for the next trial

Keep a capable local model warm for small, independently checkable tasks.
For simultaneous short jobs on GPU 0, test sharing that model before loading
another. Use deterministic code for last-event aggregation. Require a
supervisor to check the output type, evidence and edit before applying it.
Keep the routing policy experimental until it generalizes across new tasks,
prompt styles, model families and rigs.

## Eight matched assignments

The [probe](probe.py) tests two bug locations, two literal patch decisions,
two log interpretations and two documentation checks. Every cell below is
one burst of eight independent requests. Each configuration also saw those
same eight tasks at arrival widths 1, 2 and 4. Width controls arrivals,
while the client pool caps outstanding requests at the available slot count.
Queue time measures the client wait. Server waits are part of service time.
No worker shares conversation history. The runner requests thinking off,
temperature zero and 256 output tokens. It requires exact JSON values and
types, normal completion and reported usage within worker-4k.

| Deployment | GPU | Slots | Passed at width 8 | Seconds | File |
|---|---|---:|---:|---:|---|
| Qwen3.8 27B | 0 | 1 | 6/8 | 4.62 | large |
| Qwen4 35B A3B | 1?5 | 1 | 6/8 | 16.70 | moe |
| Qwen2.5 Coder 7B | 0 | 4 | 0/8 | 2.19 | coder |
| Qwen3.5 4B | 0 | 8 | 1/8 | 2.90 | tiny |
| Qwen3.8 27B | 0 | 8 | 6/8 | 3.42 | many |

The two initial large deployments ran simultaneously. Placement, runtime
settings, cache state and model all vary. These timings cannot rank model
architectures. There are only eight distinct assignments. Repeated requests
measure consistency and latency. The tasks are much shorter than 4K.

- Both large deployments passed both bug and documentation cases and the
  test-log extraction at every width. Both missed the last-attempt log.
  A separate inspection replay showed 27B returned `is` instead of `is not`
  for the cache patch. The 35B returned a string instead of an integer for
  the page formula. Preserve strict typing when downstream code relies on it.
- The 7B had 32 JSON parsing errors across the first four widths. With
  server JSON mode it passed 7/32. The 4B passed 4/32 both ways. These
  scores characterize the contract and deployments tested. They do not
  establish general coding ability. Files with `-json` request JSON mode.
- The 7B profile capped total context at 16K, allowing four 4K slots.
  The 4B used eight 4K slots. The shared 27B used eight 8K slots within
  64K. Files with `-serial` use one client on the same loaded process.
  The first serial replays ran after the parallel sweeps and could reuse
  cached prefixes. Use the alternating experiment for the warm comparison.

## One warm 27B model

After a fresh load and [warmup](warmup.ndjson), [paired.py](paired.py)
alternated client counts in order 1,8,8,1,8,1,1,8 against the same eight
slots and identical repeated prompts. [Results](paired.ndjson) show median
eight-job elapsed time of 2.217 s serial and 1.126 s parallel, a 1.97x
speedup. Mean client queue time fell from 0.910 s to 0.001 s. All eight
bursts passed the same six checks. Repeated prompt caching is likely substantial.
This is a warm repeated-task result. Repeat with unique inputs and measure
memory pressure and tail latency before adopting a concurrency default.

## Actual local children

The supervisor called Harness MCP with `--cloud-parent --coding-only`,
`delegate_task`, candidate `qwen38_27b_separate`, separate-model strategy,
no tools and no workspace. Gateway served the published
`gpu-rig/harness-qwen38-27b` profile on GPU 0. It reported a single
226048-token slot. All three receipts reported exit zero and stable roster.
The boundary repair was correct with extra explanation despite a line-only
request. Two more requests arrived together. The cache repair was correct.
The log answer began with a,c,d and ended with b,c. Reject that contradiction.
The live test covers the existing cloud-parent MCP path. It does not establish
automatic selection by a desktop chat or simultaneous decoding on the live route.

The first published load conflicted with benchmark mode. Orchestration
622eea9 fixes a missing busy handler without changing mode exclusivity.
After both idle benchmark profiles were unloaded through the manager, the
published load worked. The benchmark and interactive modes remain separate.

## Reproduction

Run `python3 -B validate.py` here to check existing sweeps. For a fresh run,
copy the Python files and Benchmarking's `docs/examples/context_workloads.json`
to a clean result directory. Make Harness `tools/subagent_contract.py` from
91b1091 available via PYTHONPATH. With a reserved idle llama.cpp endpoint on
loopback, use `python3 -B probe.py PORT run.jsonl`, optionally adding
`--structured` or `--workers 1 --widths 8,4,2,1`. The paired replay expects
eight idle slots on 11434. The patch check needs one idle slot on each of
11434 and 11435. Check manager ownership and capacity before each run.
Private diagnostic outputs and lifecycle receipts stay on the Pi under
`results/local/20261213/campaigns/20261213-routing`.

## Six separate Python expression edits

After restoring the benchmark profiles, [patches.py](patches.py) sent six
constrained edits per model, one at a time on each endpoint. The
[receipts](edits.json) retain first lines and full-response syntax verdicts.
No generated expression was executed. The 27B matched 4/6 in 3.52 s total.
It returned an equivalent zero-length suffix test in a different form and
dropped the list conversion on deduplication. The 35B matched 2/6 in 28.99 s.
Two correct expressions included extra text. The other misses reversed a
conditional and discarded valid zero values. Exact syntax is a narrow measure.
Test behavior in an isolated runner before trusting a patch.

[Live receipt excerpts](live.json) document the separate MCP trial above.
Both original benchmark profiles were restored with one idle 65536-token
slot each, original ports and GPU assignments. No routing defaults changed.
