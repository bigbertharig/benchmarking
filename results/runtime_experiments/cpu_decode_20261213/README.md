# CPU and GPU decode rankings

[Compression results](../cpu_compression_20261214/README.md) · At 648 MHz with four workers, 4B rose from 1.117 to 1.441 tok/s with Q8 and thread reuse. Q8 changed predictions. The FP32 baseline led the 8B run with repeated cooling pauses.

**Current six-worker 14B option.** Use 17/11, 10/12 and 13/14 as three pairs with 15, 19 and 14 layers respectively. At 816 MHz, local temporary shards delivered 0.206 tok/s, 94% of the historical seven-worker hybrid rate. All three replies matched the GPU reference. A cached follow-up answered 4 then 7. Leave workers 15 and 16 out. For four-way 4B on 10/12/14/11 at 648 MHz, one, two and four decode threads per board delivered 0.471, 0.813 and 1.123 tok/s. Four threads for both phases gave the quickest repeat first token.

### Six-board 14B chat

Use the [six-board reproduction steps](../../../tools/opt07/pipeline/README.md#six-worker-and-ram-backed-checks). The original three-pair test used a 512-token allocation, two prompt threads, four decode threads and a two-token batch for the arithmetic prompts. The largest planned allocation including KV was 1,479 MiB before runtime overhead. Setup took 328 seconds. The five-token benchmark produced first tokens in 33.3, 24.4 and 24.5 seconds. Generation measured 0.207, 0.206 and 0.205 tok/s. The session peaked at 63.5 °C with zero pauses.

The separate chat asked “What is 2 + 2? Reply with just the number.” and then “Add 3 to that. Number only.” The first token arrived after 49.5 and 41.8 seconds respectively. Correct answers on this example establish basic multi-turn operation. Long-context recall on six workers remains untested.

The successful session was `sixdisk`. In `sixchat`, shared-file page waits stretched the first prompt to 505 seconds. The run was interrupted before completing a reply and all six workers exited. In `sixram`, workers 11, 12, 13 and 17 hit the 16 MiB swap-growth guard before inference. Keep those failures and the worker 16 read failure out of the performance table. Use temporary disk staging for this specific six-board 14B layout.

## CPU placement ranking

These December 13–14 results cover single-stream inference on Orange Pi Prime workers. The fastest layout depended on the model and the cooling pauses. Treat the seven-board results as historical until worker 16 passes new storage checks. Worker 15 remains excluded for sensor issues.

### Original roster at 816 MHz

Each row is the median of three free generations on the same roster for that model. First token is the median after model setup. Pauses sum over all workers in each session.

| Model | Layout | Decode tok/s | Versus sequential | First token s | Pauses | Exact 12-token match |
|---|---|---:|---:|---:|---:|---|
| 4B | Four-way | 1.187 | 3.97× | 4.31 | 3 | Neither reference |
| 4B | Two pairs | 0.851 | 2.85× | 7.22 | 0 | CPU and GPU |
| 4B | Four stages | 0.299 | 1.00× | 13.47 | 0 | CPU and GPU |
| 8B | Four-way | 0.485 | 2.40× | 7.76 | 18 | Neither reference |
| 8B | Two pairs | 0.441 | 2.18× | 13.11 | 6 | Neither reference |
| 8B | Four stages | 0.202 | 1.00× | 25.76 | 0 | CPU and GPU |
| 14B | Solo, four, pair | 0.219 | 2.00× | 21.08 | 0 | GPU |
| 14B | Seven stages | 0.109 | 1.00× | 48.25 | 0 | CPU |

The original 4B and 8B roster was 10/12/14/16. All 14B rows above used 17/11/12/13/14/16/10. The 4B model continued with Germany on the reference and paired runs, and Belgium four-way. The 8B continuations also differed. All three 14B hybrid outputs matched the GPU. The earlier sequential CPU replay with that same GPU history reached 0.10942 tok/s, confirming about 2× for the hybrid. The dual Vega rate of 15.64 tok/s remained about 71.5× the hybrid rate on this prompt.

### Fixed-history checks

| Model | Four-way ceiling | Three decode rates in order | Median tok/s | Peak °C | Pauses |
|---|---:|---|---:|---:|---:|
| 4B | 816 MHz | 1.257, 1.189, 0.847 | 1.189 | 64.5 | 5 |
| 8B | 648 MHz | 0.706, 0.708, 0.686 | 0.706 | 65.8 | 0 |
| 8B | 816 MHz | 0.604, 0.404, 0.387 | 0.404 | 70.0 | 29 |

**Start four-way 8B at 648 MHz.** The median was 75% higher than at 816 MHz with identical reference inputs. The worker pause counts at 816 MHz were 16 on worker 16, 12 on 14, one on 12 and zero on 10. The lower ceiling ran first. Repeat with order reversed before treating this as an optimum. The earlier GPU pair was about 30.3× as fast as the 648 MHz CPU replay at 8B and 23.9× as fast as the 816 MHz replay at 4B.

### Replacement roster and CPU use

Worker 16 returned an I/O error while verifying a new 14B chat shard. Its kernel reported repeated MMC read errors. The failed session `mixed14chat` ended at position zero. It contributes no performance data. The other six workers had no matching kernel log entries when checked. Leave 16 idle pending a storage and board check. The error alone cannot distinguish media, power and controller faults.

The replacement roster 10/12/14/11 read prepacked shards directly from the Pi share with `TP_SHARED=1` and CRC checks. This avoids writes of the model to the worker cards. Four-way 8B achieved 0.699 tok/s at 648 MHz with zero pauses. First token took 65.5 seconds the first time and 9.1 and 9.0 on repeats. For 4B the first prompt of the first session took 128.6 seconds. Setup and first-use costs matter for occasional requests.

### Thread scaling at 648 MHz

Four-way 4B on the replacement roster produced identical 12-token sequences across all 12 requests. No generation pauses occurred. Warm first-token latency is the mean of requests two and three. The order was 2/4, 2/1, 2/2, 4/4.

| Prompt threads | Decode threads | Median tok/s | Warm first token s | Combined recommendation |
|---:|---:|---:|---:|---|
| 2 | 1 | 0.471 | 5.13 | Single-thread control |
| 2 | 2 | 0.813 | 5.15 | 1.73× the control |
| 2 | 4 | 1.123 | 5.06 | Fastest measured decode |
| 4 | 4 | 1.084 | 3.15 | Fastest first token |

For short 4B chat, try four threads for both phases. A separate RAM-backed run on the same four boards (`ram4`, 648 MHz, `TP_RAM=1`, `TP_SHARED=0`) achieved 1.122 tok/s after 165.5 seconds of setup. First tokens took 3.45, 3.08 and 3.15 seconds. At least 1,147 MiB remained available and no decoder pauses occurred. This run used a different storage mode and is separate from the thread sweep. For generation-heavy work keep two prompt threads and four decode threads. The small decode difference between those settings needs more repeats. Four decode threads delivered 2.38× one thread at fixed prompt settings. The global defaults stay at 2/4 pending longer tests.

Each board exposed cores 0–3, one hardware thread per core. All seven sequential workers reached four active threads. In the four-way 4/4 sample, per-board means of 3.33–3.38 CPU seconds per elapsed second summed to about 13.4 of 16 available cores. The seven-stage 14B sample averaged about 3.2 of 28 combined because the stages wait for each other. The observations span different models, phases and clocks. They describe utilization, not a controlled throughput ratio. Sample windows include waiting, prompt processing and decode. The 8B sample mainly captured its slow first prompt.

[Process samples](cores.csv) use worker-local elapsed time at ~200 ms intervals. Slight peaks above four reflect tick rounding. CPU time can include synchronization. Worker wall clocks differed from the controller by up to about 19 minutes. Avoid aligning raw timestamps across hosts. On the Pi, run `python3 -B cores.py ~/big-bertha/project/results/fleet/20261213-tensor seq14 safe8 threads44` here to rebuild the summary.

## Test design and limits

The December 13–14 tests used native Q4_K_M GGUF weights, FP16 KV, a 512-token allocation and a single request at a time. Three requests reused loaded weights with the KV position reset between requests. Each started with five IDs for “The capital of France is” and generated 12 greedy predictions. Decode covers the 11 intervals after the first token, including controller and SSH overhead. We report medians of request rates. Setup includes admission, transfer if needed, CRC verification and cooling. First-token times exclude setup. Peaks include setup. Pauses count decoder stops summed over workers. The 64 °C pause threshold applies during generation. Startup has separate cooldown checks. The 75 °C abort remained active.

| Model | Workers in order | Layout strings in pack_tp.py |
|---|---|---|
| Qwen3 4B and 8B | 10, 12, 14, 16 | `1x7,1x11,1x11,1x7` sequential, `2x18,2x18` paired, `4x36` four-way |
| Qwen2.5-Coder 14B Instruct | 17, 11, 12, 13, 14, 16, 10 | Default cached seven-stage plan or `1x5,4x32,2x11` hybrid |

A layout entry gives the number of workers sharing each layer followed by the number of layers. Each group exchanges FP32 sums. Groups pass activations in sequence. The controller checks matching replies from every peer. The 14B hybrid gives five layers to 17, then 32 to 11/12/13/14 and the last 11 to 16/10. Worker 15 stayed out because of sensor concerns. The mixed roster and uneven layer splits limit generalization. The sequential 14B control reused cached shards, while the hybrid staged fresh files.

The replacement runs use 10, 12, 14, 11 for four boards and 17, 11, 10, 12, 13, 14 for six. Default thread counts are two for prefill and four for decode. MHz values are temporary ceilings. The early 4B and 8B runs overlapped low-priority pack preparation on the controller. The tests used a fixed order, one prompt and short bursts. A different continuation changes the history. Replays force the earlier CPU input history while still recording model predictions. Comparisons on matched history reduce this source of variation. Timing alone does not establish output quality, sustained throughput, energy efficiency or a win over a single CPU host.

For reproduction see the [runner instructions](../../../tools/opt07/pipeline/README.md), implementation 00925f2, clock control 80b64cc and thread controls e6b71a0. On the Pi, `python3 -B collect.py ~/big-bertha/project/results/fleet/20261213-tensor` rebuilds [the per-request CSV](trials.csv) from the local receipts. The peer timer includes waiting for other ranks. The reported value sums each group’s slowest peer per decode step, averaged over 33 steps. Minimum available memory includes reclaimable pages.

## GPU and seven-stage CPU reference

Short greedy decode in tokens/s. One Vega led the two-card layer split on every size tested on both. The pair led seven sequential CPU stages across all five sizes. Single-card 14B was untested. Its 8.37 GiB GGUF left little headroom on an 8 GiB card.

| Model | One Vega | Two Vegas | Seven CPU stages | Two GPUs / CPU |
|---|---:|---:|---:|---:|
| Qwen3 0.6B Q8_0 | 80.64 | 57.46 | 1.773 | 32.4× |
| Qwen3 1.7B Q4_K_M | 70.61 | 41.67 | 0.774 | 53.8× |
| Qwen3 4B Q4_K_M | 50.48 | 28.39 | 0.232 | 122.3× |
| Qwen3 8B Q4_K_M | 39.03 | 21.40 | 0.156 | 137.6× |
| Qwen2.5-Coder 14B Instruct Q4_K_M | — | 15.64 | 0.104 | 150.7× |

[Measured rates and matched histories](speed.csv) from 2ab0dd4. Each CPU value above is one free generation on 17, 11, 12, 13, 14, 16, 10 at an 816 MHz ceiling. GPU rates use five warm server measurements after warmup. CPU timings include SSH and controller overhead. 1.7B and 14B diverged across backends. Replaying the GPU history on CPU gave ratios of 45.6× and 142.9× for those two models. The ratios above apply to this sequential baseline. For another placement divide the GPU rate by the corresponding CPU rate only when the timing and token histories line up.

## Earlier small-model and clock results

The four-board Carillon ring at 1,368 MHz on 10, 12, 14, 16 achieved 3.450 and 1.595 tokens/s on 0.6B and 1.7B. One Vega led by 23.4× and 44.3×. The ring used converted weights and FP32 transfers. Compare within a runner to isolate placement effects.

For the ring, estimated speed relative to default is `1 / (1 + a × (1368 / MHz − 1))`. Use a = 0.427 for 0.6B and a provisional 0.510 for 1.7B. At 1,008 MHz they retained 87.5% and 84.8%, both peaking at 58 °C. At 1,104 MHz 0.6B retained 91.1% at 61.3 °C. These fits do not account for cooling pauses in the native tensor runner.

The Pi archive under `~/benchmarking/results/local/20261213/Big-Bertha-20261212/results/fleet/` holds the raw runs. See `20261213-wide-ratio`, `20261213-gpu-ratio`, `20261213-clock-curve`, `20261213-chat14` and `20261213-tensor`. Keep model shards, IP addresses and raw traces out of Git.
