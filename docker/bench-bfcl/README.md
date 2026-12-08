# bench-bfcl

BFCL V4 selected single-turn categories: `simple_python`, `parallel`, `irrelevance`. The adapter calls a local OpenAI-compatible endpoint with native tool schemas and scores arguments with the pinned upstream AST checker. Irrelevance requires no tool calls. Each category has a separate accuracy and denominator; no overall number is reported. `--tasks` selects a comma-separated subset; Bounded `--limit N` uses a versioned deterministic hash panel within each category; smoke10 means 10 per category (30 calls total) and real100 means 100 per category (300 calls total). Full category runs retain official source order. Exact IDs appear in status and score receipts; a reused run name with different IDs fails explicitly. Per-case raw messages and checker details are retained; completed cases resume by ID.

Build on the rig: `docker build -t bench-bfcl docker/bench-bfcl`. Direct debug: `docker run --rm --network host -v /mnt/shared:/mnt/shared -v /mnt/shared/logs/benchmarks/bench-bfcl/history:/results -v /mnt/shared/plans/shoulders/benchmarking:/benchmark-scripts:ro bench-bfcl --model MODEL --runtime-base http://localhost:PORT --run-name bfcl_debug --run-class smoke --tasks simple_python --limit 1`.

Multi-turn BFCL categories need the official stateful tool simulator and are deferred to a separately versioned adapter. This selected suite is not a full leaderboard run. Native tool calling and Qwen prompt formatting are part of this methodology; do not compare these scores directly with upstream leaderboard submissions.

Methodology v1.1.0 separates the new fixed panels from historical first-N BFCL runs. This selected three-category suite remains distinct from the full BFCL leaderboard.
