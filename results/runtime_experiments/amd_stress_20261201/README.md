# AMD-only Vulkan stress series (2026-12-01)

Direct, unmanaged llama.cpp Vulkan containers on the GPU host. Each container
received only its selected AMD render node(s), used the pinned image digest
`sha256:7c03885f657cc7a4bdf0202f57fde8d5419ab3f1ce409a3a2d631cd689778660`,
context 4096, one slot, and full GPU offload. Benchmarking's
`runtime_char.py` sent the same sustained-decode workload (768 completion
tokens) and recorded Orchestration accelerator telemetry. The values below
are generation token rates from llama.cpp timings. Each row is one completed
run; they are exploratory measurements, not throughput distributions.

| Model / condition | AMD placement | Tokens/s | Peak temperature | Peak driver power |
|---|---|---:|---:|---:|
| Qwen3 1.7B Q4, solo | 13:00.0 | 116.64 | 48 C | 179 W |
| Gemma 3 4B Q4, solo | 13:00.0 | 61.49 | 59 C | 209 W |
| Qwen2.5 Coder 14B Q4, layer split | 0b:00.0 + 13:00.0 | 15.56 | 45 / 49 C | 58 / 53 W |
| Qwen3 8B Q4, concurrent with Gemma | 0b:00.0 | 39.09 | 63 C | 220 W |
| Gemma 3 4B Q4, concurrent with Qwen3 | 13:00.0 | 61.50 | 58 C | 205 W |
| Gemma 3 4B Q4, swapped concurrent | 0b:00.0 | 41.48 | 67 C | 190 W |
| Qwen3 8B Q4, swapped concurrent | 13:00.0 | 49.15 | 70 C | 221 W |

The 14B runtime log reports 49/49 layers offloaded, with model buffers
3917 MiB on Vulkan0 and 4231 MiB on Vulkan1. The repeated Gemma five-case
exact-match endpoint suite completed 4/5 cases; it did not reproduce the
earlier whole-host outage.

## PSU fault during endurance round 1

An eight-round simultaneous decode run began with Gemma on 0b:00.0 and
Qwen3 8B on 13:00.0. The user heard a PSU click and confirmed that one of
the rig's two PSUs switched off. The Pi witness's last valid sample at
18:44:59 MST showed 65 C / 176 W and 73 C / 219 W on the AMD cards.
At 18:45:00 both cards' telemetry became invalid (511 C and 1072.741824 W).
These are failed sensor reads, not measured heat or power. At the same time,
the kernel reported NVIDIA Xid 79, "GPU has fallen off the bus," for two
NVIDIA cards, and AMD powerplay calls began failing. The motherboard and
CPU remained online. No endurance round completed, so the run has no
token-rate score. Containers were stopped; no further GPU load was attempted.

The full Pi-side one-second witness and kernel journal are preserved under
`~/.local/state/llm_orchestration/`. The compact transition window and
hardware diagnosis are in Orchestration's
`docs/AMD_RIG_CRASH_DIAGNOSTICS_20261201.md`. The result JSON files in
this directory are tracked; raw runtime logs are retained on the Pi and
GPU host but are ignored by the repository's log rule. Do not resume stress
tests until the PSU replacement and power wiring are verified.

The PSU was replaced on 2026-12-02. Subsequent short single- and dual-card power-cap tests passed; see `../amd_power_cap_sweep_20261202/README.md`. The failed endurance round above remains unscored.
