# AMD RX Vega 64 power-cap sweep (2026-12-02)

After replacement of the two-PSU setup with one 1600 W PSU, both RX Vega 64s were tested with the pinned llama.cpp Vulkan image `sha256:7c03885f657cc7a4bdf0202f57fde8d5419ab3f1ce409a3a2d631cd689778660`. Each container received only its selected AMD render node. Benchmarking's existing `runtime_char.py` sent the same 768-token Qwen3 8B Q4 sustained-decode request and recorded Orchestration's one-second AMD telemetry. Context was 4096, one slot, full GPU offload. Each single-card cap has two measured runs; the dual-card tests have one measured run per cap. These are exploratory measurements, not a statistical performance distribution.

The driver accepted `power1_cap` at 220, 180, and 140 W on each card and read back the requested value. The cap is an AMD PPT setting in microwatts, and `power1_input` is driver-reported GPU power, not total rig wall power. Both cards default to 220 W; caps were restored to 220 W after testing.

| Card / PCI | Cap | Decode tok/s, mean of 2 | Mean measured GPU W | Approx. J/generated token |
|---|---:|---:|---:|---:|
| RX Vega 64 / 13:00.0 | 220 W | 49.20 | 218.8 | 4.45 |
| RX Vega 64 / 13:00.0 | 180 W | 48.18 | 179.5 | 3.73 |
| RX Vega 64 / 13:00.0 | 140 W | 44.87 | 139.2 | 3.10 |
| RX Vega 64 / 0b:00.0 | 220 W | 39.19 | 217.9 | 5.56 |
| RX Vega 64 / 0b:00.0 | 180 W | 38.70 | 179.3 | 4.63 |
| RX Vega 64 / 0b:00.0 | 140 W | 37.30 | 139.5 | 3.74 |

At 180 W, the faster card retained 97.9% and the slower card 98.8% of their 220 W decode throughput while drawing about 18% less reported power. At 140 W, throughput retention was 91.2% and 95.2%, respectively. The 180 W setting is a promising throughput-oriented cap; 140 W saves more energy if latency is less important. No standing policy was changed.

## Simultaneous two-card check

Qwen3 8B ran on 13:00.0 while Gemma 3 4B Q4 ran on 0b:00.0. Both requests ran concurrently through separate Vulkan containers.

| Cap per card | Qwen3 8B tok/s / measured W | Gemma 3 4B tok/s / measured W |
|---:|---:|---:|
| 180 W | 48.36 / 178.9 W | 41.55 / 172.1 W |
| 220 W | 49.06 / 219.4 W | 41.49 / 186.9 W |

The Pi witness recorded 95 reachable samples during the sweep window with no missing AMD IDs or sensor faults. All six NVIDIA cards remained visible. This is a short simultaneous-load check, not an endurance pass. The test containers were stopped.

## Why the Vegas differ

A same-time, same-model Qwen3 8B run at 220 W reproduced 39.12 tok/s on 0b:00.0 versus 49.17 tok/s on 13:00.0. The sampled hardware data are in `same_workload_clock_diagnostic.json`. Both devices report the same PCI device/subsystem/revision, VBIOS `113-D0500100-104`, 64 compute units, 8 GB VRAM, 945 MHz memory clock under load, 220 W PPT default, identical power-play table hash, and a Gen 3 x16 link at the GPU.

| Under-load reading | Slower 0b:00.0 | Faster 13:00.0 |
|---|---:|---:|
| Average core clock while busy | 1525 MHz | 1458 MHz |
| Average GPU busy | 96.9% | 97.2% |
| Average driver power | 217.8 W | 219.2 W |
| Peak edge / hotspot / memory temperature | 71 / 90 / 82 C | 66 / 89 / 75 C |

The slower card was warmer, especially its memory, but its higher core clock and hotspot below the reported 105 C critical threshold do not establish thermal throttling. Its upstream PCIe path through root port 00:1b.6 and additional switches remained at Gen 1 x1 during a separate 512-token inference check; the faster card's upstream root path negotiated Gen 2 x1. The GPU-facing links on both cards remained Gen 3 x16. PCIe topology, riser quality/seating, cooling, and board-level memory behavior remain hypotheses for the speed difference. Do not attribute the gap to any one of them without a controlled physical swap or further profiling. No current-boot AER lines were found in the kernel journal.

The 16 individual JSON receipts in this directory contain completion count, timings, power, temperature, and selected vendor-qualified device ID. Runtime launch and cap application belong to Orchestration; Benchmarking owns the workload and these measurements.
