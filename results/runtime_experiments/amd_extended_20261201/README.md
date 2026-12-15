# AMD extended and mixed-vendor trials (2026-12-01)

Status: interrupted by a full GPU-host outage; the host was physically
restarted at 18:22 MST. This is a partial AMD experiment, not a completed
acceptance result. The Qwen result JSON and runtime logs produced before the
outage have now been copied from the GPU host to this directory.

## Completed Qwen3 8B single-Vega test

The pinned official llama.cpp Vulkan image
`sha256:7c03885f657cc7a4bdf0202f57fde8d5419ab3f1ce409a3a2d631cd689778660`
loaded Qwen3 8B Q4 on `/dev/dri/renderD133` with context 4096 and one slot.
The verbose runtime log reported Vulkan0 = RX Vega 64 at PCI 0000:0b:00.0,
37/37 layers offloaded, 4455.34 MiB Vulkan model buffer and 576 MiB Vulkan KV.

Benchmarking's `benchmark-endpoint/1` runner completed five exact-match cases
without provider errors. With the runtime's default reasoning behavior, 2/5
passed; three cases returned empty visible content. With `--reasoning off`,
4/5 passed; the remaining initials case answered RBRG rather than RBG.
These are smoke/formatting checks, not a model quality comparison.

Benchmarking's sustained-decode workload completed 768 tokens at 39.19
generation tokens/s and 281.72 prompt tokens/s. Orchestration telemetry
sampled `amdgpu` `power1_input` (PPT) 20 times: mean 217.5 W, peak 220 W,
peak temperature 67 C, mean utilization 95.6%, peak used VRAM 5,398,228,992
bytes. The computed 1.196 Wh is an estimate from sampled driver-reported
SoC power, not wall-plug energy. The direct test container was stopped.

## Gemma 3 4B second-Vega interruption

Gemma 3 4B Q4 started on `/dev/dri/renderD134` and its health endpoint
reported ready after roughly 30 seconds. The same five-case endpoint run
started. Before its result returned, the GPU host at 192.0.2.3 stopped
responding to the Pi. Ping lost all packets; `ip neigh` became FAILED.
The cause is unknown. Do not score the pending run or assume its container
was stopped. After host recovery, check uptime, kernel journal, Docker state,
AMD reset/OOM messages, and the pending benchmark result before another load.

## Mixed enumeration, no mixed load yet

A no-model container with two AMD render nodes and NVIDIA GPU 0 passed in
via `--gpus` listed only the AMD Vulkan devices. Mounting the host NVIDIA
ICD manifest read-only did not fix it. Vulkan loader diagnostics reported
`Could not get vkCreateInstance via vk_icdGetInstanceProcAddr` for
`libGLX_nvidia.so.0`. No mixed AMD/NVIDIA model load was attempted.
The next step is to repair container NVIDIA Vulkan enumeration or use a
reviewed combined CUDA+Vulkan llama.cpp build, then prove both devices in
one process before testing layer placement.

## Recovery and diagnosis

The prior boot journal ended abruptly at 17:34:24 MST. No AMD reset, PCIe
error, thermal trip, OOM, or panic appeared in its final minutes; the cause
remains unknown. Both AMD cards reappeared after the physical restart, and
Docker had no running containers. No Gemma endpoint result file was produced,
so that run remains unscored. Orchestration now owns a Pi-side crash witness
that records reachability and AMD telemetry independently of the rig; see
`~/llm_orchestration/docs/AMD_RIG_CRASH_DIAGNOSTICS_20261201.md`.
