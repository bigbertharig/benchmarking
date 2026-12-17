# Warm interactive model placement, December 17

One Qwen2.5-Coder 7B Instruct Q4_K_M server at a time, on the same rig,
using the published interactive profile and llama-runtime:b12977.
[Trial JSON](placement.json) contains the ordered device hashes, inventory
generation, profile fingerprint and all measured requests. The index numbers
below describe that run only. Fit checks must use stable device identities.

| Whole model placement | Measured requests | Best | Median | Worst |
|---|---:|---:|---:|---:|
| RTX 3090 Ti (GPU 0) | 5/5 | 31.674 ms | 31.824 ms | 44.856 ms |
| GTX 1070 (GPU 3) | 5/5 | 149.428 ms | 160.672 ms | 213.153 ms |

Both completed all five requests with a normal stop and the exact expected
word after whitespace trimming. Request hashes and output hashes match
between layouts. The 3090 Ti was faster even comparing its slowest request
to the fastest on the 1070. This is a short warm latency experiment. It
does not measure cold starts, deep prompts, concurrent load, chat-state
relocation or general coding quality.

## Procedure and boundaries

1. Observe the rig, check the stable device pins and use Orchestration to
   load each layout independently. Verify the managed profile, model file,
   inventory generation, lease, 16,384 context, 64 microbatch and one slot.
2. Warm each deployment with WARM. Request ORANGE, SAPPHIRE, PINE, MARBLE
   and QUARTZ in order. Use temperature zero, top-p one, seed 42, a 32-token
   output cap and no prompt caching. Each measurement spans the rig-local
   HTTP request through JSON decoding. Loading, SSH and warmup are excluded.
3. Cancel only the unique trial owner in a finally block. Require a successful
   release receipt, disappearance of its lease and profile and an unchanged
   inventory generation before marking that layout clean. This checks manager
   cleanup, without measuring per-process memory return or power draw.

The original local runner SHA-256 was
`28d048ab74c65db62b3dc04a5fe384584f1bad7124c0bcc79ffc063bad580134`.
It checked the runtime image in the list of running containers. The portable
[runner](../../../scripts/integration/interactive_placement.py) accepts an
explicit control command, hardware host, model, card order and output path.
Use a fresh comparison ID and output directory on replay. The
[handoff contract](../../../MODEL_LIBRARY_CONTRACT.md) describes the review
pin and qualification checks.
