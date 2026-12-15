# Optional suite 10/100 policy (2026-12-05)

The Pi benchmarking checkout is authoritative. Versioned changes to all four optional suite runners are registered in `benchmark_methodologies.json`. Portable campaign package v6 and rebuilt IFBench/RULER images ran the first Qwen4 campaign. Package v7 is verified on the rig at `/home/riguser/benchmarking-campaign-20261205-v7/benchmarking-campaign`; rebuilt BFCL and LiveCodeBench images completed the second Qwen4 campaign. The RULER image was rebuilt again after the first campaign with a resume-plan guard and corrected preset labeling.

## Presets and counting

| Suite | Smoke 10 | Real 100 | Larger reference |
| --- | --- | --- | --- |
| IFBench | 10 prompts selected across all seven constraint families | 100 prompts selected across all 58 constraint types | All 300 official prompts, no `--limit` |
| Original RULER | 10 cases **per task and length**: 40 evaluations for four tasks at one length | 100 cases **per task and length**: 400 evaluations for four tasks at one length | Repeat the 100-case plan at explicit longer lengths when a context claim needs it |
| BFCL selected | 10 cases per category: 30 calls across three categories | 100 per category: 300 calls | Full category pools remain 400/200/240 |
| LiveCodeBench v6 lite | 10 problems spanning all six platform/difficulty strata | 100 problems proportionally spanning the six strata | All 175 pinned questions |

IFBench bounded selection is deterministic `constraint-balanced-v1` with seed 42 and official unchanged prompts. The exact case IDs and count of covered constraint types are in status, summary, and score receipts. A run name with different saved case IDs is rejected on resume. Methodology v1.1.0 uses comparison group `ifbench-ood-loose-balanced-v2`; historical first-N runs remain v1.0.0. Do not compare first-N 50/20 scores as if they came from the balanced panel.

RULER v1.1.0 defaults to one 8K target length. Its `--limit` still means samples per task-length cell. A separate campaign block with explicit `--lengths` and a verified fitting `ctx_size` is required for 32K, 128K, or larger claims. Fixture SHA, fixed seed, tokenizer revision, actual endpoint prompt tokens, and scores by task/length remain in receipts. Historical 1-, 2-, 5-, and 50-case runs are different sample sizes, not direct 100-case comparisons. The suite is still synthetic original RULER, not a real-chat quality test.

## Validation

`python3 -m unittest tests.test_model_profiles tests.test_suite_contract tests.test_ifbench_selection tests.test_optional_panel_selection`, `python3 scripts/active/validate_suite_contract.py`, Python compilation, and `git diff --check` passed on the Pi. The v6 and v7 portable packages each verified 70 files on the rig; all four updated Docker images built successfully.

Managed Qwen4 smoke: `campaigns/qwen4_ifbench_ruler_smoke10_20261205.json`, receipt `logs/benchmarks/campaigns/history/qwen4_ifbench_ruler_smoke10_20261205/qwen4-ifbench-ruler-smoke10-20261205/status.json`. Both blocks completed exit zero. IFBench selected 10 prompts covering 13 types across seven families and scored 2/10 loose. RULER completed 40 cases at 8K: multi-key 1.00, multi-value 0.80, variable tracking 1.00, common-word extraction 1.00. These are smoke checks, not ranking evidence.

Managed Qwen4 real100 campaign: `campaigns/qwen4_ifbench_ruler_real100_20261205.json`, receipt `logs/benchmarks/campaigns/history/qwen4_ifbench_ruler_real100_20261205/qwen4-ifbench-ruler-real100-20261205/status.json`. IFBench completed 100 prompts with 58 constraint types and 22/100 loose score in 8m47s. The score audit is in `reports/IFBENCH_SCORE_AUDIT_2026-12-05.md`; this balanced diagnostic panel is not the canonical full-300 score. RULER completed all 400 cases at 8K in 1491 seconds (suite time): multi-key 1.000, multi-value 0.772, variable tracking 1.000, common-word extraction 1.000. The managed campaign completed both blocks and released GPU 0.

## Other optional suites

BFCL v1.1.0 replaces first-N bounded slices with deterministic per-category hash panels; exact IDs and selection name are recorded. LiveCodeBench v1.1.0 replaces a first-N panel that overrepresented AtCoder with a nested platform/difficulty panel. The 100-case code mix is 64 AtCoder and 36 LeetCode with easy, medium, and hard problems represented. These changes require new paired model runs; old first-N BFCL and LiveCodeBench scores remain historical methodology versions.

Qwen4 BFCL/LiveCodeBench manifests are `campaigns/qwen4_bfcl_lcb_smoke10_20261205.json` and `campaigns/qwen4_bfcl_lcb_real100_20261205.json`. Rig package v7 smoke dry-run passed both blocks and verified the image commands. Managed Qwen4 smoke `qwen4-bfcl-lcb-smoke10-20261205` completed both blocks exit zero. BFCL simple Python 8/10, parallel 8/10, irrelevance 7/10. LiveCodeBench passed 3/10 and covered all six platform/difficulty strata. The BFCL smoke image wrote accurate per-category results but its top-level status reported only the last category as 10/10; the corrected image accumulates 30/30 and was rebuilt before real100. Managed real campaign `qwen4-bfcl-lcb-real100-20261205` completed with the corrected image; terminal results follow.

## Qwen4 fixed-panel real100 results

BFCL completed 300/300 (100 per category) with simple Python 0.85, parallel 0.63, and irrelevance 0.78. Its status correctly counted 300 overall and 100 in each category. LiveCodeBench completed 100/100 in 655 seconds with pass@1 0.38 (38 passed). Its fixed panel contained 64 AtCoder and 36 LeetCode questions across all six platform/difficulty strata. The managed campaign completed both blocks with exit code zero and released GPU 0.

## Longer context next step

The 8K RULER real100 cell is a stable short-context baseline; it does not establish 32K or 128K chat quality. Explicit 32K smoke10 and real100 manifests are staged as `campaigns/qwen4_ruler_32k_smoke10_20261205.json` and `campaigns/qwen4_ruler_32k_real100_20261205.json`. The earlier 32K two-case-per-task pilot took nearly three minutes including loading; a 100-per-task 32K run is a substantially larger job than the 8K baseline. Run the 32K smoke first when that length is decision-relevant.

## Full IFBench calibration

Qwen4 completed the canonical 300-prompt IFBench set at 86/300 loose (28.67%) and 67/300 strict (22.33%). Its first 50 rows independently scored 23/50, exactly reproducing the older first-N headline. The balanced 100-panel score of 22/100 reflects a broader, harder constraint mix; see `reports/IFBENCH_SCORE_AUDIT_2026-12-05.md`.

Paired canonical Qwen3.6 XL full-set comparison: 110/300 loose (36.67%) and 100/300 strict (33.33%) versus Qwen4 86/300 and 67/300. The exact 300 IDs match; paired loose outcomes are both 65, Qwen4 only 21, Qwen3.6 only 45, neither 169 (two-sided exact McNemar p=0.0043). The per-model Q4 quant variants differ. See `reports/IFBENCH_SCORE_AUDIT_2026-12-05.md` for receipts and interpretation.

## IFBench generation settings

Keep the fast temperature-0 non-thinking reference labeled separately from model-card sampling and thinking profiles. Use the same frozen 100 IDs for exploratory settings sweeps, record sampling, reasoning runtime args, output cap, per-prompt results, and token/time cost, then confirm a selected profile on all 300 official prompts before scorecard promotion. Qwen4 matched-100 calibration found 22/100 fast baseline, 28/100 recommended non-thinking, 36/100 bounded thinking at temperature 0, 37/100 bounded thinking with recommended sampler, and 36/100 bounded thinking at a larger 4,096 output cap. The larger cap did not change any prompt outcome. See `reports/IFBENCH_SETTINGS_SWEEP_2026-12-05.md` and the suite README for the exact receipts and future procedure.
