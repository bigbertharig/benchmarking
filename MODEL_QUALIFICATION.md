# How a model qualifies for an agent workload

For a compact, offline audit grouped by the next evidence gap, run

```sh
python3 scripts/active/qualification.py report --agents 2 --context-tokens 65536 --input-tokens 49152 --audit
```

The audit includes archived and invalid entries in inventory counts only.
It checks the published export against the local source. The 9B and 9D gaps
are specific to the requested code-analysis workload. A live fit check still
belongs to the hardware manager. This report never authorizes activation,
publication, a new test or changes to an existing run.

Start repository analysis at **65,536 positions per agent**. For two
agents with 49,152 tokens of actual input each, run this from Benchmarking.
Increase the count only after checking useful depth. The remaining space
allows tool results and generation. Supply the real expected input when
known. The report defaults to 64K capacity and leaves input depth unfiltered
unless specified.

```sh
python3 scripts/active/qualification.py report --agents 2 --context-tokens 65536 --input-tokens 49152
```

Add `--model qwen4:35b-a3b` to focus on one model. Add `--json` for the
evidence IDs, profile, comparison group, device, source digest and placement
comparisons. The command rebuilds the evidence in memory. **Export pending**
means the displayed source and published artifact differ. It never loads a
model, changes an approval or reserves hardware.

| Report finding | Next action |
|---|---|
| activation | Complete [onboarding](NEW_MODEL_INTEGRATION.md) through the working load and review status. Candidate models can run explicit trials. Routine selection requires active status with testing cleared. |
| 9B | Obtain a matching single-GPU fixed-slot recall result. Check slot count, context per slot and verified prompt depth separately. |
| 9D | Run the same frozen repository questions as the comparison group and submit scored grades. |
| check live fit | Both historical requirements are met. Sync consumers and ask Orchestration to plan against the current rig. |
| failed or incomplete | Inspect that evidence ID. Preserve the receipt. Correct the failure or recover missing provenance before retesting. |
| qualified multi_gpu | A working split is documented. The current group planner only imports single-GPU recall shapes. |

The report covers the **code-analysis group planner**. A dash means no
corresponding evidence in this projection. A zero score is a measured
result. Neither general chat availability nor hardware capacity follows
from a task score.

## What each test unlocks

| Phase and test | Evidence required | Effect of passing |
|---|---|---|
| 0–8, [model integration](NEW_MODEL_INTEGRATION.md) | Research, exact model and profile, managed load, valid answers, cleanup, context and depth checks | Reviewed working profile and tested limits. Activation remains a registry decision. |
| 9A, [public campaigns](docker/CAMPAIGN_RUNNER.md#choosing-a-benchmark-group) | Successful suite with sample scope, method and scorer | Comparable score in that suite. Public coding scores do not replace the repository task. |
| 9B, [native slots](scripts/integration/native_slot_capacity.py) | One managed load, observed slot count, matching total context, independent exact answers and successful release | A reviewed single-GPU result supplies a specific slot configuration. The minimum observed prompt length supplies the depth bound. |
| 9B, [slot churn](scripts/integration/native_chat_churn.py) | Observe overlap, refuse excess and stale handles, erase, replace, verify sibling and cleanup | The reviewed four-slot Qwen4 adapter supplies recall evidence. Lifecycle results remain separate from authorization to attach dynamic workers. |
| 9B, [dynamic workers](scripts/integration/shared_kv_capacity_probe.py) | Measured parent and worker costs, reserves, saturation, isolation and return of memory after detach | Input to a separately reviewed shared-service recipe and admission policy. No automatic conversion from fixed slots. |
| 9C, [interactive placement](scripts/integration/README.md#matched-warm-placement) | At least two feasible layouts and three distinct matched requests per layout. Verify output parity, quality, identity and cleanup. | Reviewed placement evidence may change automatic ranking when the live control matches and the winner's worst time beats every alternative's best time. Independent Orchestration approval applies. |
| 9C, tuning, splits, tables, offload and cache tiers | Match model, runtime, depth and workloads. Record physical mappings, high-water memory, correctness, latency and cleanup. | Evidence for profile or recipe review. Analytical results cannot set runtime flags or authorize migration. |
| 9D, [grounded repository answers](results/runtime_experiments/scenarios_20261217/README.md) | Complete all 24 frozen grades under one method. Count missing answers as misses. | A model-level score for this task and comparison group. The planner needs separate 9B evidence and live fit. |

**Qualification is per result.** Passing two and four slots and failing eight
retains the two successful configurations when all three cases have complete
accounting and cleanup. An invalid receipt, missing release or contradictory
status blocks publication. Separate incomplete hardware runs from valid
receipts. Keep the raw evidence for every attempt.

## Run 9B for a named profile

This example is a **hardware test**. Run it on the managed NVIDIA rig
after checking `rig observe` and the [session procedure](BENCHMARK_HARDWARE_SESSIONS.md).
The adapter uses local llama.cpp endpoints and NVIDIA telemetry. It calls
`~/llm-gateway/tools/rigctl.py` through the rig's SSH alias `pi`. Confirm
that connection and model availability first. It waits for the specified
cards. Substitute the approved model, named profile, current device index
and a fresh run ID. Never overwrite an older run.

```sh
RUN_ID="qwen4_slots_$(date -u +%Y%m%d_%H%M%S)"
python3 scripts/integration/native_slot_capacity.py qwen4:35b-a3b \
  --profile default --gpus 0 --case 2x65536 \
  --depth-fraction 0.9 --max-tokens 512 --run-id "$RUN_ID" \
  --output "results/runtime_experiments/$RUN_ID/slots.json"
```

Use a separate run for each per-slot context at the same concurrency.
The runner stops on the first failure. Each case requests total context
equal to slots times context per slot. Verify the profile, GGUF filename,
runtime, microbatch, offload, actual slot count, token usage, distinct
answers and release of the exact profile and lease. Check the device name
against the recorded inventory. The requested fill fraction is a target.
Submit actual measured token counts. Independently check simultaneous
processing with the churn probe when making overlap claims.

Bring the reviewed receipt back to the authoritative Benchmarking checkout,
preserving its path. From that checkout, preview the proposed manifest entry.

```sh
python3 scripts/active/qualification.py propose native "$RUN_ID/slots.json" \
  --id "$RUN_ID" --model qwen4:35b-a3b --gpu-name "NVIDIA GeForce RTX 3090 Ti"
```

Use the actual GPU name for one card. Omit it for a multi-card receipt.
The preview checks the current registered settings. Review the original
launch metadata before pinning. A profile change since the run requires
fresh evidence or recovery of the matching configuration. Unregistered
extra arguments are excluded. Keep tuning experiments in 9C.

## Run 9D for another model

For a 64K comparison, use GitHub Analyzer's `blind_review.py` and
`score_blind_review.py` with `--wide64 --only <model>` on a fresh copy
of the frozen inputs. This arm uses six times the retrieval text per
round with unchanged round and answer limits. Record peak usage, tool
coverage, final-answer completion and output cutoffs. Keep these scores
separate from the legacy CSV importer and preserve its comparison group.
See the [working-context trials](results/runtime_experiments/working64_20261217/README.md).

### Harness research at 64K

The task `repository_review` uses comparison group
`harness_26930d3_64k_24`. It uses the same 24 frozen claims with a different
research policy from the earlier blind trials. A model has five research
rounds, 24 tool calls, 49,152 characters of evidence, 2,048 generated tokens
per turn and one final repair. Use the repository tools for G01 through G12
and the privacy tools for S01 through S12. Score all 24, including misses.

The operator replays the question, tool outputs, and answer validation against
the frozen index with a separate key. Preserve the raw receipts on the rig.
Export a sanitized grade file with per-question receipt digests and verified
cleanup. The importer checks its pinned digest, fixture and scorer identities,
the complete grade set, consistent verdicts, and successful release. This
offline check cannot independently reconstruct private source evidence.

A truncated research turn counts toward the cutoff total. A later complete
answer can still earn credit. An unrepaired final truncation earns none.
A structured-output refusal is an invalid turn. If the server withholds
usage, record it as unreported and compute peak usage over reported turns.
Infrastructure failures require recovery before publishing. A pilot cannot
enter the 24-question comparison.

```sh
python3 scripts/active/qualification.py propose repository64 "$RUN_ID/$LABEL.json" --id "${LABEL}_review64" --model "$MODEL"
```

Review the proposed pin before adding it to the manifest. Only active
models enter the scenario projection. Keep unpromoted grades in the results
directory. Use `repository_review` in the planner to select this group.
The planner also requires independently tested slot shapes. Existing
`code_analysis` requests keep the earlier comparison group.

### Historical blind evaluation

The historical group `blind_26930d3_grounded_24` measures independent
retrieval on [one frozen source revision](https://github.com/gary23w/f-ck_data_brokers/tree/26930d3a5a6e4f106cdb40789b8dee218d26d287).
Use the existing GitHub Analyzer blind review fixture, CPU retrieval
tools, 16K context, task order and separate answer key. Retain the
fixture hashes, model settings, tool receipts and cleanup with the run.
The original analyzer CLI targets the original finalists. For a new model,
use an equivalent reviewed adapter and the same scorer. The importer
accepts additional models. It cannot recreate the private fixture or
validate the source citations from grades alone.

Export one CSV per additional canonical model. Retain exactly G01–G12
and S01–S12 once each. Use literal True or False and this header.

```csv
model,task,correct,covered,grounded,cutoff,seen_evidence
```

The scorer checks the verdict, explanation and unique citations to lines
actually returned by the tools. Every required reference span must be
covered. A grounded answer requires correct, covered and seen_evidence.
A cutoff cannot earn grounded credit. Divide grounded answers by 24.
The historical six-column file is supported for the original cohort only.
Keep a changed task set, scoring method or repository in a distinct group
with its own validator. Never relabel different grades as this group.

```sh
python3 scripts/active/qualification.py propose blind "$RUN_ID/grades.csv" \
  --id "${RUN_ID}_code" --model "$MODEL"
```

Use the review run's own ID and model here. A validated score may be low
or zero. It provides ranking evidence without granting a particular slot
count, context, tools or general coding endorsement.

## Publish and verify

**When to update.** Publish and verify the basic one-chat model as part of
[Gate 8](NEW_MODEL_INTEGRATION.md#gate-8-library-update). Passing Gate 8
completes onboarding. Phase 9 means ready for basic work and advanced
testing. Use this same checklist inside each
optional path you run. Each path closes with its own library update.
No other branch is a prerequisite. A model can stop after Gate 8 or after
any update. For example, run 9D and publish its score today. Run 9B
and publish its slot results later if parallel work is needed.

At Gate 8, and whenever a later branch changes the baseline, check the
registry and the recorded loading state from the Benchmarking root.

```sh
python3 scripts/active/model_library.py export
python3 scripts/active/model_library.py check
python3 scripts/active/model_loading_status.py "$MODEL" --check-ready
```

Use the canonical model ID for `MODEL`. Early registration exports
support testing. The Gate 8 update is the official baseline. The loading
check alone does not verify deployment status or publication. Confirm
the model is active, testing restrictions are cleared and consumers
have the reviewed revision before declaring Gate 8 complete.

Apply the evidence steps below only to the kind of result being published.
A baseline or public suite score needs no scenario pin. If a run fails or
adds no eligible change, save the receipt and disposition, preserve prior
qualifications and verify the existing export. Record the unchanged digest
and reason. An interrupted run with unresolved cleanup stays open.

1. Review the original evidence and the preview's derived rows. The
   `propose` command is read-only. Add just the reviewed `proposed_pin`
   object to `receipts` in [scenario_evidence.json](scenario_evidence.json).
   Use lowercase letters, digits, underscores and hyphens for receipt
   folders, file stems and unique IDs. Use a regular file one folder below
   `results/runtime_experiments`. Preserve previous files. Replace the
   reviewed pin explicitly when superseding a score for the same group.
2. For a 9C placement result use the [separate placement review](MODEL_LIBRARY_CONTRACT.md#matched-interactive-placement-trials).
   The runner accepts `--profile` for any registered single-slot profile.
   The workload is still interactive. Review the raw receipt and the
   independent Orchestration projection approval. Slot awards and task
   scores do not change this trust boundary.
3. Run the offline checks below in Benchmarking. Review the export diff,
   especially removed evidence and changed profile identities. Publish
   the same export to the configured source location for each consumer.

```sh
python3 -m pytest -q tests/test_qualification.py tests/test_scenario_evidence.py tests/test_export_model_library.py tests/test_interactive_placement.py tests/test_placement_evidence.py
python3 scripts/active/export_model_library.py what-new
python3 scripts/active/export_model_library.py sync
python3 scripts/active/export_model_library.py check
```

4. Run the following from **each Orchestration checkout** on the controller
   and rig. Then run the Gateway commands from **Gateway**.

```sh
python3 shared/scripts/sync_model_library.py what-new
python3 shared/scripts/sync_model_library.py sync
python3 shared/scripts/sync_model_library.py check
```

```sh
python3 tools/sync_model_library.py what-new
python3 tools/sync_model_library.py sync
python3 tools/sync_model_library.py check
python3 tools/sync_model_library.py query --task code_analysis
```

5. Confirm matching source digests and no pending changes. Ask the
   authenticated Orchestration controller for a read-only plan.

```sh
rig-control request agents.plan --arguments '{"task":"code_analysis","agents":2,"context_tokens":65536,"input_tokens":49152}'
```

Inspect the recommendation, exclusions, evidence IDs and reported
parallelism. Planning checks fresh guards, GPU type, live fit and profile.
Reservation and verification at execution remain mandatory. A plan
does not launch agents. To withdraw an award, remove its approval,
republish and sync both consumers. Retain the original records.

## Next tests to prioritize

The [December 18 status audit](MODEL_QUALIFICATION_STATUS_2026-12-18.md)
is the current queue. Placement research has its own
[canonical index](PLACEMENT_RESEARCH_INDEX.md) and does not need another broad
matrix before model onboarding resumes.

The [four finalists and two comparison models](results/runtime_experiments/ready17/README.md)
have separate single-chat limits, fixed-slot results and grounded review scores.
Re-run the report before spending rig time. For maximum capacity follow the
[full-context and working-context ladders](NEW_MODEL_INTEGRATION.md#phase-9b-shared-weight-chat-capacity).

| Existing observation | Next useful work |
|---|---|
| Qwen4, Qwen3.8 and Inkling | Use the [64K trials](results/runtime_experiments/working64_20261217/README.md) for repository planning. Keep each profile separate. |
| K2 Horizon passed 83,456 on a 3090 Ti plus a GTX 1070 | The 23,040 solo limit still applies in Manager. Validate the ordered split before offering long chats. |
| Nemo passed two 8K slots across four GPUs | Verify occupied depth separately on the historical expert placement. |
| Ministral 3B missed exact labels at two 8K and two 4K slots | Limit further short trials to structured, verifiable tasks. |
| Ripple has two and four slots on a five-card layout | Preserve those results. Multi-GPU planning needs ordered device and split validation plus a consumer before it can use them. |

Reusing a live model, combining models, queueing versus parallel execution
and automatic dispatch need separate tests and Orchestration support.
For each new capability, define the receipt and failure conditions, add a
validator with passing and failing fixtures, document what a consumer
may infer, then test import and live refusal on incompatible hardware.

## Eight-model comparison and parallel runs

Run `python3 scripts/active/cohort_matrix.py` to print the published matrix.
The per-model `summary.models[].qualification` object reports 9A gaps, 9B
slot counts, the fastest measured 9C configuration and 9D scores by method.
An absent score stays blank. A zero remains a measured zero. This comparison
does not change admission, default profiles or placement approvals.

* **9A quality** uses at least 1,350 BBH, 50 each GSM8K, DROP and IFEval,
  280 MMLU-Pro, 164 HumanEval+ and 378 MBPP+ samples. Smoke runs remain
  visible. A full campaign label alone does not establish sample coverage.
  Check scorer groups and unreadable answers before comparing.
* **9B capacity** shows successful independent slots at 65,536 and 131,072
  tokens per chat with at least 75% measured input in every slot. Test two
  at a time first. Split and single-device receipts remain distinct.
* **9C speed** reserves the fastest feasible layout. Use throughput_run.py
  with at least two fixed-window samples, unchanged settings and clean
  release. Compare measured decode rates across qualified layouts. Keep
  the winning profile, layer distribution, hardware and receipt digest.
  Do not substitute a short depth probe, Strata estimate or suite timer.
* **9D repository quality** uses the frozen 24 claims and Harness settings.
  Keep each attempt in its own directory. Review all grades, GPU indices
  and load and release evidence before proposing a repository64 pin.
  Keep the earlier retrieval method separate.

On this rig, generate a quality-only campaign for the secondary cards with
`python3 scripts/active/cohort_matrix.py --quality-gpus 1,3,4,5,6 > quality.json`.
Inspect the actual GPU inventory first. Omit a completed campaign when
`blocks` is empty. Use a fresh portable bundle and run_campaign.py with
`--dry-run` first. The manager still checks each real load. Keep model
file, quantization, template, generation settings and scorer fixed. A split
can change numerical outputs. Retain each block's runtime identity, inspect
unexpected divergence and rerun on the reference placement before claiming
interchangeability. No quality measurement grants placement authorization.

Review campaign_state.json and its ledger, then run
`python3 scripts/active/import_quality.py /path/to/completed-run-directory`.
The import validates successful headline records, preserves method and sample
counts, ignores speed metrics and rejects conflicting identities. A second
import adds no duplicate rows. Follow the publication and consumer checks
above for each reviewed batch. Never run replay commands from ledger data.

### Retrieval diagnostics

Record the Harness policy and tool history alongside each 9D receipt.
Pair observations only after checking the actual questions. Track evidence
found, verdict accuracy, accepted finals, citation coverage, pages, lines,
repair count, early stops and budget exhaustion independently. A local
citation check cannot certify complete evidence coverage. Keep changed
prompts, tools and scoring methods in separate comparison groups. See the
[Qwen4 paired audit](results/runtime_experiments/matrix64_20261219/README.md)
and `scripts/active/retrieval_audit.py` for the original wide-search arm.

### Evaluating shared research settings

For new context-aware reviews, start every model with Harness research
policy v2. Record the actual policy, model file, runtime, context, hardware,
prompt version, tool definitions and scorer. Keep the December 19 matrix
on its frozen policy and preserve its receipts. A v2 score belongs to a
new comparison group. The original repository64 validator stays pinned to
the original scorer.

Use the same claims and placements for both sides of a paired test on
multiple models. Include a dense model and an MoE. Test the change in
research guidance separately from the larger budgets so the reason for
a gain is clear. Compare evidence found, correct verdicts, supported
answers, missing finals, stop reasons, token consumption and time.
Review regressions per model before changing the common baseline.
Only introduce an exception for the specific model and workload that
benefits. Retest it when the common policy changes.
