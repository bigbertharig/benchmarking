
## Four new experiments

The [campaign method](campaigns/20261213-pool/README.md), [per-trial data](campaigns/20261213-pool/trials.csv) and [terminal receipt](campaigns/20261213-pool/terminal.json) cover two resident models. Qwen3.8 27B used CUDA0. Qwen4 35B A3B used CUDA2 through CUDA5. Inputs were 64 tokens, followed by four generated tokens before saving. Each measured request then produced 16 more tokens.

### 1. Last-slot admission

Twelve two-process races across the two models each produced exactly one winner. All twelve losing requests obtained the slot on retry after verified release. Both clients' outputs matched their controls in all 24 admissions. This combines a SQLite reservation budget and live free-memory checks with native restores. It tests a configured last slot without deliberately exhausting VRAM. The benchmark controller performs the actual restores. Production HTTP races remain open.

### 2. Queue or run attention on CPU
 
The capacity test allows only one active GPU chat per model. The waiting user either queues for that slot or uses CPU attention while sharing the worker.

### 3. Foreground priority

Each row below is a median of three runs in milliseconds. The active column ends at the incumbent's 16th token. First is the waiting user's first token. Both ends after both users receive 16 tokens each. All start with the incumbent already admitted. Timings include secondary restore and exclude instrumentation between commands.

| Model | Policy | Active | First | Both |
|---|---|---:|---:|---:|
| Qwen27 | Queue until release | 341 | 417 | 733 |
| Qwen27 | CPU fallback | 1,775 | 322 | 1,852 |
| Qwen27 | GPU 1 to 1 | 708 | 95 | 729 |
| Qwen27 | GPU 2 to 1 | 535 | 114 | 724 |
| Qwen27 | GPU 4 to 1 | 451 | 157 | 724 |
| Qwen4 | Queue until release | 668 | 921 | 1,543 |
| Qwen4 | CPU fallback | 8,393 | 711 | 8,896 |
| Qwen4 | GPU 1 to 1 | 1,457 | 296 | 1,497 |
| Qwen4 | GPU 2 to 1 | 1,135 | 337 | 1,493 |
| Qwen4 | GPU 4 to 1 | 976 | 416 | 1,494 |

**With one GPU slot**, queueing shortened total completion by about 60% on Qwen27 and 83% on Qwen4. CPU fallback produced the first secondary token 94 and 211 ms sooner respectively. A long incumbent could change that tradeoff. These are short jobs with no external backlog.

**With two GPU slots**, a 2 to 1 policy means two active tokens per secondary token until the active turn ends. Relative to equal turns, the active user finished about 24% sooner on Qwen27 and 22% sooner on Qwen4. The waiting user's first token took about 20 and 42 ms longer. At 4 to 1, active completion improved about 36% and 33% but first token cost rose by 62 and 121 ms. Total work finished within about 1% across GPU policies. Test 2 to 1 as the interactive default and 4 to 1 for explicitly prioritized jobs. Rotate priority or cap waiting time before deploying.

### 4. Parking and repeated switching

The 64 simultaneous parked states totaled 6,996 MiB (6.83 GiB), excluding process overhead. The 32 Qwen27 states used 4,924 MiB and the 32 Qwen4 states 2,072 MiB. Available system memory stayed above 20,521 MiB. All 128 replayed blocks matched the corresponding uninterrupted controls across two shuffled passes. Median native restore took 44.5 ms for Qwen27 and 205.9 ms for Qwen4. Each card's readings after detach were constant through both passes. All eight returned to their pre-run readings after process exit.

Each model used 32 different suffixes, but only 22 and 21 distinct output blocks appeared respectively. Repeated token sequences could mask a session mix-up. Next require unique session markers, advance and re-save each turn, increase context lengths and test cancellation and eviction. These figures establish short snapshot capacity and replay stability. They do not establish a 64-user simultaneous generation limit.
