# Mixed GPU placement and local worker scheduling

## Practical findings

- Preserve ordered physical card identities. Verify the actual device and
  weight buffer on every selected card before accepting mixed placements.
- Host layers increase capacity at a cost. Test time to completion and
  correctness under load before offering these placements to agents.
- Queue length alone does not predict latency. For short jobs, distinguish
  time to finish the whole batch from time an individual job waits.

## Mixed placement screen

Each entry used a managed local llama.cpp profile with two 4,096-token
slots, batch 128 and greedy decode. The control used all reported layers
on the GPUs. The paired profile reduced n_gpu_layers and enabled partial
offload with the same card order and split. All pairs completed a single
probe and two concurrent probes. All 15 paired token ID digests matched.
All prompts asked for the same counting sequence with a different job
number. This is a repeatability check with limited output diversity.

| Model | Ordered GPUs and split | Layers on GPUs | One stream tok/s | Two streams combined tok/s |
|---|---|---|---:|---:|
| Qwen2.5 Coder 14B | 3090 Ti, Vega (1,1) | 49 to 36 | 30.38 to 7.08 | 15.22 to 11.51 |
| Qwen3.8 27B | 3090 Ti, two Vegas (6,2,2) | 66 to 52 | 10.41 to 4.75 | 14.04 to 5.66 |
| Qwen2.5 Coder 14B | Vega, 1060, Vega, 1070 (3,2,2,3) | 49 to 36 | 12.36 to 5.33 | 20.67 to 2.23 |
| Qwen4 35B A3B | 1060, Vega, 1070, Vega (2,3,3,3) | 41 to 32 | 16.51 to 11.66 | 16.36 to 9.85 |

Rows are single measurements. The first two use the older mixed image
with 64 output tokens per request. The last two use the rebuilt image
with 32. The one-stream number uses server decode timing. The paired
number uses combined tokens over client wall time including prompt and
request overhead. Only compare the two sides of each comparison. The single
14B test on a 1060 and Vega also passed on the rebuilt image. Timings
for reverse14 and host14 overlap compilation and are excluded above.

In placements.json, n0 denotes the 3090 Ti, n1 the GTX 1060, n2 the
GTX 1070 and a0/a1 the two RX Vega cards in increasing PCI order.
These are labels for the recorded trials. Choose devices from fresh local
inventory. The four-card runs deliberately reverse the AMD order.
The 14B model already mapped about 418 MiB of model buffers on the
host with all layers on GPUs. This rose to about 2,488 MiB with 36 of
49 layers offloaded. Qwen4 reported substantial mapped buffers at full
offload as well. Mapped buffer sizes do not measure resident RAM.

### Image compatibility and reproduction

The original mixed image contained CUDA code for sm_86. Loading the 14B
profile with a GTX 1060 failed during CUDA warmup. The separate b12977
build included sm_61 and sm_86. We checked both architectures with
cuobjdump, packaged the binaries with Orchestration's
Dockerfile.cuda-vulkan-runtime, and selected the new image explicitly.
The old default remains in place. Follow the mixed placement section
of Orchestration's docs/NEW_GPU_RIG.md. Set runtime_backend to
cuda_vulkan, choose the image and specify a local GGUF, ordered split,
context and parallel count. For the partial partner set
allow_partial_offload and the layer count above. Never carry original
card ordinals or model paths to a different host.

On a reserved, idle local profile run
`python3 -B decode.py PORT 32 new-result.json` (or 64). Save the
load and stop receipts privately. Confirm runtime PCI identity, nonzero
weight allocations, total context, host reserve, token IDs and release.
Timing includes no model startup. Raw logs stay outside Git.

## Mixed-duration agents

Two warm single-slot 64K deployments served batches of eight independent
code-reading tasks. Each asked for the function with a disabled flag in
a different synthetic source file. Three rotated policy orders used
the same work within each round and new identifiers between rounds.
All 72 scored requests passed. The 27B used one card. Qwen4 used five
NVIDIA cards. These are separate from the mixed placement runs above.

| Policy | Median batch seconds | Median of batch mean completion seconds |
|---|---:|---:|
| 27B, longest first | 7.284 | 4.321 |
| Next free endpoint, input order | 7.651 | 3.963 |
| Static estimated finish, longest first | 7.449 | 5.171 |

The static scheduler fitted cost from two prompt lengths per endpoint.
The dispatch order differs across policies. This first screen combines
ordering and placement effects. A separate cancellation check per model
observed a busy streaming slot, disconnected, saw idle after about 52 ms
and 102 ms respectively, then verified a fresh answer. Poll interval was
50 ms. These are individual observations.

## Reproduction and checks

Run `python3 -B verify.py` in this folder offline. For live experiments
copy the Python scripts to an empty directory and add Harness tools to
PYTHONPATH. Use reserved loopback endpoints 11434 (27B) and 11435 (Qwen4).
Run eta.py, then adaptive.py using that eta.jsonl for calibration.
Do not use customer traffic. For repair.py create corpus/ from
Orchestration revision a19fcd4, copying core.py, models.py, fit.py,
device_policy.py, memory.py, observations.py and placement.py from
src/rig_control/manager/ plus shared/scripts/rig/rig.py. The seeded change
is in memory. Only a small arithmetic grammar is interpreted and no model
output is executed.

### Adaptive overflow follow-up

Adaptive dispatch recalculates the outstanding work whenever a slot frees.
It starts the shortest waiting job on the 27B. It sends work to Qwen4 only
when the predicted time to finish the entire queue falls. Per-endpoint
costs start with the prior calibration. Observed service times update the
prediction within each batch.

Four paired batches alternated order as AB, BA, BA, AB. Both policies
passed 32/32. The short-first 27B baseline finished in median 9.246 s.
The adaptive policy took 7.510 s, a reduction of 18.8%. Median batch mean
completion fell from 4.112 to 4.053 s. The scheduler sent just one task
to Qwen4 each time, the 112-function file. This is a comparison with the
short-first baseline only. The earlier 27B longest-first median was
7.284 s on different inputs. The scheduler has yet to beat that strategy
in a matched test. Vary long-job count, arrivals, deadlines and expected
output length before automatic rollout.

### Long-context repair

The seeded planner bug replaced the division by slot count with the entire
context. A similarly named field elsewhere was renamed in the prompt to
avoid a duplicate search hit. Real repository excerpts surrounded the
target. We checked basename and function plus 21 combinations of three
context sizes and seven parallel values. The strict output required one
JSON object. This measures retrieval and bounded repair on one task.
It is not a full autonomous repository edit or long-generation benchmark.

The 27B passed with 15,246 and 30,603 input tokens in 12.39 and 25.43 s.
Qwen4 used 15,257 and 30,616 input tokens in 41.33 and 88.74 s. Both
Qwen4 responses contained the correct expression inside Markdown and
therefore failed the strict contract. We retained these failures. The
1024/2048 output caps left room for longer responses but the original
answers used only 33 to 36 tokens. No timing includes local tokenization
or assembly of source context. Run repair.py first and constrained.py
for the same prompt with response_format set to json_object.

With JSON mode both models returned parseable objects in both windows.
The 27B passed twice. Qwen4 passed at 32K but divided by parallel without
guarding zero at 16K. Keep semantic checks even with constrained output.
The replay may reuse prompt state, so its timings are excluded from
comparisons of formats.

### Matched scheduling replay

Run contrast.py after eta.py and adaptive.py in a fresh results directory
with the scripts and their dependencies. The replay rotates policy order
and holds each set of eight inputs constant across policies. Values below
are seconds to finish the batch. The first two policies use only the 27B.
Adaptive starts short jobs there and assigns work to Qwen4 only when the
estimated finish time improves.

| Workload | Short first | Long first | Adaptive | Lines assigned to Qwen4 |
|---|---:|---:|---:|---:|
| One large job | 8.841 | 9.205 | 7.935 | 112 |
| Gradual size increase | 7.851 | 7.863 | 6.747 | 38 |
| Two large jobs | 9.095 | 7.440 | 7.445 | 100 |

All 72 responses passed. Adaptive assigned one job in each batch to
Qwen4. It finished earlier in two mixes and effectively tied long first
in the third. The median of per-batch mean completion times was 3.764 s
for short first, 4.806 s for long first and 3.901 s for adaptive.
Each mix ran once per policy. These HTTP trials used separate resident
workers, independent of the mixed placement probes. Repeat with held-out
repository tasks and measure supervisor retries before changing routing.
