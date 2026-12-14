# Matched re-parking after a short turn

## What changed

The [first replay](../README.md) measured only one advanced save per prompt.
Here both paths restore the same in-process seed, generate 16 tokens, save the
advanced state and detach. Each path then restores its own saved state and
generates 16 more tokens to check fidelity. The verification continuation
is outside the timed cycle. Both chats run at once. Timing is per chat.

The [probe patch](slot.patch) lets an active chat select a different save
destination. Slot zero retains the seed. Slot one takes the advanced state.
The two paths can reuse slot one sequentially. The second path may reuse
buffer capacity. The 10% marker runs RAM first, and the 90% marker reverses
the order. Marker position and order therefore vary together. No runtime
service was patched.

Qwen3 1.7B and Llama 3.2 3B weights shared one RTX 3090 Ti. At 4096 and
32768 occupied tokens, Qwen used a GTX 1060 6GB for peer state and Llama
a GTX 1070. At 16384 they swapped cards. Each group covers one model,
one depth and one mapping, with two observations. These results cannot
isolate the effect of card type or establish an optimal token threshold.

## Results

| Occupied tokens | Tier | Restore + 16 tokens (ms) | Save (ms) | Full cycle (ms) |
|---:|---|---:|---:|---:|
| 4096 | RAM | 2242 | 168 | 2425 |
| 4096 | Spare GPU | 1661 | 1285 | 2955 |
| 16384 | RAM | 8373 | 672 | 9119 |
| 16384 | Spare GPU | 5563 | 5094 | 10676 |

The existing Orchestration comparator preferred the spare card for resuming
and RAM for the full cycle in all four complete model/depth groups.
No live policy was changed.

**Campaign exit 2.** Five cases passed. The 32768-token, 90% marker case
failed during the second peer window on Llama. Both answers matched the
requested code. Llama's control emitted its end-of-turn marker at token 3.
The first token difference occurred at 29 of 32, after forced continuation.
The control matched the earlier study. State sizes and position matched,
which alone cannot establish parity. The harness stopped before the RAM
arm and terminated both children. Device usage returned to baseline and
the two original servers were restored. Hold both 32K groups. Repeat with
a longer meaningful answer and compare same-device replay with the migrated
state to isolate the cause.

The medians cover four chat observations per depth. Restore plus decode
excludes the save and detach. The full cycle includes both. Initial prefill,
control generation, harness synchronization, second restore, and the final
verification decode are excluded. Those costs matter for end-to-end service
latency. The probe continues past the first stop token for a fixed workload.
Use the exact code before that token to check recall and all 32 token IDs to
check state continuity. This is a synthetic short turn using in-memory
checkpoints. It does not test restart recovery or model answer quality.

## Verification

Run from this directory with Python 3.11 or newer.

    python3 -B verify.py
    python3 -B verify.py ~/llm_orchestration/shared/scripts/rig/experiments/chat_pool

The first command verifies the [paired observations](pairs.json) against the
[shared queue](../queue.json). The second also calls the offline comparator.
Each group key is local to this one rig, build and campaign. Never use it
to select a device on another host or as a live authorization.

On the Pi, extract_pairs.py accepts the path to the original
results/local/20261213/campaigns/20261213-repark directory. It checks
the recorded partial result, restoration and successful cases separately.
A successful audit confirms the recorded failure and does not certify 32K. It writes JSON to
stdout. The raw campaign stays on the mounted drive.

For a controlled repeat, apply slot.patch to the archived
[depth probe](../../chat_pool_20261213/depth-hostkv.cpp), check the
resulting source against hostkv.sha256 and rebuild against the qualified
native runtime. Use matrix2.py in the existing depth harness with a new
campaign ID, current controller admission, telemetry, stop conditions and
service restoration. Recheck device mapping and host memory before the
first load. Keep the two snapshot buffers in the memory budget.
