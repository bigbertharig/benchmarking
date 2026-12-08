# Benchmark refresh: four optional suites (2026-12-04)

The Pi checkout at `/home/bryan/benchmarking` is the record of this review. Upstream source and evaluation data are on the large shared drive at `/media/bryan/shared/plans/shoulders/benchmarking/`. Four optional campaign suites are implemented. One-case Qwen4 smokes are adapter checks, not model comparisons; no score from these smokes was added to the model benchmark ledger. The older benchmark suites and scores remain unchanged.

## Acquired sources and data

| Test | Shared-drive location | Pinned source | Validation |
| --- | --- | --- | --- |
| [IFBench](https://github.com/allenai/IFBench) | `repos/ifbench` | Git `36e538d6c7fd293a810c662db36f2e359f87855d` | Bundled `data/IFBench_test.jsonl` has 300 prompts. |
| [BFCL V4](https://github.com/ShishirPatil/gorilla/tree/main/berkeley-function-call-leaderboard) | `repos/bfcl_v4` | Git `6ea57973c7a6097fd7c5915698c54c17c5b1b6c8` | 20 bundled `BFCL_v4*.json` task files are present. Kept the older `repos/bfcl` checkout untouched. |
| [RULER](https://github.com/NVIDIA/RULER) | `repos/ruler` | Git `db43f92ff634bbce1c33d1fb15858aec4bba509a` | Source defines 13 synthetic tasks; cases are generated for chosen lengths and sample counts, so there is no fixed dataset archive to fetch. |
| [LiveCodeBench](https://github.com/LiveCodeBench/LiveCodeBench) | `repos/livecodebench`; `datasets/livecodebench_code_generation_lite` | Git `28fef95ea8c9f7a547c8329f2cd3d32b92c1fa24`; [official dataset](https://huggingface.co/datasets/livecodebench/code_generation_lite) revision `0fe84c3912ea0c4d4a78037083943e8f0c4dd505` | Six `test*.jsonl` files match official file sizes; all rows parse as JSON; 1,055 unique question IDs. The newest `test6.jsonl` slice contains 175. |

LiveCodeBench's six data files total 4,485,994,821 bytes. Its v6 release combines all six slices; `v6` alone selects the newest 175. The upstream dataset code lists this split explicitly. The Hub download required `HF_HUB_DISABLE_XET=1` on the Pi; the standard HTTP path completed successfully. Shared storage had ample free space. No package dependencies were installed into the Pi system Python.

## Comparison with current benchmark evidence

| New test | Existing evidence | What it adds | Readiness |
| --- | --- | --- | --- |
| IFBench | IFEval scores already recorded for active/candidate models. | New verifiable instruction constraints and optional two-turn constraint isolation. | `bench-ifbench` registered; official loose/strict scorer, 300-case offline verifier pass, managed one-case smoke. |
| BFCL V4 | Custom tool-plan and tool-use cases; `bench-agent` has only harness validation, no real-model run history. | Standardized tool selection, arguments, abstention, parallel and multi-turn categories. | `bench-bfcl` registered for simple Python, parallel, and irrelevance; three one-case managed smokes. Multi-turn remains outside this selected suite. |
| RULER | `custom_long_context_extract` and runtime context-reliability/recall checks. | Multi-key, multi-value, variable tracking, word matching, and QA at controlled context lengths; a loaded 1M context alone does not establish effective use. | `bench-ruler` registered with pinned Qwen4 compatibility tokenizer and source assets; managed four-task one-case smoke completed. Original RULER pipeline, distinct from NeMo-Skills RULERv2. |
| LiveCodeBench | HumanEval+ and MBPP+ scores, plus older catalog entry for LiveCodeBench with no run record. | Dated executable coding problems; full v6 has 1,055 unique questions. | `bench-livecodebench` registered; official OpenAIChat prompt, extractor and executable checker; one-case managed smoke completed. |

`benchmark_catalog.json` already names BFCL V4, RULER, and LiveCodeBench. The four new suite methods are registered in `benchmark_methodologies.json` and `docker/suite_contracts.json`. The source-of-truth model score ledger still has no validated rows for these four; smoke results live only in per-suite and campaign receipts. IFBench is not yet a research-catalog entry.

## Lean evaluation policy

These are four different capabilities, not four mandatory additions to every model run. Keep Phase 9A's existing scored suites frozen for comparable history. Run new tests when their result can change a model's intended role or an important capacity claim.

| Capability decision | Default evidence | Additional test and trigger |
| --- | --- | --- |
| General reasoning, reading and knowledge | Existing BBH, DROP, MMLU-Pro and related reasoning scores | No new suite from this acquisition. |
| Precise instruction following | Existing IFEval | IFBench for serious candidates and close finalists. Run both on a few leaders once; use the newer test routinely only if it changes decisions. |
| Tool use | Existing local tool cases and workflow acceptance | BFCL V4 for brain/tool-facing models. Use selected categories with fixed sample IDs; retain local cases for rig-specific behavior. |
| Coding | Existing HumanEval+ and MBPP+ | LiveCodeBench `v6` slice (175 problems) for coding finalists or close scores. It measures contest-style generation, not repository edits. The newest downloaded problems date to March 2025, so do not claim temporal contamination protection for models released in 2026. |
| Useful long context | Existing load, depth-recall, latency and memory checks | RULER for models offered at large contexts. Run a bounded matrix at practical lengths and frontier lengths; synthetic task quality and hardware fit remain separate results. |
| Runtime and application fit | Existing rig telemetry, concurrency and custom workflow cases | Continue on intended deployment profile; none of the four substitutes for these checks. |

The best first paired comparison is Qwen4 35B A3B versus Qwen3.6 35B A3B. Start with IFBench and selected BFCL V4 categories because instruction and tool reliability affect the brain role. Add RULER if the decision includes large-chat claims; add LiveCodeBench if coding rank matters after EvalPlus. Record exact GGUF, placement, context, prompt, sampler, reasoning mode, generation budget, dataset revision, sample IDs and separate per-test scores.

Combine test scheduling and receipts into one managed campaign when convenient. Do not combine unlike metrics into one overall quality score: a tool-calling gain cannot cancel a long-context failure. NoLiMa is a targeted follow-up if RULER's literal-retrieval tasks look too easy; it is not part of the routine four-test set.

Do not promote the one-case adapter smokes into model-selection scoreboards. Choose full or bounded validated campaigns after reviewing the suite receipts and intended model roles.

## Executable suite contract and validation

The frozen selections are `suites/ifbench_v1.json`, `suites/bfcl_v4_selected_v1.json`, `suites/ruler_practical_v1.json`, and `suites/livecodebench_v6_lite_v1.json`. Their executable containers are under `docker/bench-ifbench`, `docker/bench-bfcl`, `docker/bench-ruler`, and `docker/bench-livecodebench`. Each is registered in `docker/suite_contracts.json` and `benchmark_methodologies.json`. The documented authoring sequence is in `docker/SUITE_CREATION.md`.

The Pi builds the portable campaign package; the rig image build contexts are deployed copies on shared storage. The verified rig package is `/home/bryan/benchmarking-campaign-20261204-v2/benchmarking-campaign`. `scripts/active/run_campaign.py` now treats all four as direct-record suites, so non-smoke package runs write reviewable campaign-local ledgers rather than the canonical model score ledger.

Validation completed: suite contract and profile tests; 49 campaign regression tests; image label and CLI checks; scheduler dry run showing all four Docker commands and isolated record paths; official IFBench scorer on all 300 frozen inputs with synthetic answers; official BFCL AST checker positive/negative fixtures; one-case RULER generation for all four practical tasks; scratch-ledger recorder calls for all four suites. Reusing completed one-case run names against an unreachable endpoint succeeded for all four suites, confirming case-level resume without model calls. RULER aggregate progress counting was corrected after the four-task smoke and its summary was refreshed through that resume path.

Managed one-case Qwen4 receipts:

| Suite | Campaign receipt | Observed smoke result |
| --- | --- | --- |
| IFBench | `logs/benchmarks/campaigns/history/optional_suite_fix_smoke_20261204/optional-suite-fix-smoke-20261204/` | 1 completed, loose accuracy 0/1; the first prompt has a complex keyword-count constraint. |
| BFCL V4 selected | `logs/benchmarks/campaigns/history/optional_suite_adapter_smoke_20261204/optional-suite-smoke-20261204/` and `logs/benchmarks/campaigns/history/optional_suite_fix_smoke_20261204/optional-suite-fix-smoke-20261204/` | Simple Python 1/1, parallel 1/1, irrelevance 1/1, with raw native tool calls retained. |
| RULER original | `logs/benchmarks/campaigns/history/ruler_adapter_smoke_20261204/ruler-adapter-smoke-20261204/` | Four tasks completed at 8,192 target tokens: multi-key 1.0, multi-value 0.75, variable tracking 1.0, common-word extraction 1.0; actual prompt sizes 7,491?8,140 tokens. Campaign `ruler_all_tasks_smoke_20261204/ruler-all-tasks-smoke-20261204/`. |
| LiveCodeBench v6 lite | `logs/benchmarks/campaigns/history/optional_suite_fix_smoke_20261204/optional-suite-fix-smoke-20261204/` | 1 executable problem completed, pass@1 0/1; checker detail identifies a wrong output, not a harness error. |

NVIDIA labels the older requirements and evaluation workflow in its README deprecated; that wording applies to the workflow, not a finding that the original synthetic tasks are unusable. RULER uses the original pinned generator because the recommended `rulerv2-ns` branch delegates to NeMo-Skills and its own model-serving pipeline. This suite is labeled original RULER, not RULERv2. It uses tokenizer revision `849378c8db0d4537b7c6731738147378729d8920`, an official Paul Graham corpus with SHA-256 `58e352531a80cef2d22c205dbebfbfd64a8afe55a32434de845f200718756c65`, and the official Git LFS English vocabulary with SHA-256 `affcd6d45fdf3cc843d585c99c97ad615094e760e6c4756b654bab6c73bc2eca`. Generated fixtures are deterministic, shared and hashed before scoring. The target lengths are tokenizer-based; each model's actual endpoint prompt token count is recorded.

## Limit-50 Qwen4 provisional campaign (2026-12-05)

Qwen4 35B A3B Q4_K_M ran on GPU 0 with a shared 16K context runtime. The managed manifest is `campaigns/qwen4_optional_suites_l50_20261205.json`. `--limit 50` means 50 IFBench prompts, 50 cases in each of three BFCL categories, 50 LiveCodeBench problems, and 50 generated cases in each of four original-RULER tasks at 8K target length: 450 case evaluations total. Fixed-pool maxima are IFBench 300, BFCL selected categories simple Python 400 / parallel 200 / irrelevance 240, and LiveCodeBench v6-lite 175. RULER has no fixed pool maximum; its practical preset normally uses 10 per task-length cell at 32K and 128K. This 8K run measures suite throughput and basic retrieval, not long-context quality at those larger lengths.

| Suite | Provisional result | Managed block time |
| --- | --- | --- |
| IFBench | Loose accuracy 23/50 (46%). | 288.2 s, including initial Qwen4 load. |
| BFCL V4 selected | Simple Python 44/50 (88%); parallel 31/50 (62%); irrelevance 37/50 (74%). | Initial block 178.6 s; recovery suite 16.8 s, plus reloading Qwen4. |
| LiveCodeBench v6-lite | Pass@1 23/50 (46%). | 272.5 s. |
| Original RULER at 8K | Multi-key, multi-value, variable tracking and common-word extraction: each 50/50. Actual prompt sizes were about 7.5K?8.1K endpoint tokens. | 799.2 s (13.3 min). |

The first managed run occupied 1,608.9 s (26 min 49 s). BFCL initially stopped after 43 irrelevance cases when Qwen4 emitted malformed tool-argument JSON; completed case files were preserved. The adapter now records that output as incorrect rather than failing, under methodology version 1.0.1 (`bfcl-v4-native-tools-ast-v2`). The BFCL-only recovery reused 143 completed case files, scored the malformed case as invalid, and finished its own managed run in 54.1 s. The two jobs together occupied 27 min 43 s; elapsed wall time from first launch to final recovery was 29 min 1 s, including the gap between jobs. The first job's top-level state is `interrupted` because it shared an owner with campaign cleanup; its IFBench, LiveCodeBench and RULER blocks have completed exit-0 receipts, and BFCL's clean recovery campaign completed exit 0. The manager released all Qwen4 leases.

First campaign receipt: `logs/benchmarks/campaigns/history/qwen4_optional_suites_l50_20261205/qwen4-optional-l50-20261205/`. BFCL recovery receipt and its three-row methodology-1.0.1 ledger: `logs/benchmarks/campaigns/history/qwen4_bfcl_l50_recovery_20261205/qwen4-optional-l50-20261205/`. The 50-case slices are provisional, not full benchmark scores; BFCL categories and RULER tasks remain separate metrics. The earlier five-case manifest was canceled during model loading before any suite ran, and its manager owner was unloaded. All four suites now guard against duplicate ledger rows when a completed non-smoke run resumes against the same record path.

## Qwen4 optional-suite settings A/B (2026-12-05)

The four optional suites use fixed suite-owned prompts and greedy temperature-0 requests; Qwen4's registered system prompt and `inference.max_tokens=512` are not injected into them. Tune model launch settings only when a measured failure suggests a change, and keep suite output ceilings explicit in each receipt. These are paired provisional comparisons on the same case IDs, not new model defaults. The 16K, GPU0, `--reasoning off` profile remains the control.

| Experiment | Matched control | Variant | Decision |
| --- | --- | --- | --- |
| LiveCodeBench output ceiling | 2048 tokens: 23/50 pass@1, 265.6 s suite time. | 4096 tokens: 23/50, 313.5 s suite time; no case gained or lost. | Keep 2048. Four control completions reached the cap, but the longer output still failed those cases and cost 18% more suite time. |
| BFCL llama Jinja tool template | First 20: simple Python 18/20, parallel 13/20, irrelevance 15/20. | `--jinja`, same first 20: 18/20, 13/20, 15/20. Substantive response content and tool name/arguments were identical in all 60 paired cases; random tool-call IDs varied. | No evidence to add `--jinja` to Qwen4's registered profile. |

The first two-block manifest is `campaigns/qwen4_optional_settings_ab_20261205.json`; its LiveCodeBench block completed exit 0, but BFCL stopped before loading because the campaign runner passed a flag-valued `--args` as a separate CLI token. The generic handoff now uses `--args=<value>`, with a regression assertion in `tests/test_campaign_runner.py`; all 35 campaign runner tests and suite contract validation passed. Portable package v4 was built and verified on the rig. The BFCL-only recovery manifest `campaigns/qwen4_bfcl_jinja_l20_20261205.json` completed exit 0. No lease remains. Managed receipts are under `logs/benchmarks/campaigns/history/qwen4_optional_settings_ab_20261205/qwen4-optional-settings-ab-20261205/` and `logs/benchmarks/campaigns/history/qwen4_bfcl_jinja_l20_20261205/qwen4-bfcl-jinja-l20-20261205/`; raw case receipts are in each suite's `history/` directory.

Next useful questions: IFBench's first 50 mostly exercise counts and word placement; read the full category mix before testing another model setting. BFCL's remaining misses are semantic tool-choice and multi-call errors, not output truncation. Original RULER scored 200/200 only at 8K, so the next RULER run should raise the target length to 32K and 128K rather than change a launch flag to chase an already perfect 8K score. Large-context results must record actual endpoint prompt tokens and use a context size that fits each target length.

## Qwen4 optional-suite tuning laps (2026-12-05)

Follow-up variants used the same Qwen4 Q4_K_M GGUF, llama.cpp b12977, GPU 0, frozen suite cases, and temperature-0 requests. Each manifest records its launch settings. Scores below are matched prefixes; they are optimization evidence, not claims for each full benchmark pool.

| Suite / setting | Matched default | Variant | Decision |
| --- | --- | --- | --- |
| IFBench first 30, thinking with a 512-token reasoning budget | 11/30 loose | 11/30; two gains and two losses | Keep default reasoning off. Unrestricted thinking failed on case 3 when all 2048 output tokens went to reasoning and no visible answer remained. The 512 budget prevented the empty response but gave no score gain. |
| BFCL V4 first 50 per category, thinking on, default 512 output tokens | Simple Python 44/50; parallel 31/50; irrelevance 37/50 | 48/50; 44/50; 37/50. Parallel gained 13 paired cases and lost none; simple gained five and lost one; irrelevance gained four and lost four. Variant suite time 251.8 s. | Preserve a separate provisional `tools_thinking` model profile. This result supports tool-heavy use; it does not justify a global thinking default. |
| LiveCodeBench v6-lite first 50, thinking on with 512 reasoning budget and 4096 output tokens | 23/50 pass@1 in 313.5 s at 4096 output tokens | 21/50 in 308.7 s; three gains and five losses | Keep default reasoning off and the suite's 2048-token output ceiling. Unrestricted thinking stopped on the second problem with an empty visible code response even at 4096 output tokens. |
| Original RULER target 32K, default reasoning off | 8K was 50/50 per task | 2/2 for each of four tasks at 32K; actual prompts 32034?32723 tokens; suite time 149.6 s | Depth smoke passes; eight cases are too few for a reliable score. |
| Original RULER target 128K, default reasoning off | No previous 128K suite score | 1/1 for each of four tasks; actual prompts 130340?131014 tokens; suite time 292.5 s | Depth smoke passes; four cases are too few for a reliability claim. |

The tool-use profile is `qwen4:35b-a3b` with registry profile `tools_thinking`, which inherits the default 16K GPU0 launch and changes `extra_args` to `--reasoning on`. Benchmarking model-library export and Orchestration import both validate at source SHA-256 `e992436860298f29b4eec2913ac173cecaf2d3a3bd447270093c241049de5706`; the rig import resolves the profile and `rigctl fit --profile tools_thinking --gpus 0 --ctx 16384` reports a fit. The v5 portable campaign package was verified on the rig. The named-profile smoke completed exit 0 on two BFCL parallel cases; both passed and contained visible `reasoning_content`, including the second case that the default missed. The routine default remains `--reasoning off`, and no role routing was changed.

Managed manifests: `campaigns/qwen4_optional_reasoning_probe_20261205.json`, `campaigns/qwen4_optional_reasoning_ab_small_20261205.json`, `campaigns/qwen4_optional_reasoning_budget512_probe_20261205.json`, `campaigns/qwen4_optional_reasoning_budget512_ab_20261205.json`, `campaigns/qwen4_bfcl_reasoning_l50_20261205.json`, `campaigns/qwen4_lcb_reasoning_budget512_l50_20261205.json`, `campaigns/qwen4_ruler_32k_smoke_20261205.json`, `campaigns/qwen4_ruler_128k_smoke_20261205.json`, and `campaigns/qwen4_tools_thinking_profile_smoke_20261205.json`. Each managed receipt is under `logs/benchmarks/campaigns/history/<manifest-name>/<run-id>/`; suite raw responses, per-case checks, and task summaries are under the corresponding `logs/benchmarks/bench-*/history/` directory. The unrestricted-thinking IFBench and coding blocks are explicit failed harness runs due to empty visible completions; their BFCL sibling completed and its 20-case result was 17/20 parallel versus 13/20 default. The failed blocks are not model accuracy rows. All completed campaigns released their GPU lease.

## Additional model cohort (2026-12-05)

Qwen3.6 35B XL and four worker models completed managed optional-suite smokes, followed by a matched Qwen3.6 50-case comparison and 20-case runs for three workers. Scores, sample limits, native-tool failure detail, and parallel GPU evidence are in `reports/OPTIONAL_SUITE_COHORT_2026-12-05.md`.
