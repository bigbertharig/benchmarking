# IFBench suite history

- 2026-12-04: Initial campaign-v1 adapter. Pinned official IFBench revision `36e538d6c7fd293a810c662db36f2e359f87855d`; 300 OOD prompts, temperature 0, seed 42, official prompt-level loose/strict scoring.

- 2026-12-04: Qwen4 Q4_K_M managed one-case smoke completed in `optional_suite_fix_smoke_20261204`; loose 0/1. The official verifier completed an offline pass over all 300 frozen cases with synthetic answers. Same run name resumed successfully against an unreachable endpoint. Smoke is adapter evidence, not a model score.

- 2026-12-05: Qwen4 Q4_K_M provisional first-50 IFBench run completed 23/50 loose accuracy in `qwen4_optional_suites_l50_20261205`; block 288.2 s including model load. Added idempotent campaign-local ledger guard for resumed non-smoke runs.

- 2026-12-05: Methodology v1.1.0 introduces deterministic constraint-balanced bounded selection. Smoke 10 covers seven families; real 100 covers all 58 types; no-limit keeps all official 300 in source order. Exact case IDs and selection name are in receipts, and resume rejects a mismatched run name. Prior first-N scores remain historical v1.0.0.

- 2026-12-05: Methodology v1.2.0 exposes optional per-request sampling and reasoning effort, preserves v1.1.0 default request semantics, records the chosen profile in status/ledger, retains finish reason and reasoning size, and rejects resume across changed settings. Settings sweeps use matched IDs and `smoke` class; confirmed full-set scores remain separate by profile.

- 2026-12-05: Qwen4 matched 100-case settings sweep found bounded thinking (512-token reasoning budget) improves loose score from 22 to 36; model-card thinking sampler 37, larger 4,096 output cap 36 with higher cost. Corrected v1.2.0 status emission to include sampling and keep it on failure; earlier six 10/100 receipts and 4,096-cap follow-up were explicitly backfilled from frozen manifests. See settings sweep report.
