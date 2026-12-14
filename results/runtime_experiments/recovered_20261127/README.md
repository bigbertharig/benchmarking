# Recovered November 2026 experiments

Historical evidence only. The [compatible set](COMPATIBLE_SET_20261125.json) records the November 25 software and artifact revisions. It does not establish the exact revision used by earlier runs.

Original desktop archive SHA-256 `3c9f4672dfc63f0d51be58dbeb76595ffe2e7af2e843628e3dd7e7b5d7e0c943`. The raw archive stays private.

## Context bounds

Model: `qwen3.8:27b`. Run: `bounds-qwen38-27b-20261124`.
Manager min/max fits and real load/unload checks; no depth or quality probes.

| Group | GPUs | Min ctx/load s | Max ctx/load s | Status |
|---|---|---:|---:|---|
| compact | 0 | 8192 / 55.1 | 226048 / 11.9 | passed |
| ceiling | 0,2 | 8192 / 25.1 | 262144 / 22.1 | passed |

## Context bounds

Model: `qwen3.8:27b`. Run: `bounds-qwen38-27b-g0-g1-20261124`.
Manager min/max fits and real load/unload checks; no depth or quality probes.

| Group | GPUs | Min ctx/load s | Max ctx/load s | Status |
|---|---|---:|---:|---|
| compact_and_ceiling | 0,1 | 8192 / 25.3 | 262144 / 21.8 | passed |

## Vision runs on November 20

| Run | Correct | Cases | Schema pass rate |
|---|---:|---:|---:|
| local-full120-gemma4-12b-q6kl-3090ti-20261120 | 72 | 120 | 61.67% |
| local-full120-qwen35-9b-q3km-1070-20261120 | 80 | 120 | 96.67% |

These runs used different models, quantizations and cards. They cannot isolate a GPU effect. The context checks measure successful loads, not retrieval accuracy or throughput.
