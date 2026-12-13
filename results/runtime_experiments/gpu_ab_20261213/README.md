# Recovery and placement evidence for the next rig

This is a bounded replay on the original rig. A completed launch means the
process ran through its checks and cleaned up. It does not certify token
parity, instruction following or a production placement. See the separate
[checkout procedure](../../../docs/NEW_GPU_RIG.md) for the new node.

## A. Isolate the 32K failure and extend local replay

Both models had weights on the 3090 Ti. Qwen3 1.7B (tiny) used a 1060 6GB
as its peer and Llama 3.2 3B (ll) used the 1070. The same seeded checkpoint
fed each path. The suffix 0 means one restore and 32 tokens, 1 means two
16-token windows and 2 means four 8-token windows. The latter two saved,
detached and restored between windows. Compare all IDs against uninterrupted
generation. The benchmark forces generation past a stop marker.

- Original 32K, 90% marker. All six local paths and all three Qwen peer paths
  matched. All three Llama peer paths first diverged at token 29. The correct
  code appeared before the stop marker. Even the peer path without another
  save diverged. A second save is unnecessary to reproduce this symptom.
  The experiment does not separate device arithmetic, runtime kernels and
  migration effects. Keep strict 32K peer parity unqualified.
- Repeated-code 32K at the same placement. All twelve paths matched.
  This changes the prompt, so it tests sensitivity and does not repair the
  earlier mismatch. A real document task and independent logits comparison
  belong in follow-up work.
- Llama alone at 65,536 occupied tokens, local GPU. The initial checkpoint
  held 7,516,979,905 bytes. Four restores with three intervening saves and
  detachments matched all 32 control IDs. Both outputs recalled 895882 and
  stopped after six repetitions. The forced continuation failed the pattern
  check. This is a state fidelity observation, not a successful long-answer
  test. Qwen's reported training context was 40,960 and Llama's was 131,072.
  The larger run reused one slot to bound host memory. No 64K peer claim.

## B. Short and longer turns

Use the same seed on RAM and spare GPU for each budget. Compare restore and
decode alone, then include save and detach. After saving, restore the advanced
state and decode four more tokens. These last four verify correctness and
are excluded from the latency sum. The two models are active together.
Timing is per chat, excluding prefill, initial save, orchestration, barriers
and remote access. At 4K the second mapping exchanges the 1060 and 1070.
At 16K Qwen uses the 1070 and Llama the 1060. Each model/card/depth/budget
group has two observations. Marker position and order vary together.
Device indices here are local to this run.

The validator requires identical IDs throughout each replay and an expected
repeated-digit prefix after ignoring whitespace. A trailing partial code
is allowed at the token cap. It checks at least two complete codes in the
control and ordinary windows. An eight-token replay can fit just one full
Qwen code, so its minimum is one. The four-token slice alone cannot prove
recall. The entire control and the four verification tokens count for that
gate. Save-buffer allocation can differ across paths as the buffer warms.
Interpret crossover intervals only within the sampled workload.

| Context | Generated | RAM active / parked (ms) | Peer active / parked (ms) |
|---:|---:|---:|---:|
| 4096 | 4 | 796 / 982 | 1447 / 2737 |
| 4096 | 16 | 2243 / 2455 | 1519 / 2813 |
| 4096 | 48 | 6131 / 6241 | 2027 / 3240 |
| 16384 | 4 | 2974 / 3702 | 5226 / 10325 |
| 16384 | 16 | 8376 / 9219 | 5430 / 10606 |
| 16384 | 32 | 15585 / 15987 | 5851 / 10602 |

Medians of individual path sums across eight 4K or four 16K observations.
All 18 model, mapping, depth and budget groups passed the token and pattern
checks for both positions. Swapping cards at 4K preserved the direction of
each decision. For continued activity the observed crossover lies between
4 and 16 generated tokens. With immediate parking it lies between 16 and
48 at 4K and between 16 and 32 at 16K. Test intermediate budgets and new
hardware independently. The two observations per group cannot support
promoting those bounds as general thresholds.

## B. Simultaneous HTTP arrivals

Both original model servers had one slot. Qwen3.8 27B ran on the 3090 Ti
and Qwen4 35B A3B on the five older cards. Both groups received work at the
same time. Each width refers to requests per server. Compare the same
four synthetic prompts in groups of one, two and four, reversing order for
the second round. The cap was 32 tokens. Measure client time until visible
content, including queueing, and time to stream completion. There are eight
calls per server per width. The maximum is a sample maximum. It does not
estimate a service percentile. The initial label check requires five correct
words. A digest match compares the same prompt with width one.

| Server | Width | Median / max first content (s) | Median completion (s) | Burst tokens/s |
|---|---:|---:|---:|---:|
| 3090 Ti | 1 | 0.395 / 0.553 | 1.043 | 30.13 |
| 3090 Ti | 2 | 0.912 / 1.438 | 1.559 | 30.73 |
| 3090 Ti | 4 | 1.948 / 3.517 | 2.596 | 30.81 |
| Five-card | 1 | 1.899 / 2.366 | 3.197 | 9.82 |
| Five-card | 2 | 3.502 / 5.096 | 4.800 | 10.02 |
| Five-card | 4 | 6.678 / 11.451 | 7.979 | 10.05 |

Burst throughput divides total generated tokens by the sum of each group's
client time spans on that endpoint. It includes prefill and excludes idle
gaps between groups. All 48 calls reached the cap with zero cache hits.
All 32 width-two and width-four outputs matched the corresponding width-one
digest. No other task label appeared. The five-card model missed the
prefix requirement on one of eight calls at each width. The 3090 Ti model
passed every prefix check. The queue added latency with little throughput
change. Compare multiple admitted slots and independent replicas before
setting production queue limits.

## Reproduce the audit

Run from this folder. Python 3.11+ and the saved receipts suffice for
the standalone audit. The optional third command exercises the existing
Orchestration comparator with no live authority.

    python3 -B verify.py
    python3 -B verify_bursts.py
    python3 -B verify.py ~/llm_orchestration/shared/scripts/rig/experiments/chat_pool

The queue and matrix2.py are the exact native case definitions and worker.
Use the [re-parking probe](../gpu_replay_20261213/repark/README.md) and
its source patch. The [patch proof](patch-proof.json) binds the private
engine patch to its parent and reconstructed Git tree. That proof used a
temporary index, not a fresh engine build. The mixed runtime and weights
were already staged. Original raw data and power logs stay on the Pi at
results/local/20261213/campaigns/20261213-ab and 20261213-gpu-bursts.
Run extract.py with the first path to regenerate the observations JSON.
It requires complete cases, child exits, matched checkpoint lengths and
positions, device bindings, cleanup and restoration. Keep any partial run
separate. The compact records include synthetic answers only.

For live repeats use a new admission and controller run ID. Never reuse
the old scheduler claim or machine paths. Follow the earlier HTTP replay
procedure for the single-slot test. bursts.py accepts two loopback ports,
the two corresponding GGUF basenames, 256 filler words and 2 rounds. Run
only against dedicated benchmark endpoints. Check both model identities,
slot availability, control and guard state before sending traffic. Neither
this test nor the native worker exercises authenticated Gateway routing,
disk recovery, process interruption or a production multi-slot server.
