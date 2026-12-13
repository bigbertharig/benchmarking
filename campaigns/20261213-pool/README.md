# December 13 scheduling and parking experiment

The Pi owns bb-pool-13, the ten-minute bb-pool-watch monitor and the external disk receipts. The worker uses two processes, Qwen3.8 27B on CUDA0 and Qwen4 35B A3B on CUDA2 through CUDA5. Both models receive commands together. Each has one thread of execution sequencing its contexts. See [runner](runner/matrix2.py), [native probe](runner/hostkv.cpp), [raw replies](raw/pool64/result.json) and [controller result](terminal.json).

All snapshots start with a 64-token padded prompt containing a session-specific suffix and four generated tokens. Save the next greedy decision with the serialized state. Keep decoding the original context for a 16-ID control before freeing it. Immutable in-process replay isolates placement and scheduling. The model weights stay on their assigned GPUs.

1. Race two Python processes per model against one SQLite reservation budget per model. Six rounds use simultaneous request starts, live nvidia-smi free MiB, a 128 MiB margin and a single slot cost of 512 MiB on GPU0 or 128 MiB per card on GPUs 2 through 5. Require one winner, verify native restoration and output, release after detach, admit and verify the loser. The database is container-local and ephemeral. The controller executes the native calls. This tests the benchmark allocator with live devices, outside the Gateway.
2. Model a full one-slot policy with an incumbent GPU chat and one waiting chat. Either finish the incumbent, release it and restore on GPU or run the other chat with CPU attention alternating one token at a time. No physical out-of-memory event is induced. CPU mode still uses GPU weights. Each starts from the same saved positions.
3. With room for both GPU contexts, issue one, two or four foreground tokens per secondary token until the foreground finishes. Drain the remaining secondary tokens. Equal work in every policy, three trials each. Rotate order. Timing starts after incumbent admission. Sum native command times, excluding controller instrumentation. Record time to first secondary token separately from completion.
4. Grow to 32 independent saved chats per model. Replay each twice in two seeded shuffled orders. Compare every block against its own uninterrupted control. These are parked states with sequential restores per model. No restart persistence or 64-way concurrent decoding is implied.

## Verified outcome

Run python3 -B analyze.py to independently compare saved control IDs with resumed blocks and regenerate [native timing trials](trials.csv). Model a is Qwen27 and b is Qwen4. All times are milliseconds. Active measures completion of the incumbent, first measures time to the first secondary token and total measures both completions. The command timers exclude controller and measurement gaps.

All twelve races, twenty-four admissions, thirty policy trials and 128 shuffled continuations passed. The two banks held 6.83 GiB of serialized state. Device readings were stable between switches and matched initial readings at exit. See the [full report](../../REPORT-20261213.md) for interpretation and limitations.
