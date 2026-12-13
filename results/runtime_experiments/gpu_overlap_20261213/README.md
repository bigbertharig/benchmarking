# OPT-06 independent GPU groups, 2026-12-13

With both models already loaded, concurrent dispatch saved about a quarter
of the time to complete two independent requests across these groups.
Use concurrent dispatch for this workload when both groups are available.

| Filler tokens | Median serial s | Median parallel s | Median overlap s | Time saved |
|---:|---:|---:|---:|---:|
| 1024 pilot | 7.126 | 5.315 | 1.913 | 25.41% |
| 4096 matched | 15.599 | 11.701 | 4.066 | 24.98% |

Matched medians in tokens/s on llama.cpp b12977-1579b0254, 65536 context,
one slot each. The five-card split was 7,11,8,8,7 in ordinal order.

| Model and placement | Prefill solo | Prefill paired | Decode solo | Decode paired |
|---|---:|---:|---:|---:|
| Qwen3.8 27B UD Q4_K_M on 3090 Ti (0) | 1374.05 | 1361.35 | 46.58 | 46.46 |
| Qwen4 35B A3B Q4_K_M on four 1060 6GB and one 1070 (1-5) | 438.14 | 432.85 | 22.68 | 22.71 |

All 24 completions reported zero cached tokens and 48 generated tokens.
All passed the five-word label check without the opposite label. Each
solo/paired output hash matched within its model and repetition. The longer
test also matched input hashes and prompt counts for each comparison.
The two models had different prompts and architectures. This is a scheduling
test. Follow up by aligning decode windows and extending the shorter request.

## How to repeat

Use the Benchmarking reservation workflow first. Verify both placements, one idle
slot per server, expected engine build and no competing jobs. Run overlap.py on
the GPU host with two loopback ports, their two GGUF basenames in order, filler
length and repetitions as positional arguments. Capture stdout as JSONL on the
Pi results mount. The script checks model names and slot availability before
each call. It never loads or unloads a model. Keep live inventory private.

Use 4096 and 3 for the matched comparison. The pilot used 1024 and included
the phase in the tag hash input before the repetition number, separated by a
hyphen. Its solo and paired prompts differ slightly. Both runs alternated
solo-first, paired-first, solo-first. There was no discarded warmup.
Run python3 -B verify.py here to audit both saved exports without hardware.

The wall clock for serial service is the sum of two client request durations.
Parallel service spans the first start through the last finish. Overlap is the
intersection of the two client intervals. The percentage compares medians.
These are host-local HTTP measurements, excluding model load, remote network,
slot preflight and scheduler overhead. The trials show concurrent requests,
not a trace of simultaneous GPU kernels. The shorter request usually ends
during the longer prefill. These data cannot resolve sustained decode contention,
optimal weight placement, long-context recall or RAM versus GPU KV performance.
