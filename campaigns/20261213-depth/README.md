# Long-context checkpointing and two-client HTTP serving

## Depth protocol

The Pi controller bb-depth-13 holds the rig claim while GPU0 runs Qwen3 1.7B and Llama 3.2 3B. The [GGUF metadata](metadata.jsonl) confirms both support the tested positions including 256 tokens of output room. Each model uses a separate 4-bit GGUF and its own chat delimiters. The frozen independent-chat probe uses 512-token batches, microbatches of 256 and flash attention requested. See [native code](runner/hostkv.cpp) and [test inputs](queue.json).

Each synthetic prompt includes one six-digit code with a repeated field-notes distractor. Put the code at 10% or 90% of the filler and ask for it at the end. The two models receive different codes. Save a snapshot with the pending greedy token and continue uninterrupted for 32 IDs. Release the chat, restore it and compare 16 IDs, then overwrite the checkpoint with the advanced state. Release again, restore and compare the next 16 IDs. The pending decision is required because the native state omits logits. The probe tests in-process serialization and exact advancement. It does not test recovery from disk or restart.

Run python3 -B verify_depth.py to validate positions, exact output IDs, growth, cleanup and answer text. The [measurements](comparison.csv) include initial and advanced serialized sizes and per-restore timings in milliseconds. Recall in the CSV checks marker presence before a special token. The independent verifier additionally checks exact trimmed answer text. Short synthetic recall cannot establish document comprehension. State size excludes allocator overhead and the runtime. Both processes share the 3090 Ti, and restores start together.

## Depth results

| Occupied tokens | Initial state per chat | Median restore |
|---:|---:|---:|
| 4,096 | 448.05 MiB | 132 ms |
| 8,192 | 896.09 MiB | 252 ms |
| 16,384 | 1,792.19 MiB | 490 ms |
| 32,768 | 3,584.38 MiB | 973 ms |

Each median covers two models, two insertion positions and both the original and advanced restores. All 16 exact answers and 32 replay blocks passed. Advancing 16 tokens increased serialized size by 1.75 MiB per chat. All eight depth cases returned to the initial GPU memory readings. These two builds used about 112 KiB per additional occupied token. Do not apply that rate to hybrid recurrent models.

## Independent HTTP clients

The separate [HTTP stage](runner/http.sh) launched the existing llama-runtime b12977 Llama 3.2 3B server with two slots and 8,192 total context on GPU0. A second container shared only its isolated network namespace. Two client threads used independent loopback HTTP streams at /v1/chat/completions. No host port was published or normal service profile changed.

The [client](runner/clients.py) sampled both slots processing during each of three overlapping pairs. Two clients then replayed their own histories in reverse order. The second pair included an intentional disconnect after eight content chunks. The other stream finished 96 chunks. A new request supplied the interrupted conversation history, then two fresh users occupied both slots. Eight requests completed and one was deliberately cancelled. Across all nine responses, no other test label appeared. All three history-based replies returned just their own labels. The [server log](raw/http/server.log) confirms task cancellation, release and subsequent use of the slot. Run python3 -B verify_http.py to check it against the [client receipt](receipts/http.json).

The reconnect uses explicit client history. This is a direct HTTP server test. Gateway authentication, server-managed session persistence, native RAM checkpoint integration with HTTP and recovery after a server restart remain separate tests. The single-host latency measurements exclude external networking. See the [terminal receipt](terminal.json) for service restoration.

## Completion audit

The original controller exited 2 after all nine stages passed and both Qwen services returned. The [original code](paired-at-run.py) compared nine successful results to eight depth configurations. The HTTP stage was an additional result. The unmodified terminal.json records that discrepancy. The [corrected controller](paired.py) requires the exact expected keys and successful service restoration. The [offline validation receipt](validation.json) records exit 0 after replaying the evidence. Run python3 -B validate.py to repeat it, including negative checks for missing, failed or unexpected cases and failed restoration. No second hardware run was needed to verify the counting fix.
