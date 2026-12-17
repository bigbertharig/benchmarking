# bench-agent

Executes model-issued tool calls instead of grading tool plans as prose. Each
case runs a bounded OpenAI-compatible tool loop, validates arguments against the
current schema, executes a deterministic local tool, returns the observation to
the model, and scores the final answer.

## Coverage

| Category | Cases | Signals |
| --- | --- | --- |
| Planning | `agent_plan_sequence` | Ordered plan correctness, kept separate from execution |
| Core execution | selection, arguments, execution, observation | Tool choice, semantic arguments, schema validity, execution, observation use |
| Recovery | transient rejection, malformed-interface prompt | Error observation use and successful retry |
| Multi-tool | lookup then conversion | Dependency ordering and observation propagation |
| No-tool | `agent_no_tool_needed` | Avoiding unnecessary calls |
| MCP-style mutation | renamed tool/argument, required field, changed return, ambiguous names | Reliance on current definitions instead of memorized interfaces |

The executable tools are local and deterministic. Artifact operations are
confined to a per-case sandbox. No shell command or external network tool is
exposed to the model.

## Scoring

Execution traces preserve separate component scores:

- `tool_selection`
- `argument_accuracy` when the case declares semantic argument expectations
- `schema_validity`
- `execution_success`
- `observation_interpretation`
- `recovery_success` for recovery cases
- `final_task_success`

Planning cases emit `plan_correctness` and `final_task_success` only. The JSONL
row uses the mean of relevant components as `raw_harness_score` and stores final
task success as `normalized_answer_score`.

## Build

Run on the rig:

```bash
cd /mnt/shared/plans/shoulders/benchmarking/docker/bench-agent
docker build -t bench-agent .
```

## Smoke

Load the model through benchmark mode first, then run:

```bash
docker run --rm --network host \
  -v /mnt/shared:/mnt/shared \
  -v /mnt/shared/logs/benchmarks/bench-agent/history:/results \
  -v /mnt/shared/plans/shoulders/benchmarking:/benchmark-scripts:ro \
  bench-agent \
  --model qwen3.5:4b \
  --runtime-base http://localhost:11435 \
  --cases agent_tool_select,agent_tool_recovery,agent_no_tool_needed \
  --run-name qwen35_4b_agent_smoke_v1 \
  --hardware-id rig-gpu1-gtx1060-6gb \
  --max-tokens 64 \
  --run-class smoke
```

Run all cases by omitting `--cases`. Use `--limit N` only for harness smoke
runs; label those runs `smoke`. `--max-tokens` defaults to 256 and is recorded
with the result; use 64 for short thermal-safe smoke checks.

## Outputs

```text
/results/bench-agent_<model>_<run-name>/
  summary.json
  <case-id>.json
  sandboxes/<case-id>/
```

Each case trace contains assistant messages, tool calls, argument validation,
execution/error state, final text, and component scores. Endpoint/harness
failures are recorded as schema-v2 failures rather than zero model scores.

## Local Validation

The unit tests run selection, recovery, and no-tool cases through a localhost
mock endpoint and test schema enforcement plus artifact confinement:

```bash
python3 -m unittest tests.test_agent_harness -v
```

This validates the harness protocol, not real-model quality or the Docker image.

## Short worker diagnostics

Run from the repository root on a reserved, idle benchmark endpoint. Use a
fresh results directory per variant. This example assumes the existing local
server exposes the OpenAI API under /v1 and reports usage and finish reasons.

```sh
python3 -B docker/bench-agent/run_agent_benchmark.py \
  --cases-file docker/bench-agent/agent_cases.json --model "$MODEL" \
  --hardware-id "$LANE" --runtime-base "$BASE" --results-dir "$RESULTS" \
  --run-name explicit-4k --run-class smoke --no-record \
  --worker-workload worker-4k --metric-format
```

Run once without `--metric-format` for the original prompts. That option only
adds country code and numeric formatting instructions to metric tasks. Leave
the deterministic tools, expected values and score formula fixed. Repeat at
`worker-8k` to check output pressure. Both profiles use the
[workload ladder](../../docs/examples/context_workloads.json) from the checkout.
The standalone image retains its existing defaults. Worker diagnostics cannot
publish scores. Keep the private traces on the experiment drive.

Each model response has its own output cap. The prompt check includes all
history as reported by the server. This is retrospective measurement on an
already admitted slot. It does not resize the server, fill a window or enforce
admission. An accepted case needs a perfect legacy score, reported usage in
budget for every turn, no length finish, a visible final answer and a normal
stop. Use `task_success` for completed work. It applies the same delivery
checks to the final task verdict, allowing successful recovery after a fault.
The `accepted` flag is stricter and requires a perfect average even on the
deliberately failing first call of the recovery case. Count errors and incomplete loops in the denominator. Treat acceptance
as a screen since keyword matches alone cannot verify an arbitrary answer.
The shell exit status reports harness errors. Inspect the case rows separately.

## MCP connection smoke suite

Use `--cases-file /opt/bench/mcp_cases.json --no-record` with the usual model and runtime parameters. The seven offline cases measure selection from a mixed tool list, typed arguments, an ordered lookup, transient error recovery, a one-call context budget, respect for approval requirements and a two-source answer. The model sees synthetic tool schemas and responses. The suite makes no provider requests. Test actual MCP negotiation and schema drift with the Gateway integration tests.

Check final_task_success separately from the mean. The intentional first error counts against execution_success even after successful recovery. The context trace includes tool characters and per-turn prompt tokens when supplied by the model server. Treat the one-call score as a lookup budget. Use traces to compare actual token use across models.
