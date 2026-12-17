# Model-library artifact contract

Benchmarking publishes `model_library_export.json` for optional consumer import.
This document owns the artifact format, provenance and compatibility rules. It is not
a requirement to install Benchmarking to run a local model or an external provider.
Benchmarking's registry is authoritative for its evidence; consumers own their executable
configuration and keep explicit local changes separate from imported measurements.

See [how to qualify a model](MODEL_QUALIFICATION.md) for test criteria, receipt review and consumer checks.

## Model knowledge artifact

Benchmarking runs `python3 scripts/active/export_model_library.py sync`. The exporter validates its own registry and writes one atomic JSON file. The top level contains:

```json
{
  "schema": "gpu-rig-model-library/2",
  "source_sha256": "sha256 of canonical JSON for all other top-level fields",
  "registry": {"schema": "model-registry/1", "models": {}},
  "load_recipes": {"schema_version": 1, "recipes": {}},
  "models_catalog": {"schema_version": 1, "models": []},
  "subagent_catalog": {"schema_version": 1, "candidates": {}},
  "tuning_profiles": {"models": {}},
  "scenario_library": {"schema": "model-scenarios/1", "rows": []},
  "resolved_profiles": {},
  "resolved_tuning_profiles": {},
  "summary": {"key_tests": [], "models": []}
}
```

`registry.models` is the single model list within this published artifact. It supplies canonical IDs, aliases, candidate/active/archive status, source and size, and named profile definitions. All backend consumers receive active and candidate entries. Active status permits routine dashboard offers and automatic assignment; candidates remain available for explicit tests. `resolved_profiles[model_id][profile]` contains the merged load settings so consumers need no benchmarking Python. `tuning_profiles` and `resolved_tuning_profiles` carry the generated prompt and inference profiles, including resolved aliases, for benchmark suites. `load_recipes` and `subagent_catalog` reference model IDs from the registry; they are research and candidate settings, not competing model lists. A research recipe ID is **not** an executable rig command until orchestration implements it. `summary` is a compact benchmark-owned display projection, not the evidence source. Receipts remain in benchmarking.

The scoreboard and export show the newest successful measurement for each model and test, including smoke results. Each headline carries its run class and sample count so a small recent check is not confused with a larger validation. Both outputs identify the selected run, methodology version, runtime configuration hash, suite, and exact replay command when recorded. Historical measurements remain separate by methodology ID and comparison group. A changed grading method can therefore produce a new headline without erasing the old result. The recorder accepts an explicit reproduce-command argv for new measurements; historical rows without a captured command report null rather than inventing one. Chat capacity and latency come from separate runtime evidence, not quality-score ranking.

Consumers verify `schema` and `source_sha256`, validate the fields they use, and atomically write their own local projection. The hash is over `json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)` encoded as UTF-8, where `payload` omits only `source_sha256`. Importers reject unknown schema versions or a wrong hash. A source hash identifies an exact knowledge snapshot, including changes to summaries or resolved profiles. There is no time-based automatic promotion or implicit runtime dependency on the benchmarking directory.

| Consumer | How to refresh | What it reads |
|---|---|---|
| Orchestration | Run `python3 shared/scripts/sync_model_library.py sync --source /path/to/export-directory`, then repeat with `check` | Resolved profiles, tuning, evidence, candidates and recipes. Its own `model_policy.json` assigns roles and publishes routes. |
| Gateway | Run `python3 tools/sync_model_library.py sync --source /path/to/model_library_export.json`, then repeat with `check`. Display clients can also use the controller summary | Models and Benchmarks display evidence. Only the controller supplies live offers. |
| Harness | Run `python3 tools/sync_model_library.py sync --source /path/to/model_library_export.json` | Planning identities, capabilities, context, candidates and recipes. |

## Version 2

Version 2 removes deployment roles and keyword routing. Consumers reject version 1.
Update the readers and their snapshots together. Keep earlier receipts for reproducibility.
A model promotion changes eligibility. An operator separately chooses route publication
and the controller checks availability when a client requests a load.

The model export and local projections are Active. Unified evidence selection, reviewed
tool-schema digests and integrated release compatibility records remain Planned.
Benchmarking correctness tests belong in this repository; comparative evaluations also
record provider/runtime identity, settings, test revision and durable results.

For managed campaigns, the scheduler passes the exact suite Docker launch argv to each
recording process through `BENCHMARK_REPRODUCE_COMMAND_JSON`; an explicit
`--reproduce-command-json` still overrides it. Direct runs must supply a replay argv
if they want one displayed. Historical records without a command remain unknown.

## Matched interactive placement trials

The optional export field `registry.placement_evidence` carries whole-model
placement timing summaries. Orchestration receives these through the same
hashed library snapshot as the resolved profiles. A warm chat binding trial
with fixed weights, short recall probe, throughput estimate or capacity-only
fit cannot establish the relative costs of placing the weights themselves.

Collect one comparison under `results/runtime_experiments/<campaign>/`. Keep
the trial JSON, an adjacent README.md, measured runtime mappings and cleanup
receipts together. Record the hardware and runtime versions, launch arguments,
power settings, warmup, timing boundary, prompt and output checks, trial order,
observed load and release, free memory before and after, and any exceptions.
Use only Orchestration-managed hardware. Never publish credentials, prompt
contents or private identifiers from an unreviewed run.

The input schema `placement-trials/1` uses these fields.

| Field | Meaning |
|---|---|
| `comparison_id`, `model`, `profile`, `workload` | Unique campaign ID, canonical active model ID, named profile and literal `interactive`. |
| `profile_sha256` | Hex SHA-256 of the exported `resolved_profiles[model][profile]` using the canonical JSON encoding above. |
| `runtime_image`, `gguf` | Exact registry runtime image and filename from the resolved GGUF path. |
| `inventory_generation` | Orchestration's `gpu_scan.generation` with its `sha256:` prefix. Use the same inventory across layouts. |
| `ctx`, `ubatch`, `parallel` | Positive integer total context, microbatch size and slot count observed for this runtime shape. |
| `layouts` | At least two distinct verified model placements. Each has `backend`, `device_uids` in the observed backend order, `tensor_split` and `samples`. The portable runner stores each stable physical UID as `sha256:` followed by its UTF-8 SHA-256 hex digest for local matching. A single card has a null split. Multiple cards use comma-separated positive layer counts. The current Orchestration selector uses CUDA layouts. |
| `samples` | At least three distinct requests per layout. Each includes `input_sha256`, `output_sha256`, positive `elapsed_ms`, `quality` and `cleanup`. Both gates must be true. Hash the complete request including settings and history. Hash comparable output, excluding transport IDs and timing fields. Time the complete request under identical warm and concurrency conditions. Confirm cleanup before setting its gate. |

Run the following from Benchmarking. The first command prints a review pin,
without modifying an export or changing a live placement.

```sh
python3 scripts/active/placement_evidence.py results/runtime_experiments/<campaign>/placement.json
```

A reviewer can include the printed receipt entry in the repository-root
`placement_evidence.json` document, which has `schema` equal to
`placement-review/1` and a `receipts` array of objects containing `path` and
`sha256`. Keep other approved campaigns in that array. Pin only after checking
the underlying records. The tool checks the source bytes and comparison
structure. It cannot independently observe a historical cleanup, verify a
grader or authenticate the operator. An absent manifest leaves the export
unchanged. A changed pin, unmatched request set, output difference, failed
gate or stale profile blocks publication of the new snapshot. Re-review
changed trials or remove stale pins explicitly.

Run the existing model library sync and check, then the Orchestration refresh
documented above. Each layout carries the comparison identity, ordered
binding, sample count, minimum, median and maximum complete request time,
quality gates, source receipt digest and evidence path. Orchestration owns
the live fit, eligibility checks and decision. The trial has no executable
command and conveys no allocation authority.

### Review boundary

Version 1 uses UTF-8 JSON with exactly the fields above. Duplicate keys,
unknown fields, linked manifests and non-finite numbers fail validation.
For example, a reviewer withdraws approval by removing a receipt entry.
Adding a disabled flag rejects the manifest. Each path has one campaign
directory and one JSON filename under `results/runtime_experiments/`.
Use ASCII letters, numbers, underscores and hyphens, with periods allowed
after the first character. Every device UID must be a lowercase SHA-256
digest with the `sha256:` prefix. The exporter rejects raw device IDs.
The checksum detects changes to a pinned file. Authority to edit the
review manifest still belongs to repository maintainers.

### December 17 placement review

The December 6–12 [historical review](reports/PLACEMENT_AND_CHAT_CONTROL_2026-12-06_12.md)
and 23 dated experiment directories from December 6–17 yielded one eligible
whole-model comparison, [Qwen2.5-Coder 7B](results/runtime_experiments/interactive_placement_20261217/README.md).
Keep the following evidence with the decisions it measures.

| Record | Supported decision | Limit on use |
|---|---|---|
| [Qwen4 fixed slots](results/runtime_experiments/native_chat_churn_20261217/README.md) and [deep prompts](results/runtime_experiments/context_tiers_20261217/README.md) | Four concurrent preallocated 16K slots on one 3090 Ti passed isolation and reuse checks. | One weight layout. Check current memory, slot ownership and backend before admission. |
| [Qwen4 independent contexts](results/runtime_experiments/resident_churn_20261217/README.md) | Prefer local context execution for the short alphabet probe. | The 1060 failed the Fibonacci parity check in all three comparisons. Host tests measured active attention with fixed weights. |
| [Ripple, Inkling and K2](results/runtime_experiments/phase9bc_20261215/README.md) | Retain batch 128 on the measured Inkling and K2 shapes. Inkling recall required the 512-token allowance. Ripple's four-card split improved deep recall latency. | Ripple has two depths, one run per depth and divergent shallow output lengths of 7 and 80 tokens. Neither layout meets the three-request parity gate. |
| [Mixed placements](results/runtime_experiments/mixed_workers_20261213/README.md) | Preserve physical order, verify offload, and distinguish single and paired throughput. | Host layers changed within each pair. Combined throughput and single-stream decode use different timing boundaries. |
| [Parallel groups](results/runtime_experiments/gpu_overlap_20261213/README.md) and [replay](results/runtime_experiments/gpu_replay_20261213/README.md) | Independent warm groups benefited from concurrent dispatch. | Model placements remained fixed across serial and concurrent runs. |

## Scenario facts for task and capacity selection

Benchmarking retains [the reviewed inputs](scenario_evidence.json) and
[scoring rules](scripts/active/scenario_evidence.py). Running
`python3 scripts/active/export_model_library.py sync` derives
`scenario_library` under schema `model-scenarios/1`. Its rows carry
model, profile, task, layout, GPU name when known, slots, context per slot,
verified input tokens, status, score, comparison group and evidence ID
and SHA-256. The outer export digest covers this section. See the
[December 17 source notes](results/runtime_experiments/scenarios_20261217/README.md).

A qualified model_only row compares focused code analysis within one
comparison group. Its wildcard profile and zero capacities carry no
authority to launch. A qualified recall row describes a measured layout
and has no task score. Neither the maximum allocated size nor the number
of tested slots establishes a safe runtime maximum. Consumers must
independently check the local profile, admission policy and available
resources. Incomplete and failed observations are diagnostic only.

To add evidence, archive the source, review its provenance and grading,
then add a pin with its exact file digest and applicable identity metadata.
Native and churn evidence also pins the resolved profile and runtime image.
A qualified row applies to the recorded settings only. The importer must
never interpret evidence identifiers as commands. A changed source or
profile requires review before republishing. To retire a receipt, remove
its pin and rebuild the export while retaining the historical evidence.

## Runtime metrics for a fixed workload

Keep task quality, usable capacity and placement speed independent. The
optional `summary.models[].runtime_metrics` array carries one observation
per reviewed receipt. Match the model, profile, runtime image, workload,
window, slot count, ordered GPU types, planned layer counts and microbatch.
Rows retain a receipt SHA-256. A missing row means unmeasured. Do not
average across placements, use the fastest result for every placement,
grant capacity based on speed or use historical GPU names as live routes.

The first comparison is `window-64k-fixed` in
[the workload catalog](docs/examples/context_workloads.json). Use one
resident slot of 65,536 positions, exactly 63,488 input tokens and 2,048
forced output tokens per repetition. The runner sends raw token IDs, uses
temperature zero, disables prompt reuse and ignores EOS. This isolates
long-context execution. It measures neither answer quality nor a realistic
chat response length. Different tokenizers can encode different amounts
of text in the same number of tokens.

- `decode_tps` divides all generated tokens by summed server decode seconds.
- `prefill_tps` divides all prompt tokens by summed prompt processing seconds.
- `end_to_end_tps` divides generated tokens by summed client request seconds,
  including prefill. `request_s` is mean request time. `load_s` is separate.
- `boundary_flags` counts server truncation flags. An exact full-window stop
  is accepted only when both measured token counts exactly match the control.
  Short samples, reused prompt lengths, stale profiles, partial offload and
  failed cleanup cannot supply this comparison.

On the rig, use a fresh output path for each deployment. For example,

```sh
python3 scripts/integration/throughput_run.py qwen4:35b-a3b \
  results/runtime_experiments/example64/solo.json --gpus 0 --repeats 2
python3 scripts/integration/throughput_run.py qwen4:35b-a3b \
  results/runtime_experiments/example64/split.json --gpus 0,3 --repeats 2
```

Check current device identities before selecting indices. Review the
receipt, actual offload, ordered devices, input hashes and release. Copy
the files to the authoritative checkout. Run
`python3 scripts/active/runtime_metrics.py example64/solo.json example64/split.json`
against the exact published source used for the run. Merge the reviewed
pins into `runtime_metrics.json`, preserving existing observations. Use
`python3 scripts/active/runtime_metrics.py --report` to review measurements.
Publish and sync consumers as in [qualification](MODEL_QUALIFICATION.md#publish-and-verify).

Run `python3 scripts/active/runtime_metrics.py --csv > points.csv` to plot
reviewed trials independently of the estimator. Each row is one timed
request. Group by receipt for one placement observation, using total
generated tokens divided by total decode seconds. Repeats quantify timing
variation and do not add new placements. GPU IDs, devices, planned layers,
measured model memory and KV memory use the same pipe-separated order.
Plot the measured fraction of model memory off the 3090 Ti alongside GPU
count and type. Preserve the distinction between mixed and slow-only runs.

`relative_decode` is the trial's decode rate divided by the matching solo
3090 Ti rate. Matching requires one solo trial with the same model, profile
and digest, runtime image, microbatch, fixed workload, trial index and input
hash. An absent or ambiguous baseline leaves both comparison fields blank.
Fit after collection and hold out entire models to test generalization.
No estimate affects measurement, admission or capability qualification.

Orchestration receives the model summary and owns live placement. Gateway
and Harness import compact historical measurements. These results do not
change routing preferences. Compare quality under the same weights, cache
precision, template, sampling, tools and effective budgets. Recheck quality
when changing those or encountering a numerical divergence, timeout or
truncated answer. Benchmark multi-chat throughput separately using elapsed
wall time for the entire concurrent batch.

## Relative placement estimates

`summary.placement_curves` contains advisory decode ratios, hashes of the
reference receipts and the source labels. It travels in the Orchestration
catalog's summary. It never grants a slot, overrides a fit or replaces a
measured placement. A forecast is useful for selecting the next experiment.
Use a matching direct observation in preference to this approximation.

Run `python3 scripts/active/placement_curves.py moe 85.76` or substitute
`dense` and the model's measured solo decode rate.
For an existing measurement run
`python3 scripts/active/placement_curves.py --model qwen4:35b-a3b`.
Use `--profile` for ambiguous baselines and `--json` for automation.
Measured controls are listed independently from estimates. See the
[64K results](results/runtime_experiments/speed64_20261217/README.md).

These are two reference series for sequential GPU layer offload on this
rig. Divide the reference model's split speed by its own solo speed.
For counts between measured points, linearly interpolate seconds per
token and invert. The slow-only endpoint uses its own paired measurement.
The input is a single-stream solo rate at the desired occupied depth.
Never pool speeds from multiple placements to get the baseline.

The MoE reference uses Qwen3.6 35B-A3B with 68,145–68,146 occupied prompt
tokens and 160 generated tokens in October. Counts 0, 1, 3 and 5 use a
131,072 window. The five-1060-only endpoint used an 89,344 window. The
dense reference uses the August Qwen3.6 27B 13-token prompt and 128-token
generation at 8K for 0, 1, 2 and 5 extra cards. Its slow-only endpoint
uses Qwen3.5 4B at 30,384 input tokens on both layouts. This dense proxy
has particularly weak depth coverage. Differences between these series
cannot be attributed solely to architecture.

The reference splits use GTX 1060s. A 1070, different layer share, output
head placement, PCIe link, batch, KV precision, context or runtime build
can shift the result. For example, the [corrected 27B comparison](results/runtime_experiments/qwen27_1070_split_20261112_uuid_long/README.md)
found a 21% decode advantage for the 1070 over the 1060 at the same split.
The CLI shows a separate one-1070 proxy based on that pair. It is a
transfer estimate with no correction for different layer shares. Keep it
out of the 1060 curve and mixed multi-card estimates. Never use this curve for
dynamic KV workers, expert-only placement, tensor parallelism, CPU offload
or concurrent streams. Distinguish loading, prompt evaluation and decode.
