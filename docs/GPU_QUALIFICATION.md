# GPU qualification suite

For comparative inference after qualification, see the
[context ladder](INFERENCE_RESEARCH.md#context-workload-ladder).
Keep the thermal phases, timed stress, minimum prompt size and occupied-memory
thresholds in the hardware plan. Character counts are not token counts.

Benchmarking owns this operator-run workload and its evidence. Orchestration
owns card admission, device mapping, power policy, runtime launch, and the
accelerator-telemetry/1 sensor command. The model is a fixed load stimulus.
A qualification result describes a card under a particular cooling, power,
driver, model, and pairing setup; it is not a model-quality score.

## Three-hour new-card campaign

The older gpu_qualification_plan.example.json remains a short screening plan.
The 180 minutes below are **nominal test time**, per card. Model admission,
tool setup, phase handoff, and an in-flight request finishing after its timer
can increase wall time. Run pair and mixed-vendor campaigns separately.

| Phase | Time | Condition | Evidence |
|---|---:|---|---|
| Free-card memory diagnostic | 20 min | Model unloaded; tool can check most available VRAM | Data errors and allocation stability |
| Model-occupied idle | 5 min | Model loaded by Orchestration | Baseline temperature, power, VRAM |
| Model-occupied compute diagnostic | 15 min | Same card; diagnostic uses only reviewed free VRAM | Thermal and power stability under compute load |
| Model-occupied limited-memory diagnostic | 10 min | Same card; tool uses only reviewed free VRAM | Co-resident allocation and data errors |
| Prefill soak | 15 min | Continuous deep prompts | Compute-heavy inference, context loading |
| Decode soak | 60 min | Continuous long completions | Sustained tok/s, clocks, power, heat |
| Context/memory soak | 25 min | Deep prompts and a reviewed high-context allocation | VRAM pressure and long-context stability |
| Load/idle cycles | 20 min | 30 seconds requests, 30 seconds idle | Power and thermal transitions |
| Cooldown | 10 min | Model stays loaded; requests cease | Recovery behavior |

The free-card memory pass is separate because a tester cannot verify memory
currently occupied by model weights and KV cache. The two generic diagnostics
after model admission deliberately run while those allocations remain in VRAM.
They test only the remaining memory headroom; configure their allocation below
measured free VRAM with a safety margin. They are not automatically simultaneous
with active inference. A simultaneous diagnostic-plus-inference experiment can
follow after these stages pass.

Use docs/examples/gpu_qualification_free_memory_20m.template.json first.
The external command entries are **templates**, not installed programs.
Choose a diagnostic supported by the card and driver, bind it to exactly the
selected card, give it an internal duration matching the case, and verify
its reported data-error and exit status semantics. The runner executes argv
without a shell, logs the tool output, samples Orchestration telemetry, rejects
an early or failed exit, and stops its process group on a sensor limit or
deadline. The compute phase also requires sustained mean utilization. The binding field is an operator assertion: it cannot prove that a
vendor tool's device index is mapped correctly. Check the tool's own device
listing and the selected card's telemetry before starting the long campaign.
The standalone memory diagnostic may need most free VRAM; the co-resident one
must use only headroom left by the admitted model.

Next, have Orchestration admit the pinned model on the selected card. The
existing scripts/integration/managed_model.py command accepts --gpu-ids for
targeted Manager loads; its current numeric card IDs need to be mapped to the
vendor-qualified telemetry ID in the plan. Record the load receipt and the
actual loopback endpoint. Then run
docs/examples/gpu_qualification_model_occupied_160m.template.json.
Its occupied-VRAM gate checks model allocation **before** each generic tool
starts. The high-context phase additionally checks peak VRAM occupancy.
Set prompt depth, context size, model size, minimum VRAM fraction, and temperature
limits to reviewed values for that card. A deeply occupied card may not leave
enough headroom for a separate memory tester; record that phase as inapplicable
rather than over-allocating memory.

For pair behavior, repeat the inference phases with a split endpoint and both
vendor-qualified device IDs. For independent chats, provide two separately
admitted loopback endpoints; requests run concurrently. Compare same-vendor
and cross-vendor pairs with the same pinned model and settings where feasible.

## Running and interpreting the runner

Run this repository on the GPU host. Orchestration's
scripts/accelerator_telemetry.py --selection all lists the vendor-qualified
device IDs. ORCHESTRATION_TELEMETRY_COMMAND can point at an installed provider;
the default is the sibling Orchestration checkout. The runner accepts only
loopback HTTP endpoints and never selects cards, changes caps, loads models, or
unloads them. Orchestration's independent guard remains the final safety layer.

    python3 scripts/integration/gpu_qualification.py --plan PLAN.json --output NEW_DIR
    python3 scripts/integration/gpu_qualification.py --plan PLAN.json --output NEW_DIR --execute

The first form validates the plan and live device identity without sending
load. The second creates the new output directory, preflight.json, per-phase
samples.jsonl and receipt.json, and an atomic summary.json. An external phase
also writes tool.log. A failed phase prevents later phases. Preserve the
independent Pi crash witness: after a whole-host outage the final rig receipt
may be absent.

The suite stops on device disappearance, sensor failure, changed power cap,
configured edge/junction/memory temperature or GPU power limit, incomplete
generation, insufficient prompt depth, absent selected-card activity, missed
VRAM occupancy, or failed native diagnostic. It can stop between HTTP requests;
one in-flight request may finish or time out after a sensor limit, so keep the
rig's independent guard active. Reported GPU power is not wall-plug power.
The first sample at or above a configured temperature or GPU-power limit starts
a five-reading window, sampled 0.30 seconds apart (about 1.2 seconds total).
Four or more readings at or above the same sensor limit stop the phase; fewer
are recorded as unconfirmed. A temperature at least 5?C over its limit stops
immediately. The case receipt records unconfirmed, confirmed, and severe
excursions in `limit_events`, and raw readings remain in `samples.jsonl`. Device loss,
telemetry errors, and power-cap changes still stop immediately. This confirmation
filters isolated sensor spikes; it does not establish whether an isolated reported
power excursion was physical. Orchestration's independent guard remains active.
Unsupported sensors remain absent, not zero. A falling clock or tok/s warrants
investigation but does not alone prove thermal throttling.

Save the model hash, llama.cpp build or image, driver, PCI path, riser, cooling,
power cap, room conditions, and any error logs with the run. Compare the recorded first and last 10% of decode requests in the long soak,
not only the overall average. A pass for one card alone
does not imply a pass under paired or cross-vendor load.
