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

## Verified results

All five paired cases passed. Across ten model placements the campaign verified 30 single-winner races, 60 admissions including retries, 150 policy trials and 120 shuffled restores. The bank held six saved chats per model in each case. Minimum available host memory was 25,574 MiB. Every card returned to its initial reading after each case. The controller restored the original two Qwen services.

All columns are per-model median milliseconds. Queue and CPU measure time for both users to finish. Equal and 2 to 1 use two GPU contexts. The last two columns measure the foreground user only.

| Case | Model | Restore | Queue | CPU | Equal | 2 to 1 | Active equal | Active 2 to 1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| small | tiny | 32 | 483 | 1923 | 474 | 475 | 460 | 351 |
| small | ll | 31 | 553 | 1995 | 544 | 544 | 528 | 400 |
| swapped | tiny | 31 | 400 | 1865 | 388 | 388 | 377 | 288 |
| swapped | ll | 32 | 711 | 2161 | 699 | 700 | 678 | 512 |
| cuda14 | q27 | 42 | 733 | 1872 | 721 | 721 | 700 | 532 |
| cuda14 | coder | 63 | 2297 | 4755 | 2281 | 2281 | 2211 | 1655 |
| mixed14 | q27 | 42 | 732 | 2087 | 724 | 723 | 703 | 534 |
| mixed14 | coder | 93 | 2381 | 6681 | 2371 | 2368 | 2300 | 1729 |
| hybrid35 | q27 | 44 | 735 | 2029 | 727 | 726 | 706 | 537 |
| hybrid35 | q4 | 285 | 2112 | 11815 | 2089 | 2085 | 2032 | 1584 |

The GTX 1070 reduced equal-turn completion by 18% for Qwen3 1.7B and 22% for Llama 3.2 3B relative to the GTX 1060. The mixed Coder layout took 4% longer than the CUDA layout and changed tensor proportions. The Qwen4 hybrid layout completed in 2.09 seconds at equal priority. The earlier CUDA pool64 result was 1.50 seconds on a different split. These are layout comparisons, not isolated vendor effects.

Queueing beat CPU fallback for total time in all ten rows. CPU time to first token varied from roughly half to 1.37 times the queue delay. At 2 to 1, foreground completion improved 22 to 25 percent versus equal scheduling. First secondary token took 16 to 35 percent longer and total time moved by less than 0.3 percent. These are single-rig screening medians over three repetitions, with short prompts and shared timing conditions. Repeat with independent users, measured tail latency and sustained long contexts.

All five dry runs fit the capacity example with a 256 MiB margin. Reversing inventory order preserved assignments. Missing inventory, repeated IDs, zero available memory and unknown backends were refused. These offline checks do not prove portability to a second host.
