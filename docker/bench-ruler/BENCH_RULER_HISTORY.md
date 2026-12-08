# RULER suite history

- 2026-12-04: Initial original-RULER campaign-v1 adapter, pinned source `db43f92ff634bbce1c33d1fb15858aec4bba509a`, Qwen4 tokenizer revision `849378c8db0d4537b7c6731738147378729d8920`. RULERv2 NeMo-Skills branch reviewed separately.

- 2026-12-04: Qwen4 Q4_K_M managed smoke `ruler_all_tasks_smoke_20261204` completed one case per selected task at target 8,192 tokens: multi-key 1.0, multi-value 0.75, variable tracking 1.0, common-word extraction 1.0. Corrected aggregate progress reporting to 4/4; the completed run resumed against an unreachable endpoint and refreshed its summary. Smoke is adapter evidence, not a model score.

- 2026-12-05: Qwen4 Q4_K_M provisional limit-50 per task at 8K completed all 200 cases in 799.2 s, with 50/50 on each of multi-key, multi-value, variable tracking and common-word extraction. This is an 8K baseline, not a 32K/128K context claim. Added idempotent campaign-local ledger guard.

- 2026-12-05: Methodology v1.1.0 sets default smoke10 and real100 per task-length cell at 8K, 40 and 400 evaluations across the four selected tasks. Higher lengths require explicit `--lengths`; compare equal cells and fixture hashes. Prior limit-50 and one-case runs remain historical.

- 2026-12-05: Added resume checks for task/length/sample plan and per-case fixture hash, preventing reused run names from mixing differently generated 10/100 fixtures.
