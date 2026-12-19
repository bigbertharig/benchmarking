# Model qualification status — December 18, 2026

The published library contains 50 models at source digest
`11e9b1411ecf9fbbe6bf4ef778b0b646a1dc9c43547a5287b272c5cb45ef5e7b`.
Gate 8 completes onboarding; Phase 9 capabilities remain independent.

## Registry audit

| Registry state | Count | Disposition |
|---|---:|---|
| Active | 28 | Every active entry now has a reviewed Gate 8 record. Historical-runtime baselines remain labeled as such. |
| Candidate | 4 | Explicit testing only. Two have structured loading records; two have not completed Gate 8. |
| Archived | 17 | Historical evidence stays available. No Gate 8 backfill is required. |
| Invalid | 1 | Excluded from testing and selection. |

Loading records: 29 `ready_for_benchmark`, one `blocked`, and 20
`legacy/untracked`. The legacy count consists of all 17 archived models, the
invalid entry and two candidates that have not completed Gate 8.

## Current generalist cohort

| Model | Gate 8 baseline | Phase 9 evidence | Status and next action |
|---|---|---|---|
| Qwen4 35B-A3B | Ready on `b12977`; 188,416 single-chat limit | 8×16K, 2×64K; repository score 17/24; current 64K speed controls | Current. Preferred generalist remains qualified within the published shapes. |
| Qwen3.8 27B | Ready; 226,048 single-chat limit was established on `b11669`, with current `b12977` verified at 64K | 6×16K, 2×64K and current speed controls; repository score 19/24 | Current for 64K work; the larger ceiling remains tied to its older receipt. |
| Inkling 2 Mini | Ready on `b12977`; 349,440 single-chat limit | 8×16K, 4×64K; repository score 13/24 | Current. Retain as the high-capacity finalist; application quality remains below Qwen4 and Qwen3.8 on this task. |
| K2 Horizon 36B-A4B | Ready on `b12977`; 23,040 solo limit | 2×8K; repository score 8/24; older 83,456 split depth result | Current for the solo profile. A long split route needs its own ordered-device admission profile before use. |

Qwen3.8 is the 27B finalist. The four finalists are Qwen4, Qwen3.8,
Inkling and K2 Horizon.

## Comparison and specialization models

| Model | Current evidence | Required action |
|---|---|---|
| Qwen3.6 35B-A3B XL | Gate 8 ready; older 262K split depth; current `b12977` 64K placement controls | Metadata refreshed. Add 9B or 9D only if it returns to model selection. |
| Nemotron 3.5 Bolt 74B-A9B | Gate 8 ready at 16K; current `b12977` verified at 2×8K multi-GPU; repository score 1/24; historical large distributed contexts | Metadata refreshed. Retain for large-MoE placement research, not repository agents. |
| Gemma 4 12B | Gate 8 backfilled from the 262K three-card depth receipt; current 64K solo and split speed controls also exist | Ready on the historical route. Choose and validate a current route only if it returns to selection. |
| Gemma 4 26B-A4B | Gate 8 ready on current `b12977`: 64K on GPU0, 6,369/61,236-token recall passed; older 262K single-GPU depth remains historical | Ready for basic work at the current 64K limit. Phase 9B and 9D remain independent. |
| Gemma 4 31B | Gate 8 ready on current `b12977`: 64K on GPU0, 6,369/61,236-token recall passed; older 93,440 single-GPU and 262K split depth remain historical | Ready for basic work at the current 64K limit. Phase 9B and 9D remain independent. |
| Ministral 3B | Gate 8 ready at 16K; two-slot 4K and 8K recall failed; repository score 1/24 | Keep as a mechanically scored small-worker control. No broad agent qualification. |

## Candidate decisions

| Model | State | Decision required |
|---|---|---|
| Qwen3.8 Flash Next Q2_0 | Gate 8 loading record is ready; candidate and in testing | Run an application trial before activation. Its Strata recipe remains profile-specific. |
| Qwen3-Coder Next 80B-A3B | Gate 8 blocked by a 6.5 GB CUDA buffer allocation | Keep blocked until a revised managed placement passes a real load. |
| Mellum 2.1 12B-A2.5B | Prior HumanEval+ 83.5%, MBPP+ 72.5% | Passed both 64K recall probes on GPUs 4 and 5. Review for a coding role. |
| Nex N2.5 Mini | Prior HumanEval+ 82.3%, BBH 73.8%, strict IFEval 82% | Advance to 64K depth testing on GPUs 2-6. GPUs 3-6 alone fell 316 MiB short after margins. |
| MiniCPM5 2B | Prior HumanEval+ 0.6%, MBPP+ 1.9% | Archived and removed from the general coding queue. Revisit only for a specific small-worker task. |
| K2 V2 70B dense | Smoke tests only, BBH 11.9%, strict IFEval 20% | Archived and removed from the current queue given the five- to six-card cost and weak early results. Keep distinct from K2 Horizon. |

## Recovered Gate 8 records

Ten active entries had completed depth receipts but no structured loading
record. Their exact historical recipes, usable limits and failures are now in
the registry: Devstral Small 24B, Gemma 4 12B and E4B, GPT-OSS 20B, Llama 3.2
3B, Ornith 1.5 35B-A3B, Phi-4 Mini Reasoning 3.8B, Qwen2.5-Coder 14B,
Qwen3.5 27B and SmolLM3 3B.

Backfill does not make an old route current. Each record says when the runtime
build was not captured, retains failed depth boundaries and requires a current
refresh before a production role changes.

## December 18 follow-up campaign

1. Refresh GPT-OSS 20B and Ornith 35B on the current runtime when the 3090 is
   free; both have strong historical depth and materially different MoE designs.
2. End repository worker testing for SmolLM3 and Gemma E4B. Both scored 0/3
   on [the 64K pilot](results/runtime_experiments/agents64_20261218/small-worker-scores.json).
   Preserve basic chat and depth results. Skip repository concurrency sweeps.
3. Run Qwen3.8 Flash Next through one Phase 9D application trial before an
   activation decision.

The application pilot uses three fixed repository claims (G04-G06) with the
same 65,536-token Harness policy, CPU search tools, replay and citation scoring.
The pilot can identify tool failures. It cannot replace the 24-claim ranking
or establish full-context recall. Capacity probes separately test marker recall
at 10% and 90%. Concurrent jobs share the rig, so timings here are diagnostic.
Review successful cleanup before publishing. A failed cleanup remains in the
original receipt even if a later managed unload succeeds.

Use the qualification CLI for the live view:

```sh
python3 scripts/active/qualification.py report \
  --agents 2 --context-tokens 65536 --input-tokens 49152
```

The report now exposes Gate 8 state alongside independent 9B and 9D gaps.
