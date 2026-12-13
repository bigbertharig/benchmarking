# Chat memory, placement and serving | 13 December 2026

This is the measurement record for the first nine study commits ending at 89b95a4. The [workspace guide](../../../docs/EXPERIMENT_WORKSPACE.md) explains the final history import. [Provenance](provenance.json) records each full source ID and the digest of every exported input and result. Run python3 -B verify.py here to verify the export offline. The original native logs, power samples and execution environment remain on the Pi under ~/benchmarking/results/local/20261213/campaigns/20261213-*. The source_manifest_sha256 fields identify their checksum lists. The frozen C++ and HTTP probes are historical measurement fixtures for the independent-chat build and an isolated two-slot server. They are not service entry points.

## Evidence

| Question | Result | Measurements |
|---|---|---|
| Can a spare beat host attention? | Depends on architecture. Qwen27 and Qwen4 together took about 36 seconds on host and 66 on the spare for 256 input and 32 output tokens each. | [Paired](paired-paired-turns.csv) |
| How did the 74B retry perform? | The revised 54/17/8/5/5 layer arrangement passed to 2,048. Primary 25.42 tokens/s, spare 0.67. | [Bolt](bolt-comparison.csv) |
| Can the state return to normal GPU placement? | 48 restores matched 32 continuation IDs each. A pair took about 0.21 to 0.23 seconds to restore. | [Resume](resume-resume.csv) |
| How much does sharing cost? | At 2,048 tokens the time-sliced pairs took 2.28 seconds with GPU resume versus 10.60 with CPU attention. | [Busy](busy-comparison.csv) |
| Does scheduling matter? | 64 short snapshots used 6.83 GiB. Both shuffled passes matched controls. Model a is Qwen27 and b is Qwen4. Trial times are milliseconds. | [Pool](pool-trials.csv) |
| Does this transfer across cards? | Five layouts, ten placements. Two foreground tokens per secondary token reduced foreground time 22 to 25 percent and delayed secondary first token 16 to 35 percent. Three repeats, short turns. | [Layouts](portability-comparison.csv), [inventory replay](discovery-checks.json) |
| Does advancing a checkpoint preserve output? | Qwen3 1.7B and Llama 3.2 3B matched 32 blocks and 16 planted answers. 4K to 32K increased state from 448 to 3,584 MiB per chat. Synthetic recall only. | [Depth](depth-comparison.csv) |
| Can two HTTP clients overlap? | Three pairs, eight completions, one confirmed cancellation, six labels. Follow-ups included client history. Direct llama-server only. | [HTTP](depth-http.json) |

Paired exit 1 records an intentional restoration handoff to Bolt. Depth exit 2 counted the extra HTTP result against eight expected depth cases. The [offline audit](depth-validation.json) passed after the check was corrected. Neither exit was rewritten. Export verification does not repeat inference or validate an authenticated Gateway.

## Next hardware comparison

Record observed machine identity, RAM available to the process, CPU topology, NUMA placement, accelerator model and usable device memory separately. The proposed 128 GB and A100 are unverified. An A100 label alone does not establish shared physical host and device memory.

Use identical pinned input bytes, shard boundaries, merge checks and answer hashes. Compare one CPU process, multiple local CPU workers, then remote workers on the same corpus. Add GPU-assisted execution as a separate arm. Record peak resident and proportional memory by host, host-to-device copies, network bytes, cold start, steady throughput, merge and tail latency. Report run order, repetitions, thermal holds and failures. Never sum per-node free RAM as a single addressable allocation. Keep distributed collective tests separate from independent shards. Obtain an admitted endpoint and a hardware receipt from Orchestration for GPU runs. Gateway coordinates independent fleet jobs. Keep other sessions' workers and claims undisturbed.
