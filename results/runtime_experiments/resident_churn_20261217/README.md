# Keeping Qwen4 resident while changing chat placement

December 17, 2026. Each of three managed runs loaded Qwen4 35B-A3B Q4_K_M once, created one parent and successively created and destroyed six 4,096-token contexts. The parent advanced after every detach. All three processes exited successfully. The two GPUs returned to 19 and 4 MiB in use after each process exited. These were sequential context replacements, separate from the [simultaneous slot experiment](../native_chat_churn_20261217/README.md).

## Measurements

One load used 20,628.48 MiB of model buffers on CUDA0, the RTX 3090 Ti. The child bound attention execution and mutable state to CUDA0 or CUDA1, a GTX 1060 6GB. The engine reported 80 and 20 MiB KV buffers per child on the requested device. Other overhead is additional. The binding order was 0, 1, 1, 0, 0, 1. Both cards were reserved for the entire run.

| Input | Median complete window on 3090 Ti | Median on GTX 1060 | Agreement |
|---|---:|---:|---|
| Fibonacci, 9 tokens | 199 ms | 7,463 ms | First prediction differed in all three cross-device pairs |
| Alphabet, 14 tokens | 195 ms | 7,488 ms | All 16 predictions matched in each trial |

Complete windows include attach, prefill, 16 decode steps and detach. Parent steps are measured separately. Each replay uses the initial local prediction stream as the next inputs for every placement. This holds the history fixed even after predictions diverge. [Initial greedy data](greedy.jsonl) used free generation without explicit timing synchronization. Only the [Fibonacci replay](replay.jsonl) and [alphabet replay](alphabet.jsonl) were used for [the comparison](decisions.jsonl).

The comparison abstains on Fibonacci. The alphabet result favors keeping this short chat on the weight card. The difference includes attention execution and transfers. No individual bottleneck was isolated. These short contexts cannot predict the result for deep histories, simultaneous users, host execution or other model families. No production placement was approved.

## Reproduction

Use the [native probe](../../scripts/integration/resident_churn.cpp) with the December 10 independent binding source 3376eb34e mounted at /src and matching b12977 mixed build libraries at /build/bin. The rig used llama-mixed-build:20261202 and the December 13 bb-night build helper. Final probe source SHA-256 was 088f5f400a3d809de539aabf7268f61455406b181e16f5d056fc63f98cf06de6. The second run used the same replay logic before adding the optional prompt argument.

Under a managed benchmark lease, expose only the verified weight and peer devices, in PCI order. Pass the GGUF path followed by --replay and optionally the quoted input "Continue the alphabet: A, B, C, D, E,". Check device identities, model buffer, process exit, parent sequence, memory return and owner release. Run Orchestration shared/scripts/rig/experiments/chat_pool/resident_replay.py on the two replay files separately. The comparator has no authority to change serving policy.

## Repository workers

The separate [reader receipt](verified_readers.json) used the preallocated four-slot Qwen4 lane and the prior frozen repository. Two workers overlapped and completed in 19.475 s, or 25.985 s including synthesis. The CPU replayed the same allowed file reads, checked snapshot hashes and uniquely matched each requested excerpt within the returned text. All five resolved path and line pairs appeared in the final response. Literal source locations are verified. Interpretation and completeness still require review.
