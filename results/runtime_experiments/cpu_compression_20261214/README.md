# CPU swarm transfer compression · December 14, 2026

[Q4, Q8 and NEON comparison](../cpu_q4_wire_20261214/README.md) · Four-bit activation transfers cut another 47% of Q8 traffic. With pooled threads the Q4 and Q8 medians were 1.445 and 1.453 tok/s on 4B, and 0.489 and 0.551 on 8B with repeated cooling pauses. Q8 matched more FP32 predictions. Keep FP32 as the reference.

**For 4B speed use Q8 with thread reuse when different predictions are acceptable. For exact 4B results try FP32 with thread reuse. Keep plain FP32 for 8B on the current cooling setup.** All modes are opt-in through `TP_WIRE`. The default stays `fp32`. The tests cover one short prompt and do not establish general chat quality.

## Qwen3 4B Q4_K_M

[Per-round rates and byte counts](four4.csv). The original FP32 path sent 1,495,056 bytes from each worker per decode step. FP16 sent 747,536 and Q8 sent 397,136. At four workers this is 5.98 MB, 2.99 MB and 1.59 MB of aggregate application payload per generated token respectively.

| Mode | Median tok/s | Change vs FP32 | First token s | Free IDs equal / 12 | Replay predictions equal / 36 |
|---|---:|---:|---:|---:|---:|
| q8-pool | 1.441 | +29.0% | 2.53 | 10 | 33 |
| fp16-pool | 1.377 | +23.3% | 2.71 | 10 | 33 |
| q8 | 1.320 | +18.2% | 2.60 | 10 | 33 |
| fp32-pool | 1.250 | +11.9% | 3.04 | 12 | 36 |
| fp16 | 1.228 | +9.9% | 2.79 | 10 | 33 |
| fp32 | 1.117 | baseline | 3.11 | 12 | 36 |

Reusing CPU threads with FP32 preserved the reference winning scores. Adding Q8 on top of that gained another 15.3% in median decode speed. The free continuation moved from Belgium to Germany with both lossy encodings. Peak temperature reached 64.5 °C, with five cooling pauses across the entire session. The last Q8 pooled repetition fell to 1.201 tok/s.

## Qwen3 8B Q4_K_M

[Per-round rates and byte counts](four8.csv). This run compared the baseline to three pooled variants. Q8 reduced per-rank traffic from 2,392,080 bytes to 635,408 per token. FP16 sent 1,196,048 bytes.

| Mode | Median tok/s | First token s | Free IDs equal / 12 | Replay predictions equal / 36 |
|---|---:|---:|---:|---:|
| fp32 | 0.593 | 5.36 | 12 | 36 |
| fp16-pool | 0.531 | 4.80 | 12 | 36 |
| q8-pool | 0.476 | 4.53 | 5 | 33 |
| fp32-pool | 0.474 | 5.25 | 12 | 36 |

The 8B session peaked at 73.6 °C during setup. Workers 11, 12 and 14 paused 16, 6 and 17 times respectively during inference. Every mode slowed over the session. For example Q8 with thread reuse fell from 0.699 to 0.476 to 0.446 tok/s. Thermal history and request order make the small differences hard to attribute to encoding. Repeat with controlled starting temperatures before changing defaults.

## Full-precision follow-up

[Lossless 4B comparison](scatter4.csv). FP32 reduce-scatter and all-gather preserved all 12 free predictions, all 36 replay predictions and the recorded winning scores. It sent 1,121,296 bytes per rank per token, about 25% less than the full-vector butterfly. Its median decode was 1.213 tok/s versus 1.254 for pooled FP32 and 1.116 for plain FP32. The extra exchanges outweighed the smaller payload for decode on this roster. Median first token was 2.94 seconds versus 3.04 for pooled FP32.

The first attempt (`lossless4`) stopped during RAM staging when workers 11, 12 and 14 exceeded the 16 MiB swap-growth guard. It is excluded. The completed `scatter4` run read shared shards directly for all three modes. Its peak was 63.9 °C with no cooling pauses.

## Method

Use the [pipeline instructions](../../../tools/opt07/pipeline/README.md#worker-to-worker-compression) and the [earlier placement and clock results](../cpu_decode_20261213/README.md). The roster was 10/12/14/11 in one four-way group at a 648 MHz ceiling. Each worker used four prompt threads and four decode threads. We used 512 KV slots, a single loaded model per session, RAM-backed shards for the original 4B session and read-only shared shards for 8B. Only the activation exchange changes precision. The final token ID and winning score stay full precision.

The five input IDs were 785, 6722, 315, 9625, 374. Each mode first generated freely. The remaining three rounds used the baseline FP32 token history, rotating and reversing mode order and rewinding KV for each request. Timings are medians of those three matched rounds. Generation measures 11 intervals following the first prediction. First-token time includes prefill and controller transport after setup. Matching counts compare IDs at identical positions. The replay prediction count includes the initial prediction in each round. Only the winning score is compared, not the full logit vector.

The verifier checks measured payload sizes on all four ranks for every step. The counts include 73 reductions per step (embedding plus two per layer) and the final candidate exchanges. They exclude SSH, TCP/IP headers and retransmissions. Reduction time sums the slowest peer's entire reduction timing for each decode step and divides by 11. It includes waiting and codec work. Peak temperature and pause totals in the CSV apply to the whole session and are repeated for each mode.

For the three runs, use the following mode lists after the trial directory argument. Rebuild the CSV with `python3 -B wire_report.py "$trial"` for each receipt directory. Raw events and logs remain in `~/benchmarking/results/local/20261214-compression/` on the controller.

- `four4` used `fp32 fp16 q8 fp32-pool fp16-pool q8-pool`.
- `four8` used `fp32 fp32-pool fp16-pool q8-pool`.
- `scatter4` used `fp32 fp32-pool scatter-pool`.
