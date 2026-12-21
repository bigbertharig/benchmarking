# Optional task status export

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
