# Paired Qwen chat cache test

Same hostkv probe and weight layout for all cases. Qwen3.8 27B on CUDA0 and Qwen4 35B-A3B on CUDA2/3/4/5 with split 11/8/8/8. 4,096 tokens reserved per context. Compare the primary context, two additional host cache contexts, both on CUDA1, and a mixed pair. Host disables offload_kqv. This compares execution paths, not memory speed in isolation.

- pair64 checks both host and spare in forward and reverse order.
- pair2048 tests occupied host depth, with the other model resident and generating concurrently.
- pair256 compares host, mixed and spare in both orders.

The primary and secondary prompts are identical per model. Require matching greedy token IDs, observed CPU KV for host, progress after detach, clean exit and no more than 32 MiB residual device growth. The attach timing includes prefill. The reference timing is primary decode with both models active. Two passes are screening data only. Keep all raw timings and failed checks.

See queue.json for plans, raw/ for logs, receipts/ for summaries and terminal.json for the completion and restoration outcome. Inputs use the previous GPU NVMe cache. The runner copy in this directory is frozen for this campaign.

## December 13 decision

All three cases passed their native token and cleanup checks. The paired supervisor exited 1 because its standard end-of-job check expected restoration. NO_RESTORE deliberately transferred that responsibility to the 74B campaign, which took a fresh claim. Use the Bolt terminal receipt to check restoration.

Both RAM-backed chats finished their simultaneous attach and fixed-length decode in 35.72 and 36.03 seconds at 256 prefilled tokens. Mixed placement (Qwen27 host, Qwen4 GTX 1060) took 45.21 and 45.06 seconds. Both on the spare took 65.96 and 66.01 seconds. This small screen supports host mode as the first secondary-chat fallback for this pairing, with measured host headroom. Primary GPU decode remains preferable. Qwen4 in particular needs much lower prefill latency.

At 2,048 prefilled tokens, host decode was 10.54 tokens/s for Qwen27 and 1.63 for Qwen4. The paired host attach wall time was 163.35 seconds. The longer depth has only a host observation in this campaign. Do not extrapolate to every model or describe an offload setting change as a memory bandwidth benchmark.

[Per-trial timings](paired-turns.csv) are from analyze.py. Next compare primary-card reactivation from parked host state with running the entire secondary turn on host. Check output parity, available GPU memory, resume latency and end-to-end time using fresh prose and code. The current native probe forbids issuing attach on a weight device, so this requires an explicit baseline path first.
