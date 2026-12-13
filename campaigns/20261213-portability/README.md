# Model and accelerator portability

The [queue](queue.json) reuses the pool64 native binary with five pairs of model and device assignments. All runs use a 4,096-token allocation, a padded 64-token prompt, four seed tokens and 16 continuation tokens. Read the [pool methods](../20261213-pool/README.md) for the original 32-snapshot test. This screen uses six states per model and two shuffled passes. A smaller bank keeps the cross-model screen short. Native model buffers and exact continuation IDs are checked for each placement.

| Case | First model | Second model | Weight cards for second model |
|---|---|---|---|
| small | Qwen3 1.7B on 1060 | Llama 3.2 3B | 1070 |
| swapped | Qwen3 1.7B on 1070 | Llama 3.2 3B | 1060 |
| cuda14 | Qwen3.8 27B on 3090 Ti | Qwen2.5 Coder 14B | 1070 and two 1060s |
| mixed14 | Qwen3.8 27B on 3090 Ti | Qwen2.5 Coder 14B | 1070 and two Vega cards |
| hybrid35 | Qwen3.8 27B on 3090 Ti | Qwen4 35B A3B | 1070, two 1060s and two Vega cards |

## Evidence

For each model, run three races with a one-slot budget and retry the loser after confirmed release. Then test queueing, CPU attention and GPU foreground ratios of 1, 2 and 4, three times each. More foreground tokens per cycle shorten the active turn and delay the waiting user's first token. The two model processes execute concurrently. Their native times describe each worker separately. CPU mode keeps GPU weights. GPU placement uses the normal layer distribution.

The admission experiment uses observed warm memory changes from the first two attachments plus 64 MiB with a 128 MiB floor. Add a 128 MiB margin per device for admission. Both Vega cards use the larger observed change. This is an experimental one-slot limit. It does not guarantee peak capacity.

Run python3 -B verify.py in this folder to reconstruct [comparison.csv](comparison.csv) from native replies. It checks device logs, release, parity, trial counts, shuffled controls and controller restoration. Each row reports medians in milliseconds and mean serialized state in MiB. The distinct column counts unique reference blocks out of six. Identical blocks cannot establish session isolation. The [terminal receipt](terminal.json) owns final status. The [executable manifest](manifest.sha256) identifies the frozen runner. The [device list](devices.txt) records physical cards on the test rig.

## Checking another rig

Run python3 -B check_fit.py to regenerate the example inventory and offline checks. Then run python3 -B placement.py cuda14 example-capacity.json --margin 256 for a dry run. Replace the example with a controller inventory containing one entry per physical card. Supply unique IDs, backend, device model and current free_mib. The example uses full capacity and cannot establish live availability. The 256 MiB value is a sensitivity check.

The checker maps distinct roles to compatible physical IDs, preserving tensor order, and rejects candidates below sampled peak usage plus the chosen margin. It accepts only measured device classes. For AMD use the larger of both sampled peaks and confirm the PCI mapping separately. PCI addresses are host-local. Sampling can miss brief peaks. Remap through the new rig's controller and recheck model hash, engine, available RAM, all devices, thermals, active claims and placement before testing. New accelerator classes need fresh qualification.

The captured controller and shell scripts are specific to Big Bertha, including mounts, card numbering, model restoration and reservation IDs. Do not replay them on another rig. The checker emits a candidate mapping only.
