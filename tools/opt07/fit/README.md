# GGUF capacity checks for Orange Pi workers

This experiment reads native quantized GGUF tensors from the existing read-only model share. It tests memory placement without decoding tokens. It does not change the Carillon runtime or production model registry.

## On the controller

Use a new results directory on the mounted drive. The controller needs the local gguf-py checkout for metadata, plus the Gateway environment for idle checks and worker reservations.

```bash
set -euo pipefail
umask 077
fit=$HOME/benchmarking/tools/opt07/fit
models=/mnt/shared/models
export OPENBLAS_NUM_THREADS=1 PYTHONPATH=$HOME/llama.cpp/gguf-py
(cd "$fit" && python3 -B -m unittest -v test_fit)
mkdir -p "$HOME/benchmarking/results/local/campaigns"
cd "$(mktemp -d "$HOME/benchmarking/results/local/campaigns/fit-XXXXXXXX")"
python3 -B "$fit/catalog.py" "$HOME/benchmarking/model_library_export.json" "$models" library.csv
python3 -B "$fit/inventory.py" "$models"/qwen2.5-coder-14b/*Q4_K_M.gguf "$models"/gpt-oss-20b/*mxfp4.gguf
python3 -B "$fit/plan.py" qwen2.5-coder-14b.json 7 > q14-layout.json
python3 -B "$fit/plan.py" gpt-oss-20b.json 8 --share-vocab > gpt-layout.json
```

Use the CSV to check status, declared sizes and actual file totals. A size match does not establish file integrity. Only use complete single-file GGUFs for the planner. Check tensor geometry before using a different architecture. The default planner minimizes the largest contiguous block assignment with input and output tables at opposite ends. The optional mode requires equal block counts and divides both tables by vocabulary row. The blank reserve represents 512 tokens of FP16 K and V for the local layers. Extra runtime workspace, activations and copies are excluded.

## One guarded run

Inspect the layout before choosing a model. Use q14 for workers 15, 11, 12, 13, 14, 16 and 10 in that order. Use gpt only for a brief eight-board check that adds 17. Check worker 15's sensor pair and worker 17's temperature before reuse. The diagnostic roster does not change production eligibility. Use trusted local plans only.

```bash
model=q14
export PYTHONPATH="$HOME/llm-gateway/src:$HOME/llm-gateway/tools"
ionice -c 3 nice -n 19 python3 -B "$fit/check.py" "$model-layout.json" "$model-crcs.json"
nice -n 12 "$HOME/llm-gateway/.venv/bin/python" -B "$fit/resident.py" "$model-layout.json" "$model-stream" | tee "$model-stream.log"
python3 -B "$fit/check.py" "$model-layout.json" "$model-crcs.json" "$model-stream/receipt.json" | tee "$model-verified.log"
```

A successful measurement requires all ready before the page sample and all sampled before release. Each worker checks mincore and Linux pagemap for its entire anonymous mapping. The controller requires zero process swap at sampling. Run the independent CRC comparison as the last acceptance step. CRC32 detects transfer errors and is not a provenance check. The receipt and per-worker JSONL and stderr survive a failed load. Use a fresh output directory to retry.

Admission requires space above the planned allocation of 384 MiB on seven or 256 MiB on eight. During loading and the hold, abort below 192 MiB available, above 16 MiB system swap growth, on either thermal zone outside [10, 75) °C or on a spread above 20 °C. Workers start loading at or below 60 °C. The loader requests eviction of its recently read file ranges to limit duplicate caching. It never changes system swap policy. Sampling cannot rule out earlier transient eviction.
