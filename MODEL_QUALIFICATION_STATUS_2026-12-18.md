# Model qualification status — December 18, 2026

The published library contains 50 models at source digest
`774b861c371169e53185db8748913fd7aa6ccc94c8ba0f7f7979afe7ff40124a`.
Gate 8 completes onboarding; Phase 9 capabilities remain independent.

## Registry audit

| Registry state | Count | Disposition |
|---|---:|---|
| Active | 28 | Routine selection requires a reviewed Gate 8 record. Ten active legacy entries still need backfill or retirement. |
| Candidate | 6 | Explicit testing only. Two have structured loading records; four have not completed Gate 8. |
| Archived | 15 | Historical evidence stays available. No Gate 8 backfill is required. |
| Invalid | 1 | Excluded from testing and selection. |

Loading records: 19 `ready_for_benchmark`, one `blocked`, and 30
`legacy/untracked`. The legacy count includes all 15 archived models and the
invalid entry; those 16 do not create onboarding work.

## Current generalist cohort

| Model | Gate 8 baseline | Phase 9 evidence | Status and next action |
|---|---|---|---|
| Qwen4 35B-A3B | Ready on `b12977`; 188,416 single-chat limit | 8×16K, 2×64K; repository score 17/24; current 64K speed controls | Current. Preferred generalist remains qualified within the published shapes. |
| Qwen3.8 27B | Ready; 226,048 single-chat limit was established on `b11669` | 6×16K, 2×64K and current `b12977` speed controls; repository score 19/24 | Refresh the loading summary to distinguish the older depth ceiling from the current 64K runtime. No onboarding rerun is required for 64K work. |
| Inkling 2 Mini | Ready on `b12977`; 349,440 single-chat limit | 8×16K, 4×64K; repository score 13/24 | Current. Retain as the high-capacity finalist; application quality remains below Qwen4 and Qwen3.8 on this task. |
| K2 Horizon 36B-A4B | Ready on `b12977`; 23,040 solo limit | 2×8K; repository score 8/24; older 83,456 split depth result | Current for the solo profile. A long split route needs its own ordered-device admission profile before use. |

Qwen3.8 is the 27B finalist. The four finalists are Qwen4, Qwen3.8,
Inkling and K2 Horizon.

## Comparison and specialization models

| Model | Current evidence | Required action |
|---|---|---|
| Qwen3.6 35B-A3B XL | Gate 8 ready; older 262K split depth; current `b12977` 64K placement controls | Refresh runtime wording. Add 9B or 9D only if it returns to model selection. |
| Nemotron 3.5 Bolt 74B-A9B | Gate 8 ready at 16K; 2×8K multi-GPU; repository score 1/24; historical large distributed contexts | Refresh the exact runtime record. Retain for large-MoE placement research, not repository agents. |
| Gemma 4 12B | Historical 262K split depth and a current 64K solo speed control; registry still describes the older slow-card route | Choose the official Gate 8 route, then run one current managed depth check for that route. |
| Gemma 4 26B-A4B | Gate 8 ready on current `b12977`: 64K on GPU0, 6,369/61,236-token recall passed; older 262K single-GPU depth remains historical | Ready for basic work at the current 64K limit. Phase 9B and 9D remain independent. |
| Gemma 4 31B | Gate 8 ready on current `b12977`: 64K on GPU0, 6,369/61,236-token recall passed; older 93,440 single-GPU and 262K split depth remain historical | Ready for basic work at the current 64K limit. Phase 9B and 9D remain independent. |
| Ministral 3B | Gate 8 ready at 16K; two-slot 4K and 8K recall failed; repository score 1/24 | Keep as a mechanically scored small-worker control. No broad agent qualification. |

## Candidate decisions

| Model | State | Decision required |
|---|---|---|
| Qwen3.8 Flash Next Q2_0 | Gate 8 loading record is ready; candidate and in testing | Run an application trial before activation. Its Strata recipe remains profile-specific. |
| Qwen3-Coder Next 80B-A3B | Gate 8 blocked by a 6.5 GB CUDA buffer allocation | Keep blocked until a revised managed placement passes a real load. |
| Mellum 2.1, MiniCPM5, Nex N2.5 Mini, K2 V2 70B | Candidate with legacy/untracked loading state | Complete Gate 8 only if research priority remains; otherwise retire the candidate entry. |

## Active legacy entries

These active models lack a structured Gate 8 record:

- Devstral Small 24B
- Gemma 4 12B and E4B
- GPT-OSS 20B
- Llama 3.2 3B
- Ornith 1.5 35B-A3B
- Phi-4 Mini Reasoning 3.8B
- Qwen2.5-Coder 14B
- Qwen3.5 27B
- SmolLM3 3B

Do not rerun all twelve automatically. Review existing depth receipts first.
Backfill a Gate 8 summary when the current model still has a role. Change the
registry state to archived when it does not. Active status without a Gate 8
record is the inconsistency this audit exposes.

## Next qualification campaign

1. Refresh the Qwen3.8, Qwen3.6 XL and Nemo loading summaries from existing
   evidence without changing their proven limits.
2. Decide the Gemma 12B official route before its Gate 8 check.
3. Review the remaining nine active legacy entries and either backfill existing
   evidence or archive them.
4. Run Qwen3.8 Flash Next through one Phase 9D application trial before an
   activation decision.

Use the qualification CLI for the live view:

```sh
python3 scripts/active/qualification.py report \
  --agents 2 --context-tokens 65536 --input-tokens 49152
```

The report now exposes Gate 8 state alongside independent 9B and 9D gaps.
