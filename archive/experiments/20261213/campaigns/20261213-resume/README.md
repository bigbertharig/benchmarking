# Paired chat reactivation

Run on the Pi external disk. The controller is bb-resume-13 and bb-resume-watch checks progress every ten minutes. Touch STOP to decline further cases. Check events.log, receipts, terminal.json and the final controller status before reusing the cards.

Both Qwen processes remain resident. Each extra chat starts with CPU attention or the normal GPU placement used by its own model. DEFAULT uses the same context parameters as main, with KQV offload on. No explicit weight device is accepted as a spare. Save serializes llama state plus a pending greedy token in process memory, releases the extra context and restores it into a newly allocated default context. This tests same-process parking only.

At each padded depth, repeat each path three times with alternating order. Compare the first 16 IDs and two subsequent blocks of 16 with uninterrupted primary generation. Reject mismatches, failed cleanup or excess post-exit device memory. Inspect log placement for each model. The native binary expects BB_TEXT from matrix2.py.

Run python3 -B analyze.py for resume.csv after the cases finish. Times are medians of concurrent wall seconds, with instrumentation between commands excluded. Attach includes prefill. Roundtrip16 includes save, restore and the next 16 tokens per model. The initial decode and later continuation cover different positions. Timing comparisons are indicative. State size excludes container overhead and the pending token. GPU delta sums reported device memory after restoring versus after saving. No throughput estimate covers simultaneous use of the main context during resume.

## December 13 results

All four cases passed. Across 24 paired restores (48 individual chats), all 32 continuation IDs per chat matched uninterrupted generation. Half of these chats began on CPU and half used default GPU placement. Minimum available host memory was 26,857 MiB. Each case returned all eight cards to the starting memory reading.

| Prompt | CPU attach s | GPU attach s | CPU 16 s | GPU 16 s | CPU save + GPU restore + next 16 s | State MiB |
|---|---:|---:|---:|---:|---:|---:|
| Prose 64 | 4.833 | 0.508 | 8.053 | 0.642 | 0.962 | 219.68 |
| Code 64 | 4.831 | 0.508 | 8.094 | 0.645 | 0.964 | 219.68 |
| Prose 256 | 18.927 | 1.667 | 8.304 | 0.647 | 0.985 | 236.38 |
| Code 256 | 18.950 | 1.656 | 8.359 | 0.645 | 0.985 | 236.38 |

Both models together took 0.207 to 0.228 seconds to restore across case medians, consuming 614 MiB of aggregate GPU memory above parked readings. For GPU-origin chats, saving to RAM then restoring and decoding another 16 tokens took 1.054 to 1.084 seconds. Prefer GPU prefill and active decode when capacity permits. Test RAM parking under contention next. Compare the same continuation positions on CPU and GPU with a busy primary, measure per-card peaks and enforce admission before reactivation. Do not treat observed aggregate memory as a per-card reservation.

Run python3 -B verify.py to recheck native IDs, positions, placement logs, cleanup and exits and regenerate [paired medians](resume.csv). See [terminal receipt](terminal.json) for service restoration.
