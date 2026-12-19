# December 19, 2026 | 64K repository review

Flash Next had the most fully supported answers in this comparison. Ornith
finished with two fewer in about half the summed request time. Qwen3.6 XL was
much faster again, but gave substantially fewer correct and grounded answers.
Flash Next and Ornith can be used for deliberate single-chat review; Qwen3.6
XL is archived because its speed does not compensate for lower reliability.
None has separately demonstrated
64K parallel slots in the planner. Qwen4 and the earlier finalists were
evaluated under other retrieval policies, so this trial cannot rank them
against these results.

| Model | Correct | Correct with required citations | Accepted finals | Peak reported tokens | Request seconds | Decision |
|---|---:|---:|---:|---:|---:|---|
| Flash Next Q2_0 | 21/24 | 17/24 | 23 | 17,380 | 1,355.4 | Activate the registered Strata recipe for single-chat use |
| Ornith 1.5 35B | 19/24 | 15/24 | 19 | 16,902 | 695.8 | Retain for faster reviews |
| Qwen3.6 35B XL | 14/24 | 8/24 | 18 | 10,738 | 238.7 | Archive; speed does not offset lower reliability |
| GPT-OSS 20B | 2/24 | 0/24 | 6 | 6,037 | 52.4 | Exclude from repository review, retain interactive use |
| Mellum 2.1 | 1/24 | 0/24 | 4 | 6,610 | 377.6 | Archive after two-card test |
| Nex N2.5 Mini | 1/3 | 0/3 | 1 | 10,184 | 89.3 | Archive after five-card pilot, no full score |

The pilot used G04 through G06 only. Seventeen GPT-OSS claims had no
successful searches. Twenty Mellum answers failed citation validation.
Ornith had 15 truncated turns, including intermediate research turns.
Qwen3.6 XL failed to deliver six accepted finals but recorded no scorer-level
cutoffs. Its managed model load, release and unload all passed.
The original Flash Next process aborted on a Strata 502 during G01 and
released its lease. The fresh run repeated G01 and completed all 24. A
server-side structured-output failure on S05 counted as an invalid research
turn. The final verdict missed. Strata withheld usage for that turn, so
reported peak usage excludes it. No answers were selected across attempts.

## Depth and placement

| Model | GPUs | Actual input tokens, short and long | Near-end decode, tok/s |
|---|---|---:|---:|
| Ornith | 0 | 6,364 / 61,232 | 115.45 |
| GPT-OSS | 0 | 6,257 / 57,857 | 98.72 |
| Mellum | 4, 5 | 6,372 / 61,238 | 21.73 |
| Nex | 2, 3, 4, 5, 6 | 6,367 / 61,233 | 16.99 |

Both probes and release passed for each listed configuration. Ornith and
GPT-OSS used fresh b12977 runs. Mellum and Nex used December 18 evidence.
Flash Next used the existing Strata 0.2.10 recipe with GPU 0 and an 8 GiB
expert RAM budget. The application retry overlapped part of the secondary
GPU work. Request times exclude loading, include failed turns in the
scored run, and should only be used as rough developer observations.

## Evidence

The rig directory `/data/bench-staging/qualification64-1219` retains the
private raw receipts and load/cleanup pairs. The two Python files here are
the campaign adapters for the frozen rig fixture. The fixture lives under
`/data/bench-staging/harness64-1217b`, with the 24 claims from
`blind64-1217/tasks.json`. The answer key is available only to the scorer.
The export adapter replays tool calls and prompt hashes against the frozen
source index, verifies leases and exports grades without repository contents.
The question, corpus and scoring script digests are in the grade files.

Benchmarking publishes active full results under task `repository_review`,
group `harness_26930d3_64k_24`. No capacity, default routing, permissions
or automatic placement authorization follows from an application score.
The previous 16K comparison remains separate. Archived models retain their
historical scores, model files and depth evidence.
