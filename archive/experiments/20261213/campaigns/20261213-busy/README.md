# Active chat latency while another chat resumes

The Pi runs bb-busy-13 and the ten-minute bb-busy-watch monitor. Touch STOP to skip future cases. Check terminal.json and live leases before restarting anything. Run python3 -B verify.py to verify IDs, devices, cleanup and repeat counts and regenerate comparison.csv.

Each model runs in its own process. Both processes receive each command together. Inside a process, a single worker alternates one secondary token then one primary token. Each secondary resumes from the same immutable GPU-origin snapshot held in host memory after the first 16 tokens. Three restores per placement use alternating order. CPU disables KQV offload and DEFAULT uses normal GPU placement. Weights stay resident. Both chats use the same padded prompt within a case.

A fresh uninterrupted GPU context generates 208 greedy IDs. Compare the entire primary sequence to these IDs and every resumed block to positions 17 through 32. Each solo block immediately precedes a restore and covers different primary positions from the interleaved block. All CPU and GPU secondary positions match by design.

- solo_ms measures the median time for the active chat alone to produce 16 tokens.
- duet_ms measures median time for 16 active and 16 resumed tokens together per model.
- gap95_ms measures the nearest-rank 95th percentile of 48 foreground token intervals inside interleaved commands per model and placement. This includes the first cycle and excludes restore and command boundaries.
- restore_ms measures median native state import and context creation.
- paired_ms is the median sum of restore and interleaved command wall times across both models. It excludes telemetry between commands. Each pair of rows repeats this shared value.

These measurements cover a time-sliced native worker under fixed demand. Independent HTTP arrivals, batching, queue delays, unrelated prompts, concurrent kernel execution and allocator races remain open.

## December 13 findings

All four cases passed. All 48 secondary continuations matched the same 16 expected IDs for their model and prompt. Each of eight primary runs matched all 208 control IDs. Every card returned to its starting memory reading. Minimum available system memory was 26,574 MiB. Both original models were restored. See [timings](comparison.csv) and [controller receipt](terminal.json).

| Prompt | Paired CPU seconds | Paired GPU seconds | CPU time / GPU time |
|---|---:|---:|---:|
| Prose 64 | 8.85 | 2.11 | 4.19 |
| Prose 256 | 9.09 | 2.15 | 4.22 |
| Code 256 | 9.13 | 2.14 | 4.26 |
| Code 2048 | 10.60 | 2.28 | 4.64 |

At 2,048 tokens, the Qwen27 primary needed 0.34 seconds solo, 0.63 seconds sharing with a GPU chat and 1.89 seconds sharing with a CPU chat to deliver 16 tokens. Qwen4 needed 0.65, 1.95 and 10.38 seconds respectively. Its 95th percentile interval under sharing was 127 ms on GPU and 681 ms on CPU. CPU work inside this serial worker delays primary progress.

Keep idle snapshots in RAM and resume on the model GPUs when capacity permits. Measure queueing versus CPU fallback when admission is denied. Next test two independent parked sessions competing for one GPU slot. Require one winner, intact queued state and successful retry after release. Measure active-user tail latency under different scheduling ratios before adopting a production policy.
