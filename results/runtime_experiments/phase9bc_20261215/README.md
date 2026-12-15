# Phase 9B and 9C checks for three Q4 candidates

These December 15, 2026 runs deliberately skipped the larger Phase 9A benchmark
campaigns. They measured fixed native llama.cpp chat slots, working-context
capacity, and targeted loading optimizations on the exact Q4 artifacts onboarded
the previous day. Every case used the managed loader and released its profile and
lease afterward.

The native-slot topology loads the weights once on a fixed startup GPU group. It
is not the detachable shared-KV worker topology. Ripple cannot use the latter in
Q4 because its 36.1 GiB of weights do not fit on the 24 GiB parent GPU.

## Results

| Model | Phase 9B result | Phase 9C decision |
|---|---|---|
| Inkling 2 Mini | Two, four, and eight simultaneous 16K slots passed independent recall at 80% depth on GPU0. Eight chats completed in 125.8 s with 4,718 MiB free. | Keep batch 128. Batch 256 held decode near baseline (87.8 tok/s versus 88.95) and reduced the short-prompt prefill measurement. Use at least 512 output tokens for this recall shape: the original 32-token case returned empty final answers, while the retry used 161–360 completion tokens per chat. |
| K2 Horizon 36B-A4B | Two simultaneous 8K slots passed at 80% depth on GPU0 in 6.64 s with 1,016 MiB free. This is a tight two-chat recipe, not evidence for more slots. | Keep batch 128. Batch 256 measured 109.14 tok/s versus the 111.33 tok/s onboarding baseline and left little memory headroom. |
| Ripple 65B Preview | Two and four simultaneous 16K slots passed on GPUs 0–4, but took 260.8 s and 526.3 s. Fixed multi-chat works but is not attractive for interactive service. | A four-card 16K placement on GPUs 0,1,2,3 offloaded all 81 layers. The first load calibrated the manager from split 48,10,14,9 to the final 47,10,14,10 recipe. That exact final split passed 10% and 90% recall, measured 6.18 tok/s shallow and 5.83 tok/s deep, and retained at least 1,044 MiB free per card. The five-card control below measures the effect of removing one GTX 1060 while changing the split. |

The four-card Ripple result is a separate advanced recipe. It does not raise the
95,488-token five-card baseline context limit or the 126,976-token six-card
experimental limit. Likewise, native slot counts do not automatically create a
Gateway or Orchestration multi-chat offer; admission policy must explicitly
select the recorded topology and reserves.

## Matched five-card Ripple control

Both placements ran one 16,384-token native slot on Ripple Q4 with a
512-token output allowance and all 81 layers offloaded. The four-card recipe
used split `47,10,14,10`; the five-card control used `41,9,13,9,9`.
Each placement recalled the expected code at both depths.

| Prompt depth | Prompt tokens | Four-card prefill / decode (tok/s) | Five-card prefill / decode (tok/s) |
|---|---:|---:|---:|
| 10% | 1,586 | 123.30 / 6.18 | 97.86 / 5.41 |
| 90% | 14,144 | 125.02 / 5.83 | 97.55 / 5.04 |

The four-card recipe decoded 14% faster at shallow depth and 16% faster at deep
depth in these single runs. In the deep pair, both replies used seven
completion tokens and elapsed time was 114.18 s on four cards and 146.21 s on
five. The shallow replies used seven and eighty tokens respectively, so the
shallow comparison uses throughput rather than total turn time. The five-card
control retained at least 1,538 MiB free per card at load, versus 1,054 MiB for
the four-card recipe. These results apply to this 16K placement and hardware.

The control receipts are `ripple-fivecard-16k-shallow-control.json` and
`ripple-fivecard-16k-deep-control.json`. Both runs released their profiles
and benchmark leases.
