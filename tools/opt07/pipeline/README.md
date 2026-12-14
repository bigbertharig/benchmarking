# Dense Qwen CPU pipeline

Run from the controller checkout in ~/benchmarking/tools/opt07/pipeline. This is a private foreground lab tool with no listening port, Gateway route or controller restart. It uses existing worker SSH identities and reservations. The default ordered ranks are 17, 11, 12, 13, 14, 16, 10. Worker 15 hit the thermal guard before the first batch in trial01. Keep it excluded. Worker 17 has also run hot previously. Check both sensor zones and allow time for cooldown.

## Interactive use after setup

From the desktop run `ssh -t pi-wifi "bash ~/benchmarking/tools/opt07/pipeline/start.sh --tokens 32"`. Use /reset to discard history or /quit to release the roster. Tokens stream after the prompt. Replies use greedy decoding. Per-turn metrics omit prompt and reply content. Tests under the dated results directory record their fixed public prompts and answers. Keep sessions short. The SSH worker command times out after 30 minutes including warmup.

## Reproduction

Use llama.cpp 3376eb34e, the existing controller libllama for vocabulary and a separate ARMv8-A static ggml build for the workers. Preserve the native GGUF on the existing model share and the fit directory's seven-rank layout and CRCs. The isolated static build avoids dot-product instructions absent on the Prime boards.

```bash
set -eu
umask 077
cd ~/benchmarking/tools/opt07/pipeline
base=~/big-bertha/campaigns/cooperative-cpu
out=~/big-bertha/project/results/fleet/20261213-chat14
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

For the dated campaign run `python3 -B summarize_decode.py ~/big-bertha/project/results/fleet/20261213-wide-ratio`. The verifier also reads two adjacent single-Vega receipts. The 8B dual run completed before the 14B startup timeout in the same GPU job. Its evidence is verified per model using full offload, five measured repetitions and reservation release. The 14B data comes from the successful retry.
