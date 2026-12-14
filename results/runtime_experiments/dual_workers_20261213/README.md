# Concurrent local workers on two warm models

## Decision

A free slot can be expensive. Measure how long a request will wait and
how long it will run on each deployment before sending overflow. Keep
the current production defaults. Task affinity in this trial was chosen
after inspecting failures and does not generalize to a model ranking.

Use a single card as the latency baseline when a model fits. For larger
models, preserve the physical card order when assigning layers and measure
the impact on concurrent workers. The trial covers local HTTP requests
with the Harness coding contract. It excludes model startup, Gateway,
cloud supervision, tool execution and repository editing.

## Eight short jobs

Qwen3.8 27B UD Q4_K_M used one 3090 Ti. Qwen4 35B A3B Q4_K_M used
one 1070 and four 1060s. Both had 65,536 total context. With a single
slot each, the original 27B-only queue took 4.47 s and dispatching to
the next available model took 4.27 s across two runs each, both 12/16.
This phase used the original CUDA order. Compare policies within a phase.

Then each model had four 16,384-token slots. The first four-slot Qwen4
attempt failed on the first request despite a healthy server. CUDA
enumerated the 8 GiB card first. With split 7,11,8,8,7 that left just
21 MiB projected free on a 6 GiB card. cuBLAS initialization failed.
After the launcher pinned visible devices in planned order, the same
share occupied the intended 8 GiB card and the minimum projected free
memory rose to 1,603 MiB. The failed trial is excluded from timing.

| Policy at width 8 | Original passes | Median batch | Variant passes | Median batch |
|---|---:|---:|---:|---:|
| 27B only | 18/24 | 4.35 s | 21/32 | 4.02 s |
| Both, lowest fraction of occupied slots | 19/24 | 7.52 s | 22/32 | 6.94 s |
| 27B first, at most one concurrent overflow | 18/24 | 4.21 s | ? | ? |
| Only cache repair to Qwen4, dispatched first | 21/24 | 3.73 s | 21/32 | 3.50 s |
| Qwen4 only | ? | ? | 22/32 | 14.99 s |

The eight original tasks come from [worker routing](../worker_routing_20261213/README.md).
At widths two and four, balanced dispatch took 4.25 s and 3.82 s respectively.
At width eight it handed four jobs to each model at once and waited on
the slower group. The cache policy also changes ordering. It does not
isolate task specialization from giving one job a head start.

The shared phase repeats three shuffled batches per policy and width.
The variant phase rotates policy order across four batches with changed
identifiers, numbers and wording. These variants reuse task families.
Both phases allow prefix reuse and use short prompts. They do not establish
throughput at long contexts. Timing is wall time from dispatch through
the final response, including client queueing. The p95 in the verifier
uses the nearest rank across individual completions from the batch start.

## Smaller-model check

The same eight-assignment bursts ran twice with four 4K slots per model.
Qwen3.5 4B on one card passed 10/16 in a median 1.80 seconds per batch.
Qwen2.5 Coder 7B on two differently sized cards passed 0/16 in 5.68 seconds.
Balancing the pair passed 4/16 in 2.47 seconds. The allocations differ from
the earlier small-model study. These results only apply to this short JSON
contract and these deployments.

Every 7B response was a JSON code block. The offline fences.py diagnostic
shows that ignoring the Markdown wrapper would recover only 3/16 standalone
answers and 2/8 assigned to the 7B in the mixed runs. Keep the strict
contract. Only route work to a model after checking that it can do that job.
The dispatcher also has 60 offline checks in dispatch_smoke.py covering
different slot counts, including asymmetric pools.

## Follow-up on recurring misses

The one-slot controls and clarified prompts each covered four variants
of three hard tasks. The order alternated. The 27B improved from 2/12
to 10/12, Qwen4 from 4/12 to 8/12. Every remaining miss was the retry
log. A guard question previously allowed two plausible interpretations,
the conditional check or the indexing operation. Explicitly asking
which condition must change resolved that ambiguity. Providing boundary
examples helped the 27B derive a ceiling-division constant.

These are targeted hints after looking at failures. Prompt identifiers
and task ordering also vary. Do not extrapolate to general coding quality.
For retry logs use a deterministic last-event-per-ID check. For new coding
tasks specify the edit location and observable behavior and run an isolated
test. Compare deadline-aware dispatch on genuinely new repository tasks
before changing either routing or Harness defaults.

## Reproduction

Run `python3 -B verify.py` here to recompute scores offline. The verifier
checks each assignment, JSON value and type, completion reason, budget,
observed concurrency, routes and batch counts. Answers are capped at 256
characters in receipts. The online scorer checks the complete response.

For live runs use an empty working directory with these Python files and
the adjacent worker_routing_20261213/probe.py. Put Harness tools on
PYTHONPATH. The subagent_contract.py used here had SHA-256
0c5538c0a4556e12cd1a4d3276acbef39481423ee811a733ab4a77014429d69a.
Reserve both endpoints through the manager. Verify identity and health
with a real request before collecting results. The scripts do not manage
leases. They expect local llama.cpp on ports 11434 and 11435.

- With the two main models at one slot each, run `python3 -B dual.py serial 1 1`.
- With four slots each, run `python3 -B dual.py shared 4 4`. This also runs transfer.py.
- With the smaller pair at four slots each, run `python3 -B small.py`.
- Restore the main models to one slot each for `python3 -B clarify.py`.

Use the worker-4k budget of 3,840 prompt tokens and 256 generated tokens.
All requests disable thinking, use seed 42 and temperature zero. A numeric
policy selects one model. The other policies are next for balanced dispatch,
prefer for limited overflow and skill for the cache task. The repeated prompt runs in the older
study had different cache conditions. Do not compare absolute timings
between studies as if only concurrency had changed.
