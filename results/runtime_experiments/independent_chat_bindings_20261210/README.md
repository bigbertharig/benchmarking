# Native independent chat bindings — 2026-12-10

This receipt covers the b12977 native prototype in
`/home/riguser/llama.cpp`, branch `feature/independent-chat-bindings`, based on
commit `1579b02545274244eb159d204218d8dfab37baf0`. The model binding remains
fixed while a second `llama_context` owns its mutable attention, indexer and
recurrent state on one explicitly selected GGML backend device.

The Pi prototype is preserved as local branch commit `3376eb34e` on
`feature/independent-chat-bindings`; it is not pushed to the upstream ggml repository.

Every row loaded one model object, created a default context A and an explicit
context B, advanced both, destroyed B, then advanced A again. A pass requires
all three `INDEPENDENT_CHAT_ATTACHED`, `INDEPENDENT_CHAT_DETACHED`, and
`INDEPENDENT_CHAT_SURVIVED` markers with process exit 0.

## Passed lifecycle matrix

| Model | Context | Immutable model binding | Explicit chat binding | Observed chat-owned state | Result |
| --- | ---: | --- | --- | --- | --- |
| Qwen3 1.7B Q4 | 16K | CUDA0 / RTX 3090 Ti | CUDA1 | 1,792 MiB KV | pass |
| Qwen3.8 27B Q4 | 8K | CUDA0 / RTX 3090 Ti, 14,674 MiB model buffer | CUDA1 / GTX 1070 | 512 MiB KV plus 149.62 MiB recurrent state | pass |
| Qwen4 35B-A3B Q4 | 8K | CUDA0-3, 10,587/4,447/3,025/2,570 MiB model buffers | CUDA4 / GTX 1060 | 160 MiB attention KV, 40 MiB indexer KV, 63.09 MiB recurrent state | pass |
| Nemotron 3.5 Bolt 74B-A9B Q3 | 8K | CUDA0-4, 20,327/3,225/3,271/4,657/5,188 MiB model buffers | CUDA5 / GTX 1060 | 64 MiB KV plus 164.69 MiB recurrent state | pass |
| Qwen3 1.7B Q4 | 8K | CUDA0 / RTX 3090 Ti | Vulkan0 / RX Vega | 896 MiB KV | pass |
| Qwen3.8 27B Q4 | 4K | CUDA0 / RTX 3090 Ti, 14,674 MiB model buffer | Vulkan0 / RX Vega | 256 MiB KV plus 149.62 MiB recurrent state | pass |
| Qwen4 35B-A3B Q4 | 4K | CUDA0-3, unchanged split | Vulkan0 / RX Vega | 80 MiB attention KV, 20 MiB indexer KV, 63.09 MiB recurrent state | pass |
| Nemotron 3.5 Bolt 74B-A9B Q3 | 4K | CUDA0-4, unchanged split | Vulkan0 / RX Vega | 32 MiB KV plus 164.69 MiB recurrent state | pass |
| Qwen2.5 Coder 14B Q4 | 4K | GTX 1070 + both RX Vegas: 2,680/2,476/2,993 MiB model buffers | weight-free GTX 1060 | 768 MiB KV | pass |

CUDA device order inside the candidate container was RTX 3090 Ti, GTX 1070,
then four GTX 1060s. The AMD tests exposed PCI `0000:0b:00.0` (rig ID 3816,
renderD134) as Vulkan0. The mixed-weight test exposed both PCI
`0000:0b:00.0` and `0000:13:00.0` (rig IDs 3816 and 5864) as Vulkan0 and
Vulkan1.

## Candidate artifacts

- CUDA source: `/data/bench-staging/llama-independent-chat-b12977-src`
- CUDA build: `/data/bench-staging/llama-independent-chat-b12977-build`
- CUDA+Vulkan build: `/data/bench-staging/llama-independent-chat-b12977-mixed-build`
- CUDA toolchain: 12.9.2, architectures 61 and 86
- Vulkan: RADV Vega 10, both physical RX Vega cards exercised as model devices;
  rig ID 3816 also exercised as a chat device

## Scope still requiring certification

These are short lifecycle and placement checks, not throughput or correctness
benchmarks at occupied depth. Remaining work includes repeated attach/detach,
multiple simultaneous independently bound chats, deep-history decode,
checkpoint export/import, admission limits, failure injection, and cleanup
telemetry over a long-running parent server. Multi-device placement inside one
chat context is also not implemented; the prototype currently selects one
explicit context-memory device.
