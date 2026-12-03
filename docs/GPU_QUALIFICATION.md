# GPU qualification suite

This Benchmarking-owned suite answers a hardware question: **can a particular
card carry a known load safely and repeatably on this rig, alone and beside other
cards?** It is separate from Benchmarking's model quality, speed leaderboards,
and experiment campaigns. It is also separate from deployment validation:
Orchestration must admit and load each endpoint before the suite starts, and
must stop it afterward. The model and prompt are repeatable load stimuli, not
objects being evaluated. The runner reads Orchestration's accelerator-telemetry/1 command for the
current Linux AMD and NVIDIA rig. Future hosts can supply the same normalized
telemetry contract.

## Standard matrix for a new card

Run the same pinned GGUF, llama.cpp build, context allocation, and prompt recipe
on each card being compared. Save the model hash, image/build identity, driver,
PCI identity, link path, cooling arrangement, power cap, and ambient conditions
with the campaign. The example plan has five phases:

1. **Idle baseline:** confirm identity, baseline power, temperature, and VRAM.
2. **Short decode:** three repeat requests to reveal ordinary single-card rate.
3. **Deep prompt:** longer input to expose context/prefill and memory behavior.
4. **Sustained decode:** repeated requests for five minutes to find drift,
   temperature rise, throttling, resets, and intermittent telemetry loss.
5. **Cooldown:** measure how quickly power and temperature settle after load.

Then repeat the plan at reviewed power caps, one card at a time. For pair behavior,
prepare one split model endpoint with both device IDs and run the same phases.
For independent chats, prepare two separately admitted endpoints and list both
targets; the runner issues their requests concurrently. Compare same-vendor and
cross-vendor pairs with the same stimuli. A larger model may be needed to make a
split meaningful; record that change rather than treating scores as directly
comparable. Expand endurance beyond five minutes only after initial stability
and power wiring have been established.

## Runner

Run this Benchmarking repository on the **GPU host** with its Python environment.
The plan names vendor-qualified device IDs from Orchestration's
scripts/accelerator_telemetry.py --selection all; it never relies on Vulkan
ordinals or NVIDIA host indexes. Replace the example endpoint, card ID, and
limits with the actual admitted service and card. Set expected_power_caps_w to
the reviewed per-card cap; preflight rejects a mismatch and sampling detects
a change during the run.

Use the existing scripts/integration/managed_model.py command to request a
targeted model load through Orchestration. Its --gpu-ids argument currently
accepts numeric Manager card IDs; map these to the vendor-qualified telemetry
IDs in the plan and preserve the load receipt. Supply the returned loopback
endpoint in the plan. The runner reads telemetry through
ORCHESTRATION_TELEMETRY_COMMAND, defaulting to the sibling Orchestration
checkout. Automated load and unload are not part of this runner; Orchestration
owns admission, power caps, runtime launch, and shutdown.

~~~bash
python3 scripts/integration/gpu_qualification.py \
  --plan docs/examples/gpu_qualification_plan.example.json \
  --output /tmp/gpu-qualification-example
python3 scripts/integration/gpu_qualification.py \
  --plan /path/to/reviewed-plan.json \
  --output /path/to/new-receipt-directory --execute
~~~

The first command validates the plan and live device identity without sending
load. The second writes plan.json, preflight.json, one samples.jsonl and
receipt.json per phase, and an atomic summary.json after every phase.
The output directory must be new. A failed phase stops later phases. Preserve
the receipts and the independent Pi crash witness for an entire-host outage;
a missing terminal receipt after power loss is itself an incomplete run.

The suite fails on device disappearance, telemetry error, the configured edge
temperature or reported GPU power stop, incomplete generation, insufficient
prompt depth, or absent selected-device activity. The rig's independent guard
remains authoritative for admission and emergency limits. This runner can
stop **between** HTTP requests; one in-flight request may finish or time out
after a limit is observed. The AMD and NVIDIA driver power readings are not
wall-plug power and are not identical sensor implementations. The common
temperature field is GPU edge temperature. AMD hwmon labels add junction and
memory temperatures when exposed; the example plan sets separate stops for
both. Unsupported sensors remain absent rather than zero. Active core and
memory clocks are recorded when exposed. Do not infer thermal throttling from
temperature alone.

A hardware comparison needs the full record: decode and prefill rate, per-card
power/temperature/utilization/memory envelopes, load stability, context
behavior, cooldown, and failure modes. A single fast run is not an acceptance
result. A card that fails only in a mixed split may still be a sound isolated
worker; the report should say which topology passed rather than give the card
one global score.
