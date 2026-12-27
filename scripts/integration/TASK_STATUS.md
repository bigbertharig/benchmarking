# Optional task status export

## Where to change behavior

| Concern | Shared implementation |
| --- | --- |
| Owner lock, resolved plan digest, model reuse, guard and checkpoint order | [Campaign scheduler](../active/run_campaign.py) |
| Fresh named submission | [Named launcher](launch_named_campaign.py) |
| Terminal block counts, file notifications and timeout | [Receipt waiter](wait_for_campaign_completion.py) |
| Strata Flash 9B and 9C sample validation | [Sample summary](flash_summary.py) |
| Client status and matched scores | [Status](task_status.py) and [results](task_result.py) |

Keep deterministic blocks in one plan. Reuse runtime groups for compatible
suites. Stop for review or a hardware guard decision. Have one foreground
owner wait for the worker and report the final outcome once. If a chat splits,
check the original watch owner before registering anything. Never relaunch
work solely because a notification is missing.

### Standalone Flash review

Run this from the benchmarking checkout against a unique Strata-only summary.
The local waiter can start before the file exists. It does not submit work,
register callbacks or access a chat database.

```sh
python3 scripts/integration/wait_for_campaign_completion.py \
  "results/runtime_experiments/$RUN_ID.json" --kind flash --run-id "$RUN_ID" --timeout 21600
```

For these Flash runs the worker writes a terminal JSON summary. The waiter
checks the run ID, worker counts, memory events, per-sample correctness and
reported prompt depth. 9B counts requested chats. 9C expects two repeats at
each declared target. Tolerance defaults to 16 tokens. Use `--legacy-depth`
only for historical fixtures with the old formatting overhead (128 tokens).
A capacity boundary is useful research even when some chats fail.

The local `benchmark-samples/1` line contains counts and fixed labels. Exit 0
means full sample coverage, 2 means review, 1 means failure and 124 means the
outcome is unknown. Never auto-retry on timeout. This is separate from model
qualification and the existing task-status wire contract. Campaign waiters
also accept `--run-id` and `--timeout` (default 86400 seconds). Use a fresh
ID to avoid a previous attempt's terminal file.

## Other pipeline receipts

Use `wait_for_campaign_completion.py PATH --kind KIND` for one local terminal
decision. Use `bounds` for Phase 2 terminal files, `lanes` for the shared
onboarding queue, `capacity` for Gate 8 and `runtime` for profile/power
campaign receipts. A review exits 2. Expiry exits 124 and says nothing about
whether the worker is alive. For a resumed path include `--after` with the
Unix timestamp captured immediately before launch. A new path per attempt
is preferable. Never watch a progress snapshot as a final receipt.

For custom loading sequences, use `watch_model_loading_sequence.py RUN_ID`.
It delegates to the same waiter, checks identity and returns a nonzero exit
on failure, interruption or a blocked stage. `--stages` adds local progress.
A successful `--through` is evidence only for the requested prefix.

## Campaign export

Benchmarking runs independently. Install this adapter only when a client needs
a summary of a managed campaign. It does not modify the runner or receipts.
It uses the Python standard library and the adjacent completion watcher.

Set CAMPAIGN_SHARED_ROOT to the same shared root used by the campaign runner,
as seen from the exporter. The default is /mnt/shared. The exporter reads
one request from stdin and writes one compact response to stdout. For example:

    echo '{"schema":"task-status-request/1","producer":"benchmarking","group":"compare","task_id":"r1"}' | python3 scripts/integration/task_status.py

Use the exact campaign name for group and a unique run ID for task_id. Only
those identifiers, the producer, schema, state and counts can leave the exporter.
See contracts/task-status-v1.json. Each message occupies one UTF-8 line of
at most 1024 bytes including LF. A missing or active run returns pending.
Malformed requests, mismatched receipts and inconsistent success return no
payload. A caller can retry. Thermal and telemetry aborts map to failed.
Completed runs with failures map to partial. Counts refer to campaign blocks.
A completed runner is not a passing score.

For socket activation, adapt the example units in deploy/ to the service
account, checkout path and data root. Install both units in /etc/systemd/system,
reload systemd and enable benchmark-task-status.socket. The example grants
socket access only to the local owner and keeps the service filesystem read-only.
No chat software is needed. One short-lived process handles each request.
Keep the socket private. A remote client can forward it over an authenticated
tunnel without mounting the results tree. The JSON protocol itself has no
authentication. Never expose it as a public listener.

Run the standalone tests with python3 -m pytest tests/test_task_status.py.

## Named campaign launch

scripts/integration/launch_named_campaign.py accepts --rigctl, --local-root
and --rig-root, followed by the campaign name and a fresh run ID. Install the
same reviewed campaigns/NAME.json on the controller and runner. The launcher
submits through the configured manager CLI and emits only the task identifiers.
This optional adapter has no access to the chat database.

## Optional scores

After successful execution a client can send task-result-request/1 with the
same identifiers. See contracts/task-result-v1.json. The exporter checks local
campaign records first. For shared installations set BENCHMARK_PUBLICATION_RECORDS
to the producer's canonical model_benchmark_records.jsonl file.

A single completed block must have one unambiguous supported flexible metric
for MMLU-Pro, GSM8K, BBH or DROP. Records must pass schema and quality checks
with no requests failed, timed out or left unreadable. A multi-score run or a
missing result yields only the normal task status. A previous score is shown
only for the same campaign, block, model, sample count, metric, methodology,
runtime settings and observed deployment. A score alone cannot qualify a model.
