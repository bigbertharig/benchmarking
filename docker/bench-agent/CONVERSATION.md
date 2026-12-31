# Conversational tool awareness v1

Run from the Benchmarking checkout with Python 3.10+ on the inference host.
This diagnostic reuses bench-agent's OpenAI client, schema checks and offline
MCP executor. It requires no container rebuild, operator credentials, real
chat history, writable workspace tools or model loading privileges. Keep
these scores separate from bench-agent v1 and official BFCL results.

## Optional Gateway routing snapshot

On the Gateway, run the following with the Gateway Python environment and
its normal dashboard configuration. The runner and agent_harness.py must be
in the same directory. The export imports the Gateway selector, mobile
surface policy and local read allowlist. It does not start inference.

```sh
python3 docker/bench-agent/conversation_bench.py --export-routing /tmp/mobile-routing.json --surface mobile
```

Copy that JSON to the rig as a run input. Use the same snapshot for all
models in a comparison. Record the Gateway revision alongside it. If the
installed Gateway lacks LOCAL_READS, use the control alone and report the
missing routing comparison. An empty route is a measurement.

## Overnight run

Use Orchestration to reserve a model and confirm the served model ID and
OpenAI-compatible runtime base (without /v1). Use a unique output directory
on the rig outside the checkout. Run one worker at a time, with the same
settings and snapshot for each model. The Pi only needs to submit the job.

```sh
python3 docker/bench-agent/conversation_bench.py \
  --model "$SERVED_MODEL" --runtime-base "$RUNTIME_BASE" \
  --routing "$ROUTING_JSON" --output "$RUN_DIR" --repeats 5 --timeout 180
```

Omit --routing and its argument for a control-only run. Use --repeats 1
for a smoke run. Each repeat per lane has 10 scored conversations (18 user
turns) and one unscored four-turn review. Five repeats in both lanes give
100 scored conversations and 10 review transcripts per model. Temperature
is zero, with a 768-token output limit per completion and up to three
sequential tool calls per turn. Repeats assess consistency, not independent
random samples.

Reissue the identical command after interruption. Each completed conversation
is checkpointed atomically. An incomplete conversation starts from its first
turn. Never share an output directory between active workers. Endpoint errors
stop the run. Use a new directory if the model, source, snapshot, endpoint,
runtime configuration or repeat count changes.

## Interpretation

- Control sends the operator grant. Gateway replay intersects it with the
  captured selection. Both use the same two synthetic read-only status tools
  and generated answers. The model never receives case IDs or expected codes.
  Replay measures selection only. It cannot verify a live Harness deployment,
  the full Gateway prompt, streaming, or downstream template handling.
- The runner checks each offered fixture directly before inference. A broken
  control stops scoring. One case deliberately returns a temporary error.
- In summary.json, model_pass counts turns judged against the tools actually
  sent. A truthful unavailable response may pass while routing_misses rises.
  strict_pass counts conversations where every turn passed and every required
  tool reached the request. strict_pass_by_case uses repeats as denominator.
  A zero exit code means execution completed, even with zero passing cases.
- Inventory checks exact JSON name sets across fresh, granted, partially
  revoked and empty states. Reads require a successful call and the current
  code. Retry and recheck change the code to expose stale answers. Recovery
  distinguishes backend failure from losing permission. Restored access
  challenges an earlier denial. Arithmetic checks unnecessary tool use.
  Strict formatting can cost credit. Inspect the per-turn answers and calls
  before attributing a failure to reasoning.
- Read both natural.json transcripts for each repeat (filenames end in
  -natural.json). Compare the initial denial, ambiguous retry, explicit
  inventory and implicit read. Inspect the sent list, actual calls, results,
  answer, repeated_answer and usage. Review whether the model adapts to new
  evidence and uses tools without coaching. Exact repetition is descriptive.
  Neither response length nor personality earns points.

Run deterministic tests with `python3 tools/run_test_suite.py evaluation_suites`
on Linux. No live model is required for these tests.
