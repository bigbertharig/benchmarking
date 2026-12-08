# External repositories

This index follows outside runtimes and benchmark suites used or investigated
by this repo. It complements the [model library](MODEL_SELECTION.md), whose
registry tracks model files and sources. Runtime references last checked: 2026-11-15; benchmark acquisitions: 2026-12-04.

## Runtimes and placement research

| Upstream | Role | Local source / installed baseline |
|---|---|---|
| [Niko1221/Strata](https://github.com/Niko1221/Strata) | Alternative runtime and memory-placement comparison | Pi source `~/Strata` at `baf16363` (main, one commit after `v0.2.14.1` on 2026-11-15); rig release bundle `/data/bench-staging/strata-v0.2.10` with Control/engine 0.1.56. The source checkout is for review; the rig remains pinned. Start with [Strata memory test plan](STRATA_MEMORY_TEST_PLAN.md) and [placement guide](MODEL_LOADING_AND_CHAT_PLACEMENT.md). |
| [ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp) | Primary inference baseline | Runtime image/build ownership: [llm_orchestration](https://github.com/bigbertharig/llm_orchestration/blob/main/shared/scripts/llama_runtime/README.md). Each comparison must preserve its image digest and flags. |
| [Helldez/BigMoeOnEdge](https://github.com/Helldez/BigMoeOnEdge) | Expert-placement research reference | Local research checkout at `930b2c9` on 2026-11-15; [research gates](EXPERT_TENSOR_SHARDING_RESEARCH.md). |
| [crgregersen/m10dis](https://github.com/crgregersen/m10dis) | Within-expert sharding and peer-transfer research reference | Pi contribution checkout `~/m10dis-pr-work` at `71c69e3` on 2026-11-15; [research gates](EXPERT_TENSOR_SHARDING_RESEARCH.md). |

## Benchmark suite sources

These are cached upstream suites. Their local revisions are snapshots; do not
silently replace them under an existing scored campaign.

Paths below are under `/media/bryan/shared/plans/shoulders/benchmarking/` on the Pi.
See the [benchmark refresh receipt](reports/BENCHMARK_REFRESH_2026-12-04.md) for validation and comparison with existing suites.

| Upstream | Local checkout on shared benchmark storage | Recorded snapshot |
|---|---|---|
| [ShishirPatil/gorilla](https://github.com/ShishirPatil/gorilla) (BFCL) | `repos/bfcl` | `cf12f01` |
| [allenai/IFBench](https://github.com/allenai/IFBench) | `repos/ifbench` | `36e538d6` (2026-12-04; 300 bundled prompts) |
| [ShishirPatil/gorilla](https://github.com/ShishirPatil/gorilla) (BFCL V4) | `repos/bfcl_v4` | `6ea57973` (2026-12-04; 20 V4 task files) |
| [NVIDIA/RULER](https://github.com/NVIDIA/RULER) | `repos/ruler` | `db43f92f` (2026-12-04; synthetic generator) |
| [LiveCodeBench/LiveCodeBench](https://github.com/LiveCodeBench/LiveCodeBench) | `repos/livecodebench`; `datasets/livecodebench_code_generation_lite` | `28fef95e`; dataset `0fe84c39` (2026-12-04; 1,055 problems) |
| [princeton-nlp/SWE-bench](https://github.com/princeton-nlp/SWE-bench) | `repos/swebench` | `fa79f3a` |
| [laude-institute/terminal-bench-2](https://github.com/laude-institute/terminal-bench-2) | `repos/terminal_bench_2` | `53ff2b8` |

## Checking for updates

The source links above are the upstream projects. A local checkout or release
pin is a snapshot, not an automatic update. For a checkout, run
`git -C PATH status --short --branch`, then `git -C PATH fetch origin` and
`git -C PATH log --oneline HEAD..origin/BRANCH` (replace PATH and BRANCH from
the table or the checkout's `git branch -r`). Review release notes and changes
before changing a deployed binary, model recipe, or benchmark baseline. Record
the new source revision and the validation receipt here when adopting it.
