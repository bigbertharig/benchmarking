# External repositories

This index follows outside runtimes and benchmark suites used or investigated
by this repo. It complements the [model library](MODEL_SELECTION.md), whose
registry tracks model files and sources. The runtime review was on 2026-11-15 and suite acquisitions on 2026-12-04. See [current heads](#upstream-watch).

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

Paths below are under `/mnt/shared/plans/shoulders/benchmarking/` on the Pi.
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

## Review and attribution trail

- The [CPU ring](tools/opt07/ring/Cargo.toml) links the mesh-engine crate
  from Luca Persichini?s [Carillon at 9f838724](https://github.com/lucapersichini/carillon/tree/9f8387247c3260b1637e5fb9649655f1b4795265).
  Retain its [upstream notice](https://github.com/lucapersichini/carillon/blob/9f8387247c3260b1637e5fb9649655f1b4795265/LICENSE).
  Recheck reduction correctness and matched ARM throughput after changes.
- [Basalt at 986919fe](https://github.com/jesdga95/basalt/tree/986919fed406afd71213e02418ae85f9875cac50)
  informed pool and reclaim design. [TensorFold at 3accfe34](https://github.com/aktor-lab/TensorFold/commit/3accfe344afd72063d806594301e9d293e14a0a8)
  is a representation reference. See [research notes](docs/INFERENCE_RESEARCH.md).
- The Pi llama.cpp branch `feature/independent-chat-bindings` adds local
  3376eb34e022 on top of 1579b0254. The original patch remains in the private archive.
  Likewise m10dis 71c69e3a2296 is a local research branch. Compare the
  upstream branch first and preserve local commits in a separate worktree.
- Keep published suite snapshots fixed. Record revised data, runner and
  scorer versions as a separate comparison. The watch covers project-level
  GitHub references in tracked docs, selected code and manifests. Check
  non-GitHub sources, citations without URLs and package lockfiles separately.

## Upstream watch

Credit belongs to each linked project and its contributors. The table includes
design references as well as direct integrations. A head is an observation
of the default branch, independent of the revision reviewed, built or deployed.
Keep source notices and the license at the exact revision for copied work.
Track model and dataset terms separately. For design-only references, review
the relevant change before proposing local work. Never merge unrelated histories.

From this checkout run `python scripts/integration/upstream_watch.py` to compare this repository's own watch list. Use `--offline` for citation coverage and
`--refresh` to record new observations. Review the diff and record any
adoption with a pin, local changes and regression evidence before committing.
An unresolved lookup keeps the previous observation. Check moves or access
before changing its source. The UTC date is the last successful observation.

| Project and credit | Use or research topic | Observed default branch and revision | UTC date |
|---|---|---|---|
| [aktor-lab/Qwen4-TensorFold-FITQ](https://github.com/aktor-lab/Qwen4-TensorFold-FITQ) | Qwen4 representation experiment | [main f7a066d5ba6b](https://github.com/aktor-lab/Qwen4-TensorFold-FITQ/commit/f7a066d5ba6bf398207c72b2c88a0de143f73134) | 2026-12-14 |
| [aktor-lab/TensorFold](https://github.com/aktor-lab/TensorFold) | Low-bit inference design | [main 6d0a128b0cde](https://github.com/aktor-lab/TensorFold/commit/6d0a128b0cde35aa091bda933577cfced3519b8a) | 2026-12-14 |
| [allenai/IFBench](https://github.com/allenai/IFBench) | Instruction-following suite | [main 36e538d6c7fd](https://github.com/allenai/IFBench/commit/36e538d6c7fd293a810c662db36f2e359f87855d) | 2026-12-14 |
| [axiopaladin/ButterflyRack](https://github.com/axiopaladin/ButterflyRack) | Physical rack design | [main c5260b13cc34](https://github.com/axiopaladin/ButterflyRack/commit/c5260b13cc34d19093a91ae60c0cd44c3ac95263) | 2026-12-14 |
| [Chaussure-sous-tes-pieds/Strata](https://github.com/Chaussure-sous-tes-pieds/Strata) | Alternate Strata research lineage | [main f60fcb314f0e](https://github.com/Chaussure-sous-tes-pieds/Strata/commit/f60fcb314f0e6e58f0609fbcd1b1e83eb263e800) | 2026-12-14 |
| [crgregersen/m10dis](https://github.com/crgregersen/m10dis) | Within-expert sharding, Pi review 71c69e3a2296 | [main cb5e8b777b32](https://github.com/crgregersen/m10dis/commit/cb5e8b777b3230d0880b8f81fe3f4c99d74040bb) | 2026-12-14 |
| [eembc/coremark](https://github.com/eembc/coremark) | CoreMark CPU benchmark | [main 96a71e474305](https://github.com/eembc/coremark/commit/96a71e474305e2ba177bcc5427a46f5429582bc8) | 2026-12-29 |
| [EleutherAI/lm-evaluation-harness](https://github.com/EleutherAI/lm-evaluation-harness) | Evaluation task runner | [main f50cdef2834b](https://github.com/EleutherAI/lm-evaluation-harness/commit/f50cdef2834b9df0abc6cf3fdc1f52a5987aaad6) | 2026-12-14 |
| [evalplus/evalplus](https://github.com/evalplus/evalplus) | Python coding suite | [master 26d6d00bb1fd](https://github.com/evalplus/evalplus/commit/26d6d00bb1fd0fa37f39c99d5290da67891d1c5e) | 2026-12-14 |
| [gary23w/f-ck_data_brokers](https://github.com/gary23w/f-ck_data_brokers) | Frozen retrieval evaluation source | [main e60a35ab63f2](https://github.com/gary23w/f-ck_data_brokers/commit/e60a35ab63f2f92e23e7aca1fd8ec5cdf159da85) | 2026-12-29 |
| [geerlingguy/mini-rack](https://github.com/geerlingguy/mini-rack) | Rack layout | [master f578f0e35561](https://github.com/geerlingguy/mini-rack/commit/f578f0e355618c68e73e8754ecef8671e64209ea) | 2026-12-14 |
| [ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp) | Inference runtime, Pi source 3376eb34e022 | [master 8d406b03ce1e](https://github.com/ggml-org/llama.cpp/commit/8d406b03ce1e887e2ddee934e00960143bfc9d69) | 2026-12-14 |
| [gpustack/gpustack](https://github.com/gpustack/gpustack) | Scheduling and serving comparison | [main 26906d3ac4d1](https://github.com/gpustack/gpustack/commit/26906d3ac4d19e4ec2272f04c68c325c1bac81de) | 2026-12-14 |
| [Helldez/BigMoeOnEdge](https://github.com/Helldez/BigMoeOnEdge) | Expert placement study 930b2c9 | [main 9d245d5407ed](https://github.com/Helldez/BigMoeOnEdge/commit/9d245d5407ed73d8616636af795c7f61689d807a) | 2026-12-14 |
| [hpcg-benchmark/hpcg](https://github.com/hpcg-benchmark/hpcg) | HPCG reference benchmark | [master 114602d458d1](https://github.com/hpcg-benchmark/hpcg/commit/114602d458d1034faa52b71e4c15aba9b3a17698) | 2026-12-29 |
| [huggingface/transformers](https://github.com/huggingface/transformers) | Model implementation reference | [main fe6b8483e5d7](https://github.com/huggingface/transformers/commit/fe6b8483e5d7d79b2711c94b095ebcb1acb38739) | 2026-12-14 |
| [JaredC01/LabStack](https://github.com/JaredC01/LabStack) | Physical rack design | [main 88a9641ec396](https://github.com/JaredC01/LabStack/commit/88a9641ec396a5446389a9715ea52d8a123b325f) | 2026-12-14 |
| [jazwa/rackstack](https://github.com/jazwa/rackstack) | Physical rack design | [main 8e296e935aad](https://github.com/jazwa/rackstack/commit/8e296e935aad89a6d1a5023da79becc634c10c2d) | 2026-12-14 |
| [jesdga95/basalt](https://github.com/jesdga95/basalt) | Pooling, reclaim and split modes | [main 9388e424eac8](https://github.com/jesdga95/basalt/commit/9388e424eac8dafc26b68bddc8a46679127e90d1) | 2026-12-14 |
| [kellerlabs/homeracker](https://github.com/kellerlabs/homeracker) | Physical rack design | [main e649becfa43e](https://github.com/kellerlabs/homeracker/commit/e649becfa43e8fb7e98fcaf067e2ee1bf03cc2e9) | 2026-12-14 |
| [Kimi-syl/PocketLLM](https://github.com/Kimi-syl/PocketLLM) | Phone worker feasibility | [main 75d7d7fd57ba](https://github.com/Kimi-syl/PocketLLM/commit/75d7d7fd57ba4f55459697391573fe3a8f626edc) | 2026-12-14 |
| [laude-institute/terminal-bench-2](https://github.com/laude-institute/terminal-bench-2) | Terminal tasks | [main 2fd12b88aafd](https://github.com/laude-institute/terminal-bench-2/commit/2fd12b88aafdd04a52c298e3940bcb189f9766d6) | 2026-12-14 |
| [LegendaryFire/strata-slim](https://github.com/LegendaryFire/strata-slim) | Packaging comparison aa776be | [main 7d08c2f7da52](https://github.com/LegendaryFire/strata-slim/commit/7d08c2f7da52a8cf3e75fa8611e91c0c2f574768) | 2026-12-14 |
| [LiveCodeBench/LiveCodeBench](https://github.com/LiveCodeBench/LiveCodeBench) | Code-generation evaluation | [main 28fef95ea8c9](https://github.com/LiveCodeBench/LiveCodeBench/commit/28fef95ea8c9f7a547c8329f2cd3d32b92c1fa24) | 2026-12-14 |
| [LL4nc33/llama-tq](https://github.com/LL4nc33/llama-tq) | Quantized attention study, see turboquant branch | [main d33788c330da](https://github.com/LL4nc33/llama-tq/commit/d33788c330da1b7d4a07d899867ab9710e18d63b) | 2026-12-14 |
| [lucapersichini/carillon](https://github.com/lucapersichini/carillon) | CPU mesh dependency pinned at 9f8387247c32 | [main 9f8387247c32](https://github.com/lucapersichini/carillon/commit/9f8387247c3260b1637e5fb9649655f1b4795265) | 2026-12-14 |
| [meta-llama/llama-models](https://github.com/meta-llama/llama-models) | Model implementation reference | [main 0e0b8c519242](https://github.com/meta-llama/llama-models/commit/0e0b8c519242d5833d8c11bffc1232b77ad7f301) | 2026-12-14 |
| [Minhaj401/localhostai](https://github.com/Minhaj401/localhostai) | Placement, pairing and mobile lifecycle | [main a3a6800ced73](https://github.com/Minhaj401/localhostai/commit/a3a6800ced73c02db0e95ce77497127985558faa) | 2026-12-14 |
| [mudler/LocalAI](https://github.com/mudler/LocalAI) | Local serving patterns | [master 6e1132349b5d](https://github.com/mudler/LocalAI/commit/6e1132349b5d92820a7f6b01ff08120377370e33) | 2026-12-14 |
| [nanocoai/nanoclaw](https://github.com/nanocoai/nanoclaw) | Execution isolation | [main eab515915d92](https://github.com/nanocoai/nanoclaw/commit/eab515915d922f7d9ae3d9d70af8bb6cdfa45e18) | 2026-12-14 |
| [Niko1221/Strata](https://github.com/Niko1221/Strata) | Runtime comparison, Pi source baf16363b440 | [main 68d642db54d4](https://github.com/Niko1221/Strata/commit/68d642db54d4e41054f74ff09d9d173dbcaa446d) | 2026-12-14 |
| [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent) | Memory and long-running workers | [main 25295f77dcbf](https://github.com/NousResearch/hermes-agent/commit/25295f77dcbfb77e3951de43e5093c14041ea4bd) | 2026-12-14 |
| [NVIDIA/open-gpu-kernel-modules](https://github.com/NVIDIA/open-gpu-kernel-modules) | Driver compatibility reference | [main f6913565e860](https://github.com/NVIDIA/open-gpu-kernel-modules/commit/f6913565e860631c94879f463d0f3e0a7e7da9e2) | 2026-12-14 |
| [NVIDIA/RULER](https://github.com/NVIDIA/RULER) | Synthetic context evaluation | [main db43f92ff634](https://github.com/NVIDIA/RULER/commit/db43f92ff634bbce1c33d1fb15858aec4bba509a) | 2026-12-14 |
| [openclaw/openclaw](https://github.com/openclaw/openclaw) | Personal agent and access design | [main c26d497252a2](https://github.com/openclaw/openclaw/commit/c26d497252a22eac2701843bf90cf83c3075ab90) | 2026-12-14 |
| [owid/co2-data](https://github.com/owid/co2-data) | Data import fixture source | [master 22d9a01321dd](https://github.com/owid/co2-data/commit/22d9a01321ddec951b36f2bfc66e05dc6ad50ad8) | 2026-12-14 |
| [princeton-nlp/SWE-bench](https://github.com/princeton-nlp/SWE-bench) | Repository repair suite | [main 02e7a74ffd0b](https://github.com/princeton-nlp/SWE-bench/commit/02e7a74ffd0b707aab73d203fe87bdc7c76afc8e) | 2026-12-14 |
| [QwenLM/Qwen3.8-Flash-Next](https://github.com/QwenLM/Qwen3.8-Flash-Next) | Architecture research | [main a2d8b7b6ebc9](https://github.com/QwenLM/Qwen3.8-Flash-Next/commit/a2d8b7b6ebc9500b13725877f2cefacae5e72e25) | 2026-12-14 |
| [sgl-project/sglang](https://github.com/sgl-project/sglang) | Inference comparison | [main 1bbbc0f215a9](https://github.com/sgl-project/sglang/commit/1bbbc0f215a90eea26a6b3be968c0d20516f8457) | 2026-12-14 |
| [ShishirPatil/gorilla](https://github.com/ShishirPatil/gorilla) | BFCL function calling suite | [main 6ea57973c7a6](https://github.com/ShishirPatil/gorilla/commit/6ea57973c7a6097fd7c5915698c54c17c5b1b6c8) | 2026-12-14 |
| [termux/termux-app](https://github.com/termux/termux-app) | Android experiment environment | [master 29e2f153cbc2](https://github.com/termux/termux-app/commit/29e2f153cbc2434c7a448b16125cd800889ccf15) | 2026-12-14 |
| [turboderp-org/exllamav3](https://github.com/turboderp-org/exllamav3) | Alternative inference lead | [master 813d9d3f1337](https://github.com/turboderp-org/exllamav3/commit/813d9d3f13379770e260b9178a465fcb75ddf6fc) | 2026-12-14 |
| [vllm-project/vllm](https://github.com/vllm-project/vllm) | Alternative serving reference | [main bded28aa0650](https://github.com/vllm-project/vllm/commit/bded28aa0650f16a05562736c4be4169a804b146) | 2026-12-14 |
| [Wallawalla47/Infernix](https://github.com/Wallawalla47/Infernix) | N-gram representation research | [main 571c9736de01](https://github.com/Wallawalla47/Infernix/commit/571c9736de01486e440b757e77eaceaa948f4b23) | 2026-12-14 |
| [Zagitta/gpu-unlock](https://github.com/Zagitta/gpu-unlock) | Hardware feasibility reference | [main 7eb51bccae0a](https://github.com/Zagitta/gpu-unlock/commit/7eb51bccae0a0b7e599e084d971170e9a1e82d0c) | 2026-12-14 |
| [zeroclaw-labs/zeroclaw](https://github.com/zeroclaw-labs/zeroclaw) | Lightweight agent design | [master e4cf0da262d5](https://github.com/zeroclaw-labs/zeroclaw/commit/e4cf0da262d5958b495ad84c0f73bf25a66f04cc) | 2026-12-14 |
