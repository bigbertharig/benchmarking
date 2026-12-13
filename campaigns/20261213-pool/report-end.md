
## Project handoff

1. **[Chat pool](project/01-chat-pool.md)**. Next exercise an integrated server with independent HTTP sessions, arrival times and different prompts. Test long and short jobs together, enforce a maximum queue wait and compare with continuous batching. Measure per-user first token, gaps, completion and aggregate throughput. Preserve chat isolation through cancellation, lost replies and a controller restart. Earlier native child-loss and CUDA-to-Vega probes cover part of this path.
2. **[Routing](project/02-routing.md)**. Carry session identity and affinity through Gateway. Verify two competing node offers, expiry and exactly-once reconciliation. Keep physical admission in Orchestration. Earlier cross-platform tests predate the control split.
3. **[Desktop](project/03-desktop.md)**. The Pi remains the working experiment home. Independent cloud-only Gateway startup, cellular access and mobile reconnection still need acceptance tests.
4. **[CPU fleet](project/04-fleet.md)**. The [parallel team's status](campaigns/cpu-swarm-20261213/owning-status.md) reports the same 18,504 merged facts across a 14-shard fixture. At two slots per board, median dispatch fell from 7.83 s on one board to 3.82 s on seven. Recovery accepted 14 shards in 15 attempts and rejected the stale claim. One board reached 92.9 degrees C and one was unreachable. These short independent CPU jobs do not establish distributed LLM speed.
5. **[Research](project/05-research.md)**. Revisit outstanding 4K and 8K cases, then the small-model 16K and 32K tests. Measure actual recall, memory peaks and throughput under churn. Verify draft activation separately. Keep the earlier and revised split receipts distinct.

## Scope and reproducibility

Experiments run on a controller claim with a power monitor and a ten-minute progress check. Logs, executable hashes, configurations, timings and terminal receipts live on the Pi external disk under ~/big-bertha/campaigns. New GPU runs use the rig's model cache and write results to the Pi share. The desktop collector stays off. The earlier space loss closely tracked growth of the separate global map Git database. Its cleanup belongs to the other session.

Greedy token equality tests short deterministic continuations. These tests do not prove sampling reproducibility, semantic quality, long-term persistence, security isolation or capacity under arbitrary user loads. The performance numbers describe this rig and these model builds. No production routing or scheduler defaults changed.
