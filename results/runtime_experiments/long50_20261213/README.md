# 50,000 input tokens and 3,000 generated tokens

## Two loaded servers

One simultaneous pair, cold prompt cache, synthetic logistics records.
The workload asks for eight departmental chapters, concrete evidence and
three ordered audit codes. Each server used its own tokenizer and template.
Both reached the output cap and returned the codes in order. The reports
were truncated. Code retrieval does not certify the reports' accuracy.

| Model and deployment | First output | Decode tokens/s | Total |
|---|---:|---:|---:|
| Qwen3.8 27B UD Q4_K_M, 3090 Ti | 43.53 s | 35.30 | 128.49 s |
| Qwen4 35B A3B Q4_K_M, four GTX 1060s and one GTX 1070 | 119.73 s | 13.22 | 346.52 s |

The timings include prompt processing on already loaded servers. Both
reported 50,000 processed tokens and zero cached tokens. The models differ,
so this pair cannot establish which placement is faster for the same model.

## Matched Llama 3.2 3B checkpoint

Weights stayed on the RTX 3090 Ti. Prefill once, then restore the same
50,000-token in-process state on each tier in sequence. Generate 30 blocks
of 100 greedy tokens. Save the advanced state, generate an eight-token
control, detach, restore and compare the next eight IDs. The native workload
uses the same log generator as the servers with different formatting and
marker locations. It forces the token count. No stop IDs were observed.

| Chat state | Restore s | Decode s | Tokens/s | Restore + decode s | Including save and detach s |
|---|---:|---:|---:|---:|---:|
| 3090 Ti | 0.86 | 30.53 | 98.25 | 31.39 | 34.46 |
| 1070 | 15.15 | 204.10 | 14.70 | 219.25 | 234.39 |
| Host RAM | 3.00 | 2127.23 | 1.41 | 2130.23 | 2130.99 |

Times sum native operations. They exclude initial prefill, measurement
overhead between blocks, validation continuations and server restarts.
One observation per tier, fixed order. The seed used 5,735,000,705
serialized bytes. After generation the save used 6,079,100,705 bytes.

All three paths recalled all three markers and matched their own eight-token
continuations. RAM reproduced every local ID. The 1070 first differed at
token 203 during visible output. In the cold storage section the local and
RAM paths listed ticket 0365 where the peer listed 0363. The source records
assign them to returns and receiving respectively. Matching an output is
distinct from establishing its factual accuracy. This result does not
identify the cause of divergence. Keep strict peer parity unqualified.

## Audit

Run python3 -B verify.py from this directory. A successful audit confirms
the recorded failure signature. Raw reports, power samples and control logs
remain private on the Pi under results/local/20261213/campaigns in the
20261213-long50 and 20261213-native50 folders. Run extract.py with the
campaigns directory to regenerate observations.json.

For live repeats use fresh controller admission and a unique results path.
long.py takes a dedicated local port and expected GGUF basename. Use
--prepare to check tokenization before inference. The two native servers
in the HTTP test used b12977-1579b0254. For the separate chat comparison
use matrix2.py with the [re-parking probe](../gpu_replay_20261213/repark/README.md)
and the saved config. Recheck hardware mappings, host RAM, cooling and
guard state. The original worker assumes site-specific mounts, AMD sensor
paths and local ordinals. The controller renewed its reservation throughout
the long RAM pass and restored both original services. Never copy these
ordinals or timings as defaults for a new host.
