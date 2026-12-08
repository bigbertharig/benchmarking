# BFCL suite history

- 2026-12-04: Initial campaign-v1 selected-category adapter with pinned BFCL source `6ea57973c7a6097fd7c5915698c54c17c5b1b6c8`; official AST checker for simple/parallel calls, no-call irrelevance.

- 2026-12-04: Qwen4 Q4_K_M managed one-case smokes: simple Python, parallel and irrelevance each 1/1 in `optional_suite_adapter_smoke_20261204` and `optional_suite_fix_smoke_20261204`. The two-category completed run resumed against an unreachable endpoint. Smoke is adapter evidence, not a model score.

- 2026-12-05: Version 1.0.1 (`bfcl-v4-native-tools-ast-v2`) treats malformed model tool-call JSON as an incorrect case and retains the raw message, including in the irrelevance category. A 50-case Qwen4 run exposed the previous exception after 43 irrelevance cases; its completed case files are resumable.

- 2026-12-05: Qwen4 Q4_K_M limit-50 recovery completed all selected BFCL categories under methodology 1.0.1: simple Python 44/50, parallel 31/50, irrelevance 37/50. `irrelevance_43` contains malformed raw tool-argument JSON and an invalid verdict. Recovery reused 143 saved cases and finished in 54.1 s including model load. Added idempotent campaign-local ledger guard.

- 2026-12-05: Methodology v1.1.0 replaces bounded first-N selection with a deterministic category-hash panel. Smoke10 is 30 calls and real100 is 300 calls across the three selected categories. Exact IDs and resume guard are recorded.

2026-12-05: Qwen4 smoke10 exposed top-level progress counting only the final category (10/10 despite three 10-case category scores). Corrected the live status denominator and cumulative completed counter; the subsequent real100 receipt verified 300/300 and separate 100-case category counts. Scoring and selected case IDs were unchanged.
