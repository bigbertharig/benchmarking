# Four-bit transfers on the CPU swarm · December 14, 2026

A Q4_K_M model still produces floating-point activations. The experiment requantized those activations for transfer while keeping the model, FP32 accumulation, KV precision and token selection unchanged. Using a four-bit link saved another 47.1% of the Q8 payload. It did not give a proportional speedup. On this roster Q8 is the better starting point for compressed inference. Keep FP32 for reference comparisons.

## Four-worker rankings

Median decode tokens/s over three matched-history rounds, with rates in execution order within each mode. Each row used one four-way group on workers 10, 12, 14 and 11 with a 648 MHz ceiling and four threads per worker for both prefill and decode. All cases read prepacked Q4_K_M shards from the controller share. Temperature, prompt mix, roster and run length matter when comparing to the [previous compression campaign](../cpu_compression_20261214/README.md).

| Mode | 4B rounds | 4B median | 8B rounds | 8B median |
|---|---|---:|---|---:|
| FP32 | 1.108, 1.087, 1.091 | 1.091 | 0.544, 0.468, 0.453 | 0.468 |
| FP32 pooled | 1.262, 1.254, 1.236 | 1.254 | 0.522, 0.462, 0.482 | 0.482 |
| Q8 pooled | 1.460, 1.453, 1.265 | 1.453 | 0.556, 0.551, 0.409 | 0.551 |
| Q4 pooled | 1.445, 1.447, 1.441 | 1.445 | 0.496, 0.489, 0.444 | 0.489 |
| Q4 fused | 1.435, 1.427, 1.125 | 1.427 | 0.594, 0.524, 0.420 | 0.524 |
| Q8 fused | 1.429, 1.444, 1.439 | 1.439 | 0.565, 0.459, 0.417 | 0.459 |

[4B receipts summary](four4.csv) · [8B receipts summary](four8.csv). Q4 pooled came within 0.6% of Q8 on 4B and was 11.2% slower than Q8 on 8B. Fused repacking skipped an intermediate full-vector write and read between the two network rounds. The matrix kernel still produced FP32 results. Fusing helped the 8B Q4 median in this sample, with no consistent advantage across the other cases.

The 4B session peaked at 64.2 °C with two pauses. The 8B session peaked at 69.8 °C with 87 pauses. Workers 11, 12 and 14 accounted for 34, 19 and 34 respectively. These are session totals repeated in the CSV, including setup peaks. Per-mode pause times are unavailable. The earlier 8B run ranked FP32 first, so the current 8B ranking is provisional. A reduced payload alone did not eliminate the thermal bottleneck.

## Network traffic

| Model | FP32 bytes | Q8 bytes | Q4 bytes |
|---|---:|---:|---:|
| 4B | 1,495,056 | 397,136 | 210,256 |
| 8B | 2,392,080 | 635,408 | 336,400 |

Per worker per decode step, including candidate exchange. The verifier checks every peer and step. Totals exclude TCP and SSH framing. The two network rounds each send 73 vectors, one embedding and two reductions for each of 36 layers. Every 64 values need 256 bytes in FP32, 68 in Q8 or 36 in Q4. These four-bit blocks include an FP32 scale and use signed values from −7 through 7. They differ from the GGUF weight encoding.

## Predictions and smoke checks

The five-token prompt was “The capital of France is”. The 4B model answered Paris in all three precisions, then continued with Belgium in FP32, Germany in Q8 and Italy in Q4. At the same token positions the free replies matched FP32 on 10/12 IDs for Q8 and 1/12 for Q4. Both matched 5/12 on 8B. Comparing predictions under the same FP32 history gave Q8 33/36 and Q4 30/36 matches on **each** model. The same positions repeat three times. Neither measure is factual accuracy. Scalar and fused predictions and winning scores matched exactly within each bit depth.

The [12 single-token checks](check4.csv) on 4B tested factual completions, simple math, short recall and sequences. Pooled FP32 and fused Q8 both matched 11/12 expected IDs. Fused Q4 matched 10/12. All three gave Neptune instead of Jupiter as the largest planet. Q4 also gave “usually” where the check expected “blue” as the immediate next token, which could still lead to a valid answer. These are raw next-token checks with no chat template or longer grading.

## ARM NEON follow-up

[Full vector comparison](neon4.csv). On 4B, scalar Q4 measured 0.964, 0.887 and 0.883 tok/s. NEON Q4 measured 1.097, 0.966 and 0.933. The Q4 median rose 8.9%. Scalar Q8 measured 1.145, 1.019 and 0.962. NEON Q8 measured 0.945, 0.924 and 0.678. The Q8 median fell 9.4%. Predictions and winning scores matched the corresponding scalar implementation exactly.

This was a separate session with a 74.3 °C peak and 36 pauses across workers. Even the FP32 baseline dropped to 0.806 tok/s. Compare within this session only. The measurements include communication, waiting and cooling, so they do not isolate the cost of packing. No NEON mode is selected automatically.

## Reproduction

Use the [pipeline procedure](../../../tools/opt07/pipeline/README.md#four-bit-activation-transfers) and the current worker exclusions. Every speed session rewinds KV between requests and reuses its own loaded model. One unforced round per mode precedes three rotated or reversed rounds replaying the FP32 baseline history. The runner records 12 predictions, and decode rate times the 11 intervals after the first. Loading and prompt processing are excluded. This is a short, fixed-prompt screen.

Raw receipts remain at `~/benchmarking/results/local/20261214-q4wire/`. From the pipeline directory, run `python3 -B wire_report.py "$folder"` separately for `four4`, `four8` and `neon4`, and `python3 -B wire_quality.py "$folder" --report` for `check4`. No raw worker logs or model files are required in Git.
