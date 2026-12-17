# Qwen4 native slots and repository readers

One managed Qwen4 35B-A3B Q4_K_M instance on GPU 0. The managed tools_thinking profile used 65,536 total context, four native slots, 512 reasoning tokens, slot inspection and the container's existing /tmp directory for the erase API. The initial load measured 20,628 MiB model, 850 MiB KV and 155 MiB compute on the card. No state files were saved. Each trial used an exclusive benchmark lease. All test owners were released.

- [Initial probe](initial.json) observed four slots processing simultaneously.
- [Fresh scans per call](serial-scans.json) passed all six marker checks but failed the overlap gate. Independent controller scans preceded each short request.
- [Shared in-flight scan](coalesced.json) observed all four processing, rejected a fifth claim, released one, reused its slot, rejected its stale handle and checked a surviving sibling. All six answers contained the requested marker and no other test marker. Each prompt supplied its own marker. This checks dispatch and reuse, not long-history recall.
- [Harness results](workers.json) cover two real assignments on the frozen gary23w/f-ck_data_brokers snapshot. Slot 1 looked up package requirements and the installed CLI. Slot 2 read the reporting policy. Slot 0 synthesized their answers afterward. No code from the workspace ran. The human supplied both assignments.

| Admission | Worker time | Including synthesis | Overlap observed |
|---|---:|---:|---|
| Initial parallel | 12.893 s | 18.739 s | Yes |
| Initial serial | 26.164 s | 31.400 s | No |
| Fresh coalesced parallel | 15.108 s | 22.550 s | Yes |

One pair, parallel first, differing tool calls. This is a feasibility result. The workers identified Python >=3.8, the CLI entry point and private reporting channel. A supplementary public-issue reference was misnumbered in the first parallel answer (15 instead of 18). The serial answer cited 19. Receipt presence alone does not validate citations. Require source-line verification before trusting a report.

Reproduce with the Orchestration control package available in the Python environment. On the Pi, use an exclusively managed load with the recipe above and the existing loopback tunnel. Run scripts/integration/native_chat_churn.py with --owner and --lease from that load. For readers, use Harness tools/parallel_agents.py with those arguments, --root pointing at the snapshot, --out pointing at a new private directory outside it and two assignment strings. Add --serial for the control. Cancel that specific owner in a finally block. The runner does not start or stop the model.

This uses preallocated slots. No live weight migration, device rebinding, cancellation under load, automatic task splitting or production promotion was tested. See the [historical review](../../../reports/PLACEMENT_AND_CHAT_CONTROL_2026-12-06_12.md).
