# Optional suite cohort: Qwen3.6 35B and worker models (2026-12-05)

## Runs and receipts

The Pi benchmarking repository is the source of truth. The managed smoke manifest is `campaigns/qwen36_workers_optional_l5_20261205.json` and its receipt is `logs/benchmarks/campaigns/history/qwen36_workers_optional_l5_20261205/qwen36-workers-l5-20261205/status.json`. It completed 20/20 blocks. The comparison manifest is `campaigns/qwen36_workers_optional_compare_20261205.json` and its receipt is `logs/benchmarks/campaigns/history/qwen36_workers_optional_compare_20261205/qwen36-workers-compare-20261205/status.json`. It completed 16/16 blocks with every exit code zero, from 11:03:58 to 11:39:56 UTC. Both runs used `run_class=provisional`. Per-suite raw cases and score summaries are under `logs/benchmarks/bench-{ifbench,bfcl,ruler,livecodebench}/history/*<run-id>/`.

The campaign runner admitted four simultaneous model groups on separate NVIDIA cards after serializing load requests. The larger run used Qwen3.6 35B XL on GPU 0, Qwen2.5 Coder 7B on GPU 2, Ministral 3B on GPU 1, and Gemma E4B on GPU 3, all at `ctx_size=16384`. The initial smoke also ran Phi-4 mini reasoning 3.8B on GPU 4. Manager fit checks passed before launch. The rig returned to idle with all six NVIDIA cards free after completion.

## Comparison scores

BFCL columns are simple Python, parallel, and irrelevance, respectively. RULER columns are multi-key, multi-value, variable tracking, and common-word extraction at 8K target length. RULER cells are partial-credit accuracy, so one case can score between zero and one.

| Model and sample size | IFBench loose | BFCL simple / parallel / irrelevance | RULER 8K task scores | LiveCodeBench pass@1 |
| --- | --- | --- | --- | --- |
| Qwen4 35B A3B Q4_K_M, prior matched baseline | 23/50 | 44/50 ? 31/50 ? 37/50 | 1.00 ? 1.00 ? 1.00 ? 1.00 (50/task) | 23/50 |
| Qwen3.6 35B A3B Q4_K_XL, GPU 0 | 19/50 | 42/50 ? 46/50 ? 46/50 | 1.00 ? 1.00 ? 1.00 ? 0.84 (5/task) | 18/50 |
| Qwen2.5 Coder 7B, GPU 2 | 2/20 | 0/20 ? 0/20 ? 20/20 | 1.00 ? 1.00 ? 0.60 ? 0.95 (2/task) | 5/20 |
| Ministral 3B, GPU 1 | 4/20 | 18/20 ? 15/20 ? 20/20 | 1.00 ? 1.00 ? 1.00 ? 0.75 (2/task) | 8/20 |
| Gemma E4B, GPU 3 | 5/20 | 18/20 ? 17/20 ? 19/20 | 1.00 ? 1.00 ? 0.40 ? 0.95 (2/task) | 6/20 |

The Qwen4 baseline is from `campaigns/qwen4_optional_suites_l50_20261205.json` and is documented in `reports/BENCHMARK_REFRESH_2026-12-04.md`. Qwen4 also has a separate `tools_thinking` BFCL profile result: 48/50 simple, 44/50 parallel, and 37/50 irrelevance. The table above uses the default profile for both Qwen models. The Qwen3.6 entry is the **active XL quant**; the older Q4_K_M entry is archived. This is a practical current-model comparison, with quantization as a confounder.

The 50-case Qwen3.6 and Qwen4 IFBench, BFCL, and LiveCodeBench runs select the same first case IDs in each suite. Qwen4 leads those IFBench and coding samples by four and five cases. Qwen3.6 leads default BFCL parallel and irrelevance by fifteen and nine cases; Qwen4's optional thinking profile narrows parallel to 44/50. RULER sample counts differ and the small worker runs are too short for a ranking claim.

## Smoke and interpretation limits

The initial five-model smoke completed all four suites for each model: five IFBench prompts, five cases per BFCL category, one case per RULER task, and five LiveCodeBench problems. Phi-4 mini reasoning scored 0/5 IFBench, 0/5 simple, 0/5 parallel, 5/5 irrelevance, 1/5 coding, and RULER task scores 1.00 / 0.00 / 0.00 / 0.00. These are adapter checks, not model rankings.

`--limit` currently selects the first N IFBench prompts, and its dataset groups instruction types. The first five all test `count:keywords_multiple`; all five cohort models scored 0/5, as did Qwen4's first five in its 50-case run. Even the first 20 and 50 are biased slices; treat these as matched provisional comparisons, not broad instruction-following estimates. A future suite change should add deterministic type-balanced sample selection and retain explicit sample IDs in receipts.

Qwen2.5 Coder 7B's BFCL simple and parallel failures are visible in raw receipts: it emitted text such as `<function-call>{...}</function-call>` in `raw_message.content`, with no API `tool_calls`. The native-tool checker therefore parsed zero calls. Its 20/20 irrelevance result means it abstained correctly on those cases. A separate launch/profile experiment is needed before concluding the model cannot use tools; do not silently parse text into tool calls in this native-tool suite.

Worker coding cost varied sharply under simultaneous load: Qwen Coder 7B's 20 cases took 162 seconds, Ministral 3B took 696 seconds, and Gemma E4B took 1,142 seconds. Those suite times include different GPU models and concurrent work, so they are operational throughput evidence, not isolated tokens/second benchmarks.
