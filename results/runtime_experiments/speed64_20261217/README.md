# Long-context speed and placement, December 17

Use the [Benchmarking CLI](../../../MODEL_LIBRARY_CONTRACT.md#relative-placement-estimates)
from the repository root. To estimate a new MoE from its solo 3090 Ti speed,
use the third command with your measured value.

```sh
python3 scripts/active/placement_curves.py --model qwen4:35b-a3b
python3 scripts/active/placement_curves.py --model gemma-4:12b --json
python3 scripts/active/placement_curves.py moe 85.76
python3 scripts/active/runtime_metrics.py --report
```

## Measured controls

Each run processed 63,488 input tokens and forced 2,048 generated tokens
in a 65,536-position slot. The server marked the exact window boundary
on all calls. Both timing counts matched the targets. Decode rates use
total generated tokens divided by summed decode time. Request time
includes prefill. Load times reflect differing cache states. Layer counts
are the manager's planned transformer layers. Measured buffers confirmed
both devices held weights in each split.

| Model | Profile | GPU order | Layers | Runs | Decode tok/s | Prefill tok/s | Output tok/s incl. prefill | Mean request s | Load s |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| gemma-4:12b | default | RTX 3090 Ti | 48 | 2 | 66.47 | 1701.5 | 30.05 | 68.15 | 111.16 |
| gemma-4:12b | default | RTX 3090 Ti + GTX 1070 | 41/7 | 2 | 28.53 | 463.8 | 9.81 | 208.69 | 114.22 |
| gemma-4:26b-a4b | default | RTX 3090 Ti | 30 | 2 | 96.02 | 2340.2 | 42.24 | 48.48 | 163.53 |
| inkling-2:mini | default | RTX 3090 Ti | 48 | 2 | 72.08 | 846.9 | 19.80 | 103.41 | 53.04 |
| qwen3.6:35b-a3b-xl | default | RTX 3090 Ti | 41 | 2 | 102.82 | 2594.5 | 46.10 | 44.42 | 78.31 |
| qwen3.8:27b | interactive | RTX 3090 Ti | 65 | 2 | 31.86 | 1092.2 | 16.73 | 122.43 | 52.68 |
| qwen4:35b-a3b | default | RTX 3090 Ti | 40 | 2 | 85.76 | 2427.8 | 40.91 | 50.06 | 18.89 |
| qwen4:35b-a3b | default | RTX 3090 Ti + GTX 1070 | 32/8 | 2 | 39.25 | 958.8 | 17.29 | 118.42 | 67.03 |

## Estimate checks

The 1060 references and a November paired 1070/1060 correction were
transferred to two 64K tests. Each split used the same input token hashes
as the corresponding solo run. The percentage error is relative to the
measured speed. The proxy was selected after inspecting the new tests.
These two checks are exploratory and cannot establish a general error bound.

| 3090 Ti + 1070 | Estimate | Measured | Error |
|---|---:|---:|---:|
| Qwen4 35B A3B | 42.75 | 39.25 | +8.9% |
| Gemma 4 12B | 29.94 | 28.53 | +4.9% |

For a separate recall check, [Qwen4 split](q4recall.json) and
[solo](../working64_20261217/q4.json) each passed two independent 64K
slots at 56,550 actual input tokens per chat. Markers differed. The split
took 115.42 seconds versus 44.57 and left 5,868 MiB free on GPU0 versus
948 MiB. This supports a capacity tradeoff on this layout. It does not
establish general quality parity or qualify automatic multi-GPU dispatch.
