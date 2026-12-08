# LiveCodeBench suite history

- 2026-12-04: Initial campaign-v1 adapter. Official v6-lite data revision `0fe84c3912ea0c4d4a78037083943e8f0c4dd505` and source `28fef95ea8c9f7a547c8329f2cd3d32b92c1fa24`.

- 2026-12-04: Qwen4 Q4_K_M managed one-problem smoke completed in `optional_suite_fix_smoke_20261204`, pass@1 0/1 with a concrete wrong-output verdict from the official checker. Same run name resumed against an unreachable endpoint. Smoke is adapter evidence, not a model score.

- 2026-12-05: Qwen4 Q4_K_M provisional first-50 v6-lite run completed pass@1 23/50 in 272.5 s block time. Added idempotent campaign-local ledger guard.

- 2026-12-05: Methodology v1.1.0 uses a nested 10/100 panel balanced across platform and difficulty. The 100-case mix includes 64 AtCoder and 36 LeetCode questions, preserving all six platform/difficulty strata. Historical first-N scores remain separate.
