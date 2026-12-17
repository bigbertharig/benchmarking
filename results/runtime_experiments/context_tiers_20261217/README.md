# One model, multiple contexts on December 17

These trials answer three different questions. Only the separate
[whole-model experiment](../interactive_placement_20261217/README.md)
feeds automatic GPU ranking.

## Where should an active Qwen4 context live?

The Qwen4 35B A3B Q4_K_M weights stayed on the 3090 Ti. Each depth
used an independent managed load. A parent advanced after each of six
4,096-token child contexts. The order was GPU, host, host, GPU, GPU,
host. The totals below include attach, synchronized prefill, 16 decoded
tokens and detach. They exclude loading and stepping the parent.

| Input tokens | GPU median | Host median | Host / GPU |
|---|---:|---:|---:|
| [512](host512.jsonl) | 902.481 ms | 3,520.378 ms | 3.90× |
| [3,072](host3072.jsonl) | 4,630.426 ms | 18,526.483 ms | 4.00× |

All six children at each depth returned identical token IDs. Both leases
closed with 19 MiB in use on GPU 0. Host mode disables KQV offload,
so the cost includes CPU work and transfers. It does not isolate RAM
bandwidth or measure parked-state restore. [Offline replay](decisions.jsonl)
favored the GPU at both depths. Keep host spillover experimental.

Use [resident_churn.cpp](../../../scripts/integration/resident_churn.cpp)
with COMPARE_HOST=1, PROMPT_DEPTH=512 or 3072 and
`--replay "Continue the alphabet: A, B, C, D, E,"`. Related Orchestration
comparator is shared/scripts/rig/experiments/chat_pool/resident_replay.py.
The rig build used the local mixed tree based on 3376eb34e.

- Probe source SHA-256 `4e4ca04e084818a8defd9887e781577d681bcafc1742450996e9a87b5f2306c3`
- Binary SHA-256 `031d6ef384a68db7d8d1fa7f1bc57e8733acd89ce14a9dae52e1ac00966b2482`

## Can four Qwen4 chats retain different identifiers?

[Native slot run](parallel8192.json) used the 3090 Ti, tools_thinking,
65,536 total context, four fixed slots, reasoning budget 512 and
[the churn driver](../../../scripts/integration/native_chat_churn.py)
with `--filler-tokens 8192`. Unique identifiers preceded the filler.
All four slots were observed processing together. All six checks passed
including a replacement and a surviving sibling. The server counted
8,249–8,251 input tokens. The driver rejected a fifth allocation and a
stale handle, erased slots and released ownership. This tests fixed
slots only. It does not qualify movable Qwen4 contexts on other GPUs.

## Live Orchestration acceptance

On the approved Qwen3.6 shared runtime, the control service kept one
262,144-token main context on GPU 0 and attached 16K on GPU 1 and
64K on GPU 4. Concurrent replies matched APPLE and PEAR. Releasing
the 16K worker and admitting a new 32K worker on GPU 1 preserved the
64K worker's identity and 21 occupied tokens. The replacement returned
BLUE. Both workers were released and the test instance was unloaded.

A separate managed Qwen2.5-Coder 7B interactive load returned
`measured_interactive`, chose GPU 0 and answered ALMOND. The 8,192
context control returned `fit_policy` with `no_matched_control`.
Explicit GPU 3 stayed on GPU 3. The rig reported all seven devices
free after cleanup. These are operator observations from this inventory.
