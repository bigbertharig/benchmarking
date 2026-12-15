# Model-library artifact contract

Benchmarking publishes `model_library_export.json` for optional consumer import.
This document owns the artifact format, provenance and compatibility rules. It is not
a requirement to install Benchmarking to run a local model or an external provider.
Benchmarking's registry is authoritative for its evidence; consumers own their executable
configuration and keep explicit local changes separate from imported measurements.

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
| Gateway | Set `GATEWAY_MODEL_LIBRARY` to a copy of the JSON file and restart Gateway, or use the connected controller’s summary | Models and Benchmarks display evidence. Only the controller supplies live offers. |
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
