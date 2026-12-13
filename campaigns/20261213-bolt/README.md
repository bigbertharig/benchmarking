# Nemotron 74B split retry

The previous 22/7/5/5/5 split requested 6526.07 MiB on the last 6144 MiB card. inspect_weights.py reads only GGUF metadata. plan.py estimates contiguous ranges, excluding the host token embedding, with output projection assigned to the final card. The score protects extra space on the parent. The old allocation reproduces the load error to 0.01 MiB.

Candidate 107/34/16/10/11 targets layer counts 54/17/8/5/5 including the output on CUDA 0/2/1/3/4. Check actual buffer sizes and layer counts in raw/bolt64/a.log before promoting. CUDA5 hosts a secondary chat. Depth gates use 64, 256, 1024 and 2048 prefilled tokens. A failed case blocks deeper runs. The final terminal receipt owns the original Qwen restoration result for both campaigns.

## Outcome

All four tested depths passed on the revised split. CUDA4 held 2,906.27 MiB of weights. The 2,048-token case took 428.90 seconds to attach and prefill. Secondary decode reached 0.67 tokens/s compared with 25.42 for the primary context. Use this recipe for a capacity control. Test host state and restoring active chats to primary compute before offering it for interactive use. Both original Qwen services restored and the controller exited 0.
