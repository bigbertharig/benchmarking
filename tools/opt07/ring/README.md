# Carillon ARM dense Qwen3 experiments

The worker uses the local thermal service for health checks and temporary frequency ceilings. Clock requests can only lower the allowed maximum. See `~/llm-gateway/docs/CPU_WORKER_SETUP.md` on the controller.

Run one complete causal language model across 1, 2, 4 or 8 CPU ranks. The Rust binary uses the pinned Carillon mesh-engine butterfly reduction. A separate ARM implementation supplies the dense Qwen3 model path. It reads geometry, grouped attention, epsilon, vocabulary and RoPE settings from a validated bundle. The native upstream Qwen3.6 MoE application and large-model bundles are separate.

The converter accepts dense Qwen3 GGUFs with tied output embeddings, Q/K normalization, standard RoPE, compatible GQA heads and 64-value block alignment. It rejects other architectures and extra tensors. Shard files contain little-endian FP32 norms and symmetric 8-bit weights with a float scale per 64 values. Requantization from GGUF can change logits. Each rank owns vocabulary rows, attention and KV heads, and intermediate SwiGLU neurons. Each attention and FFN projection reduces across ranks. Only the winning logit and token per rank are exchanged for greedy selection. No shared KV or full-vocabulary transfer. The runner uses one compute thread per rank and processes prefill one token at a time.

## Reproduction on the controller

The controller uses ~/benchmarking/results/local/campaigns/cooperative-cpu as its base. Carillon is pinned at 9f8387247c3260b1637e5fb9649655f1b4795265 in the carillon-9f838724 sibling. Rust 1.98.1 and cached dependencies live under rust-local. Run from ~/benchmarking/tools/opt07/ring. The build script checks for a clean upstream checkout and stages its executable separately. Install it as $base/cpu-ring after checking its digest and confirming no trials are active.

```sh
base=~/benchmarking/results/local/campaigns/cooperative-cpu
bash build.sh "$base"
export PYTHONPATH="$HOME/llama.cpp/gguf-py"
OPENBLAS_NUM_THREADS=1 python3 -B convert.py "$base/Qwen3-0.6B-Q8_0.gguf" "$base/new06" 1 4 8
export PYTHONPATH="$HOME/llm-gateway/tools:$HOME/llm-gateway/src"
~/llm-gateway/.venv/bin/python -B run.py "$base" "$base/new-results" new06 10 11 12 14 --expect-speed 100 --runs 3
```

Choose fresh output paths. The base must resolve under the same NFS path on all boards. The driver reserves all eight workers through the existing Gateway lock directory. Admission checks host identity, idle analyzer status, temporary space, digests, CPU and GPU thermal zones and link speed. Staging and execution are separate. Stop on any invalid sample or a reading of at least 75 °C. Abort on a CPU/GPU spread above 20 °C. Worker 15 requires --guarded15 for short diagnostics only. Prior intermittent negative readings remain unresolved. Never use diagnostic admission as sustained-load clearance.

The rank socket uses LAN IP allowlisting. It has no encryption or peer authentication. Use isolated trusted LANs and public test prompts only. No service persists after an experiment. No changes to Gateway, GPU services or the model library are required.

## Independent reference and interpretation

Build reference.cpp with the controller's llama.cpp headers and CPU libllama. Pass the original GGUF path and an optional short plain-text prompt. This program prints token IDs and the top ten logits for each of four greedy tokens. Supply comma-separated --prompt-ids and --expected-ids together to change the diagnostic. The default raw prompt is The capital of France is without a BOS or chat template. The binary also accepts token IDs directly. The code intentionally limits the controller harness to short correctness checks. A production tokenizer, chat service, long context and MoE routing are outside this experiment.

Timing starts after loading, connecting and a barrier. TTFT includes token-by-token prefill. Decode rate counts inter-token intervals only. Report each trial, including thermal stops. Do not infer long-run speed or quality from a four-token probe. Each output folder contains per-rank samples, stage time, link speed and a terminal receipt.
