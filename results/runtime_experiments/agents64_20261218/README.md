# December 18 ? 64K qualification follow-up

All runs requested 65,536 positions with a 512-token output allowance and early stop.
The two probes use the capacity runner's 10% and 90% targets. Actual input varies by tokenizer.
Decode rates are individual probe observations under overlapping workloads.

| Model | GPUs | Shorter input / recall | Longer input / recall | Longer decode (tok/s) | Cleanup |
|---|---|---|---|---:|---|
| GPT-OSS 20B | 0 | 6,256 pass | 57,856 pass | 97.43 | Separate unload succeeded |
| Ornith 1.5 35B | 0 | 6,365 pass | 61,232 pass | 111.03 | Separate unload succeeded |
| Mellum 2.1 12B | 4, 5 | 6,372 pass | 61,238 pass | 21.73 | Runner succeeded |

The GPT-OSS and Ornith receipts retain their original cleanup errors. The rig
was locked by another load. Managed unload items `unload-1527f110a27b` and
`unload-46ea0db1e5ea` completed, and both containers were absent afterward.
Keep those measurements separate from clean qualification runs. Mellum is a
candidate pending review of its loading recipe and evidence. No ranking change.

The separate application pilot runs Harness against claims G04?G06 with
65,536 positions. Tool calls and outputs are replayed before scoring. The
staging directory on the rig is `/data/bench-staging/agents64-1218`. Its
`scores.json` contains per-claim results as each batch finishes. Flash Next
requires the complete checked Strata bundle on NVMe. The first load refused
the missing path. The retry uses the archived bundle and verifies the manifest.
