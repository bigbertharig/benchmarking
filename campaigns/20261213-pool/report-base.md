# Big Bertha experiment report
13 December 2026 | Pi experiment archive | GPU rig and related work

## What to build

Keep weights resident. Use each model's normal GPU placement for interactive work. Park idle chat state in system RAM and restore it when the scheduler admits another active user. Distinguish that from computing attention on CPU, which can hold up other users. Charge each card for its own context, scratch and first-use costs. Reserve before attaching, confirm placement, then release only after verifying detach.

## Evidence from the earlier runs

| Question | Observations | Implication |
|---|---|---|
| Can different models share spare cards? | The [small-pair tests](project/results/chat-pool/gpu-20261213/README.md) exercised separate and shared GTX 1060s. The first use retained about 70 MiB per process and spare. A warmed 4K chat added about 452 MiB on the spare and 8 MiB on the parent. | Include warm-up and process costs. These figures depend on the fixture. |
| Did the overnight sweep finish? | The [register](project/results/chat-pool/night/experiment-register.csv) has 103 entries. Including the pilot, 88 passed, two failed, three were skipped and ten never started. The original RAM attach and 74B load failed. The rig was restored. | Retain both failures. Later host-capable runs and revised 74B placement supplied new evidence. |
| Does RAM beat a spare? | At depth 256 the [paired Qwen tests](campaigns/20261213-paired/README.md) took about 36 s for both CPU-backed turns, 45 s mixed and 66 s on a shared GTX 1060, including prefill and 32 output tokens each. The small pair reversed this at depth 2,048 with about 1.46 tokens/s each on host versus 44 and 36 on shared CUDA. | Model and placement matter. CPU mode changes attention execution as well as memory location. |
| What about mixing vendors? | [Overnight results](project/results/chat-pool/night/LATEST.md) include NVIDIA and Vega runs. At 2,048 the large pair achieved 1.02/1.18 tokens/s on the shared 1060 versus 0.45/0.57 on Vega with a different layout and attach order. Mixed Coder 14B and Qwen27 also ran through 4K. | Capacity demonstrated. The vendor comparison is confounded. Flash-request measurements need kernel confirmation. |
| Can the 74B model fit? | One split attempted 6,526 MiB on a 6,144 MiB card. The [rebalanced Bolt split](campaigns/20261213-bolt/README.md) placed 54/17/8/5/5 layers on CUDA 0/2/1/3/4. All four depths through 2,048 passed. At 2,048 the spare needed 429 s to attach and delivered 0.67 tokens/s versus 25.42 for the primary. | Rebalance by layer bytes. Keep this as a capacity test. |
| Can RAM hold inactive sessions? | The [reactivation run](campaigns/20261213-resume/README.md) matched 32 subsequent greedy IDs in all 48 restores. State for the pair occupied 220 to 236 MiB. GPU reactivation added 614 MiB in aggregate and took 0.21 to 0.23 s across medians. | Keep the pending token with the state. Measure VRAM separately from serialized bytes. |
| Does a second chat affect the first? | [Time-sliced tests](campaigns/20261213-busy/README.md) compared identical secondary positions. All 48 continuations and eight foreground streams matched. At 2,048 input tokens, both models together completed 16 tokens per chat in 2.28 s with GPU resume versus 10.60 s with CPU resume. Qwen4 foreground alone took 0.65 s, rising to 1.95 s sharing GPU and 10.38 s sharing with CPU attention. | The worker waits for the other chat. Protect active users explicitly. |

The [raw timing summary](RESULTS.md) records the paired controller exit 1. It deliberately handed restoration to Bolt, which returned both services. Compare rates within a fixture. The runs use different prompt lengths, output lengths and boundaries. They do not measure production HTTP latency.
