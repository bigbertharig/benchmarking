# Strata experiment runner guide

For Flash 9B and 9C runs, follow the [sample review procedure](scripts/integration/TASK_STATUS.md#standalone-flash-review).
Compare planned and observed prompt tokens and preserve failed trials. Report
valid versus requested samples before using a completed run as a baseline.

This is the benchmarking repo's intake and execution contract for Strata tests. Use [TEST_RUNNER_GUIDE.md](TEST_RUNNER_GUIDE.md) for the common experiment lifecycle and compiler. [STRATA_MEMORY_TEST_PLAN.md](STRATA_MEMORY_TEST_PLAN.md) and [EXPERT_TENSOR_PLACEMENT_TEST_PLAN.md](EXPERT_TENSOR_PLACEMENT_TEST_PLAN.md) retain dated findings, raw receipts, and open research questions. A new model, card, budget, context, or prompt is a new **case**, not a new launcher.

## Start with the question

| Example request | Case family and endpoint | Main missing choice when the request is loose |
|---|---|---|
| “Can this model run in Strata on the 3090?” | `model_fit`: catalog compatibility, read-only plan, guarded load, answer, actual placement | Exact supported family/pack and artifact; requested context |
| “Try a 70B with mostly RAM and the 3090” | Compatibility gate first; then fit only if a supported pack exists | Which exact model/quant? Does RAM mean experts/weights or KV? Is 3090 the only GPU? Do not silently switch engine or model. |
| “How little RAM can Q4 use?” | Resident-budget sweep: successful fit, latency, physical storage reads, host headroom | Allowed budget range, context and workload; distinguish fastest from minimum viable |
| “Does 16 GiB beat 12 GiB?” | Paired budget replay under independent loads, alternating order | Speed, I/O, or chat quality endpoint; cold/warm policy |
| “3090 versus 3090 plus 1060?” | Placement comparison: one GPU, layer split, or native helper cache | Which placement mechanism? A helper cache is decode-only and is not a layer split or expert row sharding. |
| “Do the 1060s help?” | Separate layer-split and helper-cache cases; report prefill and decode separately | CUDA backend and selected physical helpers; reserve/headroom |
| “Can it handle two long chats?” | `chat_sequence`: per-slot fit, state isolation, continuation, aggregate latency | Slot count, context cap per slot, occupied depth, concurrent or sequential requests |
| “How fast at 50K or 256K?” | `depth_replay`: actual occupied tokens, first token, prefill, decode, recall | A 256K *cap* with 50K occupied text is a 50K test, not 256K recall |
| “NVMe versus SATA?” | Storage-tier comparison: same pack bytes and memory settings, cold and warm phases | Which file moves, and whether cache eviction is allowed on an idle rig |
| “Does MTP/DFlash2 help?” | Drafting A/B with matched prompt, output cap and correctness | Exact mode/build; acceptance rate and generated-token count must be recorded |
| “Q2 versus Q4?” | Cross-quant fit, quality, and speed study | Model family, separate quality fixture, context/KV and capacity policy; bytes differ, so this is not a same-file engine A/B |
| “Strata versus llama.cpp?” | Engine A/B on identical GGUF bytes when supported | Same artifact, card, context, KV, cache, prompt, output and repeat policy |
| “Put the PLE table or experts on helpers” | `component_probe` first; later full-model experiment if the bridge passes correctness | Native Strata helper cache, whole-expert placement, and PLE row sharding are different mechanisms |
| “Should we update Strata?” | Version regression: plan, load, correctness, placement, speed on same pack | Old/new control and engine builds; keep the installed baseline pinned |

For a request that merely says “test,” default to a guarded fit and short correctness smoke, and label it as such. Ask a compact clarification only when model compatibility, residency target, or claimed endpoint cannot be inferred from the library and existing cases. If the user requests a speed or quality claim, establish its control and fixture before launch.

## Resolved case fields

Every case records `question`, `endpoint`, `result_class`, `baseline`, `model_id`, `family`, `pack`, exact GGUF/pack hashes, control/engine build and CUDA backend, `load_path`, physical GPU UUIDs and roles, `placement_mode`, context cap, actual occupied tokens, KV type/location, slot count, resident expert budget, GPU expert cache, file tier/device, MTP/draft mode, prompt/state fixture hash, output cap, warmup, repetitions, cache policy, memory limits, and stop/cleanup rule. Mark `not_applicable` explicitly. Record both requested and *observed* residency, GPU memory, `MemAvailable`, process memory, page cache, swap, physical block reads, load time, first-token/prefill/decode/full-request times, generated tokens, correctness oracle, and unavailable telemetry.

`placement_mode` is one of `single_gpu`, `layer_split`, `native_helper_cache`, or `experimental_bridge`. It is independent of `storage_tier` and `resident_expert_budget_gib`. The bridge mode needs a named adapter and proof class. Pipeline windows are another option, only when supported by the installed build and valid for the selected card topology. Resolve card roles to UUID/PCI bus at run time and save the mapping. A CLI plan is an admission input, not proof that a load fits or that requested placement happened.

## Load path and phases

Two registered Strata packs already have managed gateway recipes: Qwen3.6 XL and Qwen3.8 Q2. The gateway Manager handles fit/admission and the orchestration rig runtime owns their pinned launch, readiness, host-memory guard, stop, and lease. Current managed recipes validate GPU0 alone and reject arbitrary Strata runtime options. Use this route for cases it can express. A Q4 budget, alternate engine build, helper cache, or experimental placement currently needs a benchmarking-owned direct adapter under a Manager run/claim. Promote a stable mode into a registered recipe rather than carrying a second permanent launcher. Neither path downloads a model during a benchmark.

The adapter phases are: resolve request and catalog support; scan hardware/claims; verify exact artifacts and build; run non-allocating `strata launch --plan`; obtain Manager admission/claim; launch; verify route, health and effective placement; warm up; run fixed requests and telemetry; check the oracle; stop and release; write checkpoint and terminal receipt even on refusal or failure. Stop on memory pressure, swap activity beyond the case guard, wrong GPU mapping, mismatched hash, or missing physical-I/O instrumentation when I/O is the endpoint. Do not clear global page cache while another service is active.

For a **new** request, use the schema-3 compiler for parameter and order expansion, then `run_model_loading_sequence.py` for the ordered session when its adapter supports the case. Historical one-off scripts are examples of questions and controls, not a migration backlog. Read their receipts to learn what worked, then make a fresh case and reusable adapter only for the newly requested test. Do not re-run or convert past cases to justify retiring their scripts. Preserve workload fixtures and result classes where they remain useful. The current compiler does not yet implement Strata catalog resolution or verify actual placement; a compiled case is not executable until its adapter and no-load preview pass.

## Offline expert-cache policy replay

Capture separate Flash Next decode traces with Strata's `generate --dump-routing` and use the `.bin` expert profile for the same quant and build. Keep calibration and evaluation prompts independent. Save the prompt set, quant, loaded cache slot count and capture command with the inputs. Test repository, coding and long-context traces separately. The route trace contains actual routing decisions, so the replay learns only from its calibration inputs and completed windows of the current request.

```sh
python3 scripts/integration/replay_expert_placement.py \
  --strata-replay /path/to/Strata/tools/replay_cache_policy.py \
  --profile /path/to/profile.bin --slots 5000 --fills-per-window 24 \
  --train calibration.bin --held-out repo.bin coding.bin long-context.bin \
  --output expert-placement-replay.json
```

Both arms start with the same per-layer slot counts. The reference uses Strata's offline adaptive-cache policy. The candidate gives earlier layers priority for a bounded number of fills and replaces an expert only when estimated reuse increases. The report includes distinct demand reads, routed misses, fills and candidate fills evicted before use or still unused at the end. The 24-fill example matches the reference's nominal 96-fill cap over four windows, with different scheduling. Use the actual slot count for each placement. The replay assumes fills finish between windows and models one cache tier. Use the counts to choose what to measure live. Physical I/O, in-flight cancellation, stall time and token throughput require runtime measurements.

## Comparison rules and current evidence

The [Magnitude runtime preflight](scripts/integration/magnitude_flash_preflight.py) runs from the Pi under a GPU0 lease. It pins the vendor image, mounts the existing weights read-only, and runs HTTP requests inside the isolated container. Give each stage a fresh public summary path and a Gateway callback watch ID.

1. `--profile control` exercises Gemma 4 E2B at 8K with a short answer and roughly 4K occupied context.
2. `--profile flash-8k` repeats those checks with the archived Flash Next Q2_0 shards.
3. `--profile flash-64k` checks Flash Next at roughly 16K and 48K occupied context under a 64K cap.

Advance after correct visible answers, expected occupied context, summary publication, and cleanup. These checks establish runtime readiness for the matched A/B. The wall times include request overhead and can include model preparation.

Use `--profile flash-64k --compare` for the first matched pilot. It runs Magnitude under a rig lease, then loads the managed Strata pack on GPU0 after Magnitude releases the card. Both use the Flash Next Q2_0 model, 64K context, drafting disabled, identical requests, and the same correctness checks. The public summary records per-request wall time, prompt and output counts, device-wide NVMe reads, and the decode fixture result. The pilot keeps the OS page cache intact and runs once in a fixed order. Engine memory policies differ. Use alternating order and repeatable cache conditions before drawing conclusions about the placement policy itself.

Use `--profile flash-shared-prefix` for the two- and four-chat pilot. It holds one renewable GPU0 lease while Magnitude and the two explicit Strata slot configurations run in order. Each arm uses a 16K cap, identical synthetic repository prefixes, a fresh seed request for each width, and two concurrent waves with distinct private markers. Both run with a 23 GiB host cgroup cap, swap disabled, and drafting off. Record the observed prompt and cached token counts, correct chats, aggregate throughput, slowest full request, and wave-level device reads. This measures shared-prefix request serving. Strata launches separately for each slot count, and each engine retains its own GPU and resident-expert policy. The pilot intentionally preserves the OS cache.

For the depth sweep, pass `--prefix-k 32|64|128` and `--chat-count 2|4`. Each run reserves one width at one depth. The seed and scored requests must report their occupied tokens within 3% of the nominal target and leave at least 64 tokens for the answer. Start at 32K with two chats, then increase width and depth after checking correctness and fit. `--profile qwen4-shared-prefix` runs the Magnitude arm only. A pinned newer Strata build and compatibility check against the same Qwen4 artifact are required for that model's Strata arm.

For the width sweep, pass `--width-sweep` to either shared-prefix profile. It fixes the input at roughly 10K occupied tokens and submits 4, 8, then 12 chats. An optional `--chat-count` runs one width by itself. In addition to correctness, cache reuse and request throughput, this records time to first visible text and peak overlap of visible streaming intervals. The overlap is a client observation. It does not measure simultaneous GPU execution. For the Flash Next 12-request Strata wave, the installed engine is configured with its maximum of eight slots, so excess requests can queue. The public summary records both the offered width and Strata's configured slot count.

Add `--strata-prefix-pin` to `--profile flash-shared-prefix --width-sweep --chat-count 12` to isolate the Strata optimization. The runner skips the Magnitude arm and sends Strata's native prefix marker for the common repository text, ending before the per-chat scope record. Compare against the updated-build Strata arm for the same prompt bytes, width, and slot count. The request field pins a reusable checkpoint. Upstream documents a KV copy into each slot, so check cache reuse, throughput, and overlap before claiming a width gain.

For Phase 9B use `--profile flash-shared-prefix --independent-depth 250` on the Pi. This is a Strata-only fixed-slot trial on GPU0. It tries one and then two slots at a 262,144-token cap, targeting 250,000 occupied tokens in each chat. Every chat uses its own synthetic history with early and late markers, and the runner stops the ladder on the first nonpassing case. Use `--chat-count` to narrow or extend the boundary and `--independent-depth 64` for the separate 64K ladder. Record a lower bound until a higher count is tested. Visible reply overlap, exact recall, and physical state placement are separate evidence fields. This run does not attach worker-card KV.

December 26 fixed-slot boundary on GPU0, Strata 0.2.44 with the CUDA 13 engine and the 23 GiB host cap:

- **64K:** Four of four exact replies at 64,072 occupied tokens each, with all four histories still reported by `/slots` after the 691.1-second wave. Five slots opened, but four of five requests passed and one slot remained empty. The server stayed up and the cgroup recorded zero OOM events. The rejected request returned curl exit 22 and the run did not retain the HTTP status. Public run IDs `flash-strata-9b-64k-4-20261226-r1` and `flash-strata-9b-64k-5-20261226-r1`.
- **250K:** Two of two exact replies at 250,072 occupied tokens each in a 1,786.6-second wave. Three slots opened, but all three requests failed and the server no longer exposed slots afterward. The two-slot run predates the retained-slot check. Public run IDs `flash-strata-9b-250k-20261226-r1` and `flash-strata-9b-250k-3-20261226-r1`.

Both passing waves showed one visible reply stream at a time. Keep these exact-profile bounds as Strata evidence. The automatic native-slot importer expects a separately validated llama.cpp receipt.

Use `--profile flash-shared-prefix --depth-curve` for the Phase 9C latency baseline. It keeps a single 256K slot, GPU0, the same resident expert budget, and drafting disabled. It measures fresh histories at roughly 4K, 16K, 32K, 64K, 128K, and 250K in ascending then descending order. Each case checks early and late recall and the same 128-number output. Record engine prefill and decode timings when supplied, first visible text, request wall time, NVMe reads, and host cgroup peak. The OS page cache stays in place. Rows with bad recall, insufficient depth, excess prefix reuse, or incorrect generation remain visible and cannot stand in for valid speed samples. A separate allocation sweep is needed to fit a per-chat memory formula.

The Strata 9B and 9C depth fixtures send the complete chat payload to `/tokenize` before generation. The runner adjusts filler to within 16 tokens of the target and checks output headroom. A case requires an exact match between that count and the generation response's prompt usage. Counting and adjustment happen before request timing. Keep both counts in the result so a tokenizer or template mismatch is diagnosable.

- Change one primary variable per pair. For card, budget, KV, or engine comparisons, use A/B/A or alternating order and multiple prompts. Pin the same model bytes, context, occupied depth, fixture, output cap, draft mode and cache policy wherever the variable permits. Report load, prefill, decode, complete request, host/VRAM headroom and physical I/O as a tradeoff, not a single score.
- A long context **reservation** and long **occupied chat** are separate axes. A visible-answer/recall check is separate from a timing request whose tokens remain in the reasoning field. Component lookup accuracy or one-expert speed is not full-model inference evidence.
- Nov 6 Q2 layer splitting reduced NVMe reads but slowed the short-context 3090-only baseline. Nov 10 Q4 native 1060 expert caching held 5.21 GiB but did not improve one matched 16/32/50K series. These outcomes justify testing each mechanism with its own endpoint, not assuming extra cards help.
- Nov 14 Q4 12/16 GiB resident-budget runs add two useful templates. At fixed ~50K input, 16 GiB shortened one full request by 6.9% and reduced NVMe block reads by 27.15 GB, leaving less free host RAM. In the two-chat five-request sequence, totals were 494.50 s and 490.12 s; the larger budget did not materially shorten that sequence. Both were one load per arm in 16→12 order, so repeat in alternating order before a general speed claim. See `results/runtime_experiments/q38_fixed50k_speed_20261114/README.md` and `results/runtime_experiments/q38_q4_twochat_budget_20261114/README.md`.

## Upstream and installed-build delta (checked 2026-11-15)

The December 26 update moved the existing rig installation to Strata 0.2.44 (control 0.1.96, signed CUDA 13 engine 0.1.94) and the Magnitude runner to the 0.3.55 image. Earlier results retain their original runtime versions. Flash Next capacity and exact-artifact Qwen4 compatibility on the updated Strata build still require fresh runs.

The rig recipe pins Strata control 0.2.10 and engine 0.1.56. [Upstream releases](https://github.com/Niko1221/Strata/releases) list 0.2.13 with control/engine 0.1.59. The newer release changes DFlash2 defaults by card and fixes Linux expert-store loading when memory conditions permit; these can change the effective baseline. [Multi-GPU documentation](https://github.com/Niko1221/Strata/blob/main/docs/MULTI_GPU.md) describes Main/Helper/Off roles, layer splits, native helper caches and pipeline windows; read the installed `strata launch --help` before assuming a documented switch exists in 0.2.10. [The model catalog](https://github.com/Niko1221/Strata/blob/main/docs/MODELS.md) is a compatibility input, not a reason to substitute a different pack. Run a separate old/new version regression before updating a recipe or comparing speed across builds.

Q4 PLE row sharding remains a separate patched llama.cpp bridge experiment; successful exact-row reads do not make it a Strata feature. The current Q4 pack reads experts from GGUF shards and has no `experts.bin`; verify the pack format before any budget or storage case. The rig's CUDA13 engine does not run GTX 1060 kernels directly; native 1060 helper tests have used CUDA12. Preserve these build and pack distinctions in case IDs and receipts.
