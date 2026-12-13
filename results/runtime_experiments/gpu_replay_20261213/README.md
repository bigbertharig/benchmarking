# GPU replay on December 13

## Simultaneous streamed decode

The two previously admitted b12977-1579b0254 servers used the same
[model placements](../gpu_overlap_20261213/README.md) as the short run.
Each repetition used byte-identical messages between solo and paired arms
within each model. All 12 solo/paired comparisons across both variants
matched output hashes. Zero cached prompt tokens and no other label
were reported. Synthetic repeated labels test timing and determinism only.

| Variant | Token caps, 3090 Ti / five-card group | Median serial / paired seconds | Visible output overlap |
|---|---|---|---|
| Pilot, 800 requested repetitions | 512 / 256 | 23.63 / 12.59 | 0.05, 9.23, 9.25 seconds |
| Revised, 120 requested repetitions | 192 / 96 | 10.24 / 5.87 | 2.51, 2.51, 2.50 seconds |

In the pilot Qwen4 stopped early in both arms of one repetition. In the
revised run all 12 requests reached their caps. Paired dispatch reduced
median time for two requests by 42.7%. Median decode rates (solo to paired)
were 47.59 to 47.52 tokens/s for Qwen3.8 27B and 23.92 to 23.98 for Qwen4
35B A3B. The first five words matched the requested label 6/6 times on
Qwen3.8 and 2/6 on Qwen4 in each variant. Do not infer quality from output
parity. These are three repetitions on one host. Client-visible overlap uses
the first and last nonempty content events, excluding hidden reasoning.
Serial time sums the two durations. Parallel time spans the earliest request
start to the latest stream end. Neither includes admission or model loading.

For the revised run use stream.py with the two loopback ports, then the
two GGUF basenames in the same order, 256 filler words and 3 repetitions.
Follow the earlier placement and reservation procedure. The pilot differed
in the repetition instruction and token caps shown above.

## Long-context tier comparison

See the [matched save follow-up](repark/README.md) for the complete cycle and 32K hold.

Both Qwen3 1.7B (tiny) and Llama 3.2 3B (ll) had weights on the 3090 Ti.
The two independent processes restored simultaneously onto host RAM or
one spare card apiece. At 4K and 32K Qwen used the GTX 1060 6GB and Llama
the GTX 1070. At 16K the mapping was reversed. Depth and mapping therefore
vary together. Do not infer which card is better from these runs.

For each depth, place a six-digit code at 10% or 90% of the distractor text
and take an in-process snapshot. Generate a 32-token control, then detach.
Restore the same snapshot on both tiers in turn, generating 16 tokens on
each. Save the advanced state from the second tier. Reverse tier order and
repeat from the advanced snapshot. The two marker positions also reverse
the starting order. The native probe forces tokens past the first end marker.
Recall compares the trimmed answer before that marker. The full token
sequence tests state fidelity, including the pending greedy token.

| Occupied tokens | RAM restore / decode / combined (ms) | Peer restore / decode / combined (ms) | RAM / peer advanced save (ms) | Peer MiB freed on detach |
|---:|---:|---:|---:|---:|
| 4096 | 316 / 1927 / 2237 | 1331 / 258 / 1587 | 303 / 1424 | 488-490 |
| 16384 | 1181 / 7200 / 8382 | 5066 / 419 / 5494 | 1202 / 5653 | 1838-1840 |
| 32768 | 2338 / 14229 / 16572 | 10075 / 637 / 10720 | 2813 / 11268 | 3638-3640 |

All 12 answers and 48 restored 16-token windows passed. Orchestration
preferred the peer in all six first-window groups for restore plus decode,
and withheld every re-park decision. The prior Qwen 27B comparison used
a different model, prompt and workload. Preserve both observations.

Each latency statistic covers eight windows per depth and tier across
both models, two positions and two successive windows. Combined latency is
the median of per-window sums. Save measurements cover only two observations
per depth and tier, with different prompts between tiers. The benchmark
does not establish a matched price for saving again. The memory samples
measure observed device usage at step boundaries. They exclude host peak
memory. Snapshots remain in process. No disk recovery, forced preemption,
out-of-memory event or authenticated Gateway path was tested.

## Audit and repeat

Run python3 -B verify_stream.py and python3 -B verify_tiers.py here.
For the optional offline scheduling comparison run
python3 -B replay.py ~/llm_orchestration/shared/scripts/rig/experiments/chat_pool
with both repositories checked out. Each group compares only the two first
windows for the same model, depth and placement. No recommendation is a claim.

The raw Pi campaign folders under results/local/20261213/campaigns are
20261213-gpu-decode and 20261213-tier-replay. Preserve the private inventory
and power logs there. Regenerate tiers.json using extract.py with the latter
directory as its argument. Use a fresh controller reservation and the depth
harness with [the same native probe](../chat_pool_20261213/depth-hostkv.cpp),
queue.json and matrix2.py for live repeats. The tested native executable
SHA-256 was 7a4077366c274638049109bbd168136eacc5193dd1a00a36e166fa4ef4e3d6c2.
Requalify device mappings, memory headroom and runtime paths before reuse.
