# Dense Qwen CPU pipeline

**December 14 fleet update.** Leave 15 out pending sensor checks and 16 out pending storage checks. A fresh 14B chat stopped before inference on a local shard read error on 16. Its kernel logged repeated MMC read failures. Earlier scores below include 16 and describe historical runs. Do not reuse the default seven-worker roster while 16 is under investigation. The replacement four-board order is 10, 12, 14, 11. Verify identity, storage, temperatures and reservations before use.

Run from the controller checkout in ~/benchmarking/tools/opt07/pipeline. This is a private foreground lab tool with no persistent listener, Gateway route or controller restart. It uses existing worker SSH identities and reservations. The default ordered ranks are 17, 11, 12, 13, 14, 16, 10. Worker 15 hit the thermal guard before the first batch in trial01. Keep it excluded. Worker 17 has also run hot previously. Check both sensor zones and allow time for cooldown.

## Interactive use after setup

From the desktop run `ssh -t controller-wifi "bash ~/benchmarking/tools/opt07/pipeline/start.sh --tokens 32"`. Use /reset to discard history or /quit to release the roster. Tokens stream after the prompt. Replies use greedy decoding. Per-turn metrics omit prompt and reply content. Tests under the dated results directory record their fixed public prompts and answers. Keep sessions short. The SSH worker command times out after 30 minutes including warmup.

## Reproduction

Use llama.cpp 3376eb34e, the existing controller libllama for vocabulary and a separate ARMv8-A static ggml build for the workers. Preserve the native GGUF on the existing model share and the fit directory's seven-rank layout and CRCs. The isolated static build avoids dot-product instructions absent on the Prime boards.

```bash
set -eu
umask 077
cd ~/benchmarking/tools/opt07/pipeline
base=~/benchmarking/results/local/campaigns/cooperative-cpu
out=~/benchmarking/results/local/fleet/20261213-chat14
mkdir -p "$out"
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$HOME/llm-gateway/src:$HOME/llm-gateway/tools:$HOME/llama.cpp/gguf-py"
py=~/llm-gateway/.venv/bin/python
cmake -S ~/llama.cpp -B "$base/gg14-build" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF -DGGML_CPU_ARM_ARCH=armv8-a -DCMAKE_C_FLAGS=-march=armv8-a -DCMAKE_CXX_FLAGS=-march=armv8-a
nice -n 15 cmake --build "$base/gg14-build" --target ggml -j2
bash build.sh
python3 -B manifest.py > "$out/specs.json"
python3 -B -m unittest -v test_pipeline
"$py" -B stage.py
"$py" -B trials.py new-trial-name
```

The first stage.py run writes just the assigned bytes under ~/.cache/bertha-chat14 on each worker. An interrupted .partial is never used for inference. The runner verifies all cached CRC32 values before decoding. Existing files are retained for reuse. No weights are placed in Git. The binary and tensor manifest are temporary. Admission accounts for the entire requested FP16 cache and 256 MiB spare memory. During compute the supervisor pauses at 64 °C, resumes below 59 °C and aborts at 75 °C, invalid readings, sensor divergence above 20 °C, under 192 MiB available or more than 16 MiB system swap growth.

## Other worker counts

`python3 -B roster.py 10,11,12,13,14,16 --context 1024` only estimates. Add `--save "$out/six.json"` to calculate controller CRCs. Set `export CHAT14_PLAN="$out/six.json"` before staging and running with matching --context. Use trusted local plans only. Rosters must be unique and enrolled in probe.NODES. A valid layer partition may still fail memory admission. The planner uses contiguous, nonempty layer ranges with large endpoint tables. Each stage receives one FP32 vector of the model hidden width per token over SSH via the controller. Prompt microbatches can overlap. A generated token depends on all stages. No pairs or power-of-two groups are required. The supported 28- and 36-layer Qwen3 models normalize query and key heads. The 48-layer Qwen2.5-Coder model uses projection biases. Cross-worker execution uses whole layers.

## Measured operating point

Use two prompt threads with two-token microbatches, four threads for predicted single-token steps and 816 MHz. The launcher uses these defaults. The controller sets a transient maximum via the existing worker sudo permission. A helper holds the limit until the worker pipe closes and restores the old setting if it still owns that value. No voltage or boot changes. Confirm scaling_max_freq after interruptions. On this hardware the original is 1368000 kHz. The 4,096-token default is an allocation policy, not an experimentally established useful context. The 30-minute worker lifetime can expire before a very long prompt finishes.

To repeat the matched test, use a fresh folder name and the environment above.

```bash
"$py" -B compare.py check816 --threads 2 --decode-threads 4 --batch 2 --mhz 816 --recall 21
python3 -B report.py "$out/check816"
```

The first 816 MHz run predated clock metadata and used a five-token reply cap. Its recall attempt ended mid-sentence. The follow-up runs allow 16 answer tokens. The reported pause count is the sum across ranks. File-backed weights are reclaimable, so Linux MemAvailable during these runs does not represent spare room for other workloads.

## Matched decode tests

The default configuration still uses the existing Qwen2.5-Coder 14B manifest. For the Qwen3 0.6B, 1.7B, 4B and 8B files, set model to an absolute, worker-readable GGUF path and plan to a new JSON file. Use the environment from the reproduction section. Rebuild after upgrading from the stage14 executable. The current binary is stage-qwen.

```bash
python3 -B roster.py 17,11,12,13,14,16,10 --context 512 --gguf "$model" --temporary --save "$plan"
CHAT14_PLAN="$plan" "$py" -B decode_trial.py "$new_run_directory"
```

Temporary plans read exact tensor ranges to automatically cleaned files under the worker cache during startup and verify CRCs. Skip stage.py for those plans. For tied embeddings the last rank gets a replica and the plan records the extra bytes separately. Reserve 512 MiB of free disk beyond the shard. The five prompt IDs generate twelve greedy tokens. Measure from the first token to the last, excluding prefill and including SSH transfers, pauses and controller overhead. An optional second argument supplies a JSON array of 12 reference IDs for a forced-history timing check. These are separate measurements from free generation.

For the dated campaign run `python3 -B summarize_decode.py ~/benchmarking/results/local/fleet/20261213-wide-ratio`. The verifier also reads two adjacent single-Vega receipts. The 8B dual run completed before the 14B startup timeout in the same GPU job. Its evidence is verified per model using full offload, five measured repetitions and reservation release. The 14B data comes from the successful retry.

## Parallel decode on the lab LAN

[Reviewed CPU and GPU rankings](../../../results/runtime_experiments/cpu_decode_20261213/README.md) include per-request rates, pauses, token history and board order.

Use one width per stage. For example, `2x18,2x18` assigns layers 0–17 to the first two workers and layers 18–35 to the last two. Each stage partitions attention heads and FFN blocks. Ranks exchange FP32 partial sums twice per layer and select the winning logit at the end. The controller waits for byte-identical replies from every peer in each group. A tied output head shares the embedding shard inside a single group and is copied for a later group.

Use the environment and build above. Check the mounted drive, roster and reservations first. Only run on the trusted worker LAN. Each parallel worker temporarily accepts connections from expected peer IPs on a session-selected TCP port (30000–41999). Peer traffic is unencrypted. The controller uses SSH. No service installation or reboot is needed.

```bash
mountpoint -q "$SHARED_ROOT"
python3 -B -m unittest test_pipeline test_tensor
src="$base/Qwen3-4B-Q4_K_M.gguf"
job="$HOME/benchmarking/results/local/$(date +%Y%m%dT%H%M%S)-cpu"
mkdir "$job"
nice -n 12 python3 -B pack_tp.py "$src" "$job/shards" 10,12,14,11 4x36
TP_SHARED=1 CHAT14_PLAN="$job/shards/plan.json" "$py" -B tp_trial.py "$job/trial"
python3 -B summarize_tp.py "$job/trial" "$HOME/benchmarking/results/local/fleet/20261213-wide-ratio/cpu4"
```

Use a fresh destination for each run. Plans include absolute paths on the shared drive. Verify sufficient space for a native copy plus any replicated head. By default each worker stages a checked shard on disk. With `TP_SHARED=1` it checks the complete prepacked file on the mounted share and maps it read-only. Keep shared files immutable for the entire run. This avoids local weight writes and relies on the network and page cache throughout. Legacy range plans cannot use shared mode. Use the original tokenizer. The three requests share resident weights, reset KV position and decode freely. Compare all 12 token IDs to a same-model CPU receipt. The peer timer includes connection setup on the first step and waits for other ranks. The report excludes the prompt from decode and sums the slowest peer time in each stage per decode step. This is an estimate of time spent synchronizing.

For the 4B control use `1x7,1x11,1x11,1x7`. Only the tested dense Qwen geometries in chat.py and stage.cpp are supported. Width 8 is experimental. Keep worker 15 excluded.

To measure identical input histories after a divergence, supply a JSON array of the 12 CPU reference token IDs as the second argument to tp_trial.py. Only the first 11 IDs feed decode. The summarizer verifies the reference and labels this replay separately. A matching history does not guarantee matching predictions.

For the lower-clock experiment, prefix the trial command with `TP_MHZ=648`. The default is 816 MHz. Compare identical layouts, rosters and input histories. Count pauses across all workers. Report each request in order to show any slowdown.

### Check CPU use

The Orange Pi Prime workers expose four Cortex-A53 cores each. For a thread sweep, use the same four-way 4B plan, `TP_MHZ=648`, and a new trial directory for each pair of settings. Set `TP_PROMPT_THREADS=2` with `TP_DECODE_THREADS` equal to 1, 2 or 4. Then set both to 4. Defaults remain 2 and 4. The prompt setting applies to batches and non-predicting steps. A one-token prediction uses the decode setting. Each stage only runs when its inputs are ready. A snapshot between graphs can show a single sleeping thread even when all four cores work during evaluation.

For a live check run `python3 -B sample_cores.py` on each reserved worker during a request. The first line describes online CPUs, affinity and timer resolution. Remaining rows are worker epoch seconds, process CPU seconds per elapsed second across all threads and the instantaneous thread count. Allow for timer rounding at 200 ms. Synchronization and spinning can also consume CPU. Use measured tokens/s to assess performance.

For a two-turn chat check after the three fixed prompts, set `TP_CHAT=1`. The runner asks for 2 + 2 and then asks to add 3 using the cached conversation. Read the separate `chat_check` event for answer correctness and the receipt for worker exit status. Chat uses prompt batches of two. Session peak and pause totals include the chat. Decode rates and peer times cover only the three short probes.

### Six-worker and RAM-backed checks

For the six-board Qwen2.5-Coder 14B Instruct Q4_K_M experiment, use the environment from Reproduction. Make a fresh run folder and pack the original GGUF on the controller.

```bash
job="$HOME/benchmarking/results/local/$(date +%Y%m%dT%H%M%S)-six"
mkdir "$job"
src="$SHARED_ROOT"/models/qwen2.5-coder-14b/Qwen2.5-Coder-14B-Instruct-Q4_K_M.gguf
nice -n 15 python3 -B pack_tp.py "$src" "$job/shards" 17,11,10,12,13,14 2x15,2x19,2x14
TP_CHAT=1 TP_SHARED=0 TP_RAM=0 TP_MHZ=816 CHAT14_PLAN="$job/shards/plan.json" "$py" -B tp_trial.py "$job/trial"
```

`TP_RAM=1` copies complete prepacked shards into temporary Linux memfd files. The decoder inherits a file descriptor and maps it read-only. The kernel can swap these pages. RAM mode and direct shared mapping are mutually exclusive. Leave the swap guard intact. For the six-board 14B plan four workers exceeded the allowed 16 MiB swap increase during RAM staging. Direct shared mapping also incurred long page waits. Both attempts are excluded from throughput rankings. Use fresh run directories and preserve the failure receipts.

For four-way 4B on 10,12,14,11, the checked RAM option ran without cooling pauses at 648 MHz. Use the packed 4B plan with `TP_RAM=1 TP_SHARED=0 TP_MHZ=648 TP_PROMPT_THREADS=4 TP_DECODE_THREADS=4` on the trial command. For an interactive foreground chat use `TP_RAM=1 TP_SHARED=0 CHAT14_PLAN="$job/shards/plan.json" bash start.sh --threads 4 --decode-threads 4 --mhz 648 --context 512` with the **4B** job folder. The performance numbers come from tp_trial.py.

Set `SHARED_ROOT` to your local model archive mount point in the examples.
Use `CPU_FIT_DIR` to select an existing directory of fit inventories,
including the model layout and CRC manifests. The default is
`~/benchmarking/results/local/fleet/20261213-seven-fit`. Include the
Gateway checkout's tools and src directories on PYTHONPATH for tests.
Set `CPU_BUILD_DIR` to override the directory containing tok14 and stage-qwen
and `CPU_CHAT_DIR` to select the directory containing specs.json. Include
llama.cpp's gguf-py on PYTHONPATH and use a Python environment with NumPy.

## Worker-to-worker compression

[Compression results](../../../results/runtime_experiments/cpu_compression_20261214/README.md) · At 648 MHz with four workers, 4B rose from 1.117 to 1.441 tok/s with Q8 and thread reuse. Q8 changed predictions. The FP32 baseline led the 8B run with repeated cooling pauses.

Rebuild with `bash build.sh` before using this controller. The worker start marker changed to reject an older binary. All workers in a group use the same mode. The controller passes the mode with each step. Set `TP_WIRE` on the controller. Defaults remain `fp32` with the original thread scheduling.

| Mode | Transfer | CPU scheduling |
|---|---|---|
| fp32 | Full FP32 partial sums | New threads per graph |
| fp16 | FP16 partial sums | New threads per graph |
| q8 | Signed 8-bit blocks with one FP32 scale per 64 elements | New threads per graph |
| fp32-pool | Full FP32 partial sums | Reuse threads and work buffer |
| fp16-pool | FP16 partial sums | Reuse threads and work buffer |
| q8-pool | 8-bit blocks as above | Reuse threads and work buffer |
| scatter-pool | Exact FP32 reduce-scatter and all-gather | Reuse threads and work buffer |

The network mode leaves GGUF weights and KV storage unchanged. Lossy modes round both local and remote contributions at each reduction step so every peer computes the same result. Token IDs and winning scores stay full precision. FP16 values outside its finite range stop the trial. Use FP32 when token agreement matters.

Use the 4B four-worker plan from Parallel decode above. Start a fresh result directory for each comparison. The optional mode list starts with fp32. The sweep uses 648 MHz ceilings and four threads per phase. It runs one free generation per mode and three matched-history rounds in varying order on the same loaded shards.

```bash
g++ -O3 -std=c++17 -march=armv8-a -pthread -Wall -Wextra -Werror test_wire.cpp -o "$job/test_wire"
"$job/test_wire"
python3 -B -m unittest test_pipeline test_tensor test_wire_report
TP_RAM=1 CHAT14_PLAN="$job/shards/plan.json" "$py" -B wire_trial.py "$job/wire" fp32 fp16 q8 fp32-pool fp16-pool q8-pool
python3 -B wire_report.py "$job/wire" > "$job/wire.csv"
```

For the separate lossless comparison use `fp32 fp32-pool scatter-pool`. The verifier supports the four-way Qwen3 4B and 8B placements. Only use the experiment on a trusted LAN. Check the exclusions at the top of this document before launching.

## Four-bit activation transfers

[Q4, Q8 and NEON comparison](../../../results/runtime_experiments/cpu_q4_wire_20261214/README.md) · Four-bit activation transfers cut another 47% of Q8 traffic. With pooled threads the Q4 and Q8 medians were 1.445 and 1.453 tok/s on 4B, and 0.489 and 0.551 on 8B with repeated cooling pauses. Q8 matched more FP32 predictions. Keep FP32 as the reference.

A Q4_K_M GGUF stores quantized weights. The attention output and feed-forward down projections still produce FP32 partial sums. A four-bit transfer quantizes those newly computed values again. It cannot forward the stored weight blocks as activations. The matrix multiplication, residual path, KV storage and final token selection remain unchanged.

Every Q4 packet uses 64 values per block, an FP32 absolute-maximum scale divided by seven and 32 packed bytes. Signed values range from −7 through 7. The low nibble of byte i holds value i and the high nibble holds value i+32. At each exchange both peers round their own and the received contribution symmetrically. Q8 uses the same block length with a divisor of 127 and one byte per value.

| TP_WIRE | Implementation |
|---|---|
| q4-pool | Four-bit exchange with reusable CPU threads |
| q4-fused, q8-fused | Add and repack each intermediate 64-value block immediately for the next butterfly round |
| q4-neon, q8-neon | Use ARM NEON to quantize, pack, unpack and add blocks |

The fused implementation avoids an intermediate full-vector write and read between exchange rounds. It does not fuse the GGML matrix kernel or skip the first conversion. The NEON paths use the original two-pass schedule. Rebuild the worker binary after changing the protocol. For comparisons, use one four-worker plan at a time, the environment above and fresh directories on the controller.

```bash
export CHAT14_PLAN="$job/shards/plan.json" TP_SHARED=1 TP_RAM=0
"$py" -B wire_trial.py "$job/bits" fp32 fp32-pool q8-pool q4-pool q4-fused q8-fused
python3 -B wire_report.py "$job/bits" > "$job/bits.csv"
"$py" -B wire_quality.py "$job/answers"
python3 -B wire_quality.py "$job/answers" --report > "$job/answers.csv"
"$py" -B wire_trial.py "$job/simd" fp32 q4-pool q4-neon q8-pool q8-neon
python3 -B wire_report.py "$job/simd" > "$job/simd.csv"
```

The report checks the byte count for each peer on every step. For the same bit depth it also compares all optimized token predictions and winning scores with the scalar implementation. The answer smoke check uses 12 fixed completions whose expected suffix is one token. It is separate from the throughput runs.
