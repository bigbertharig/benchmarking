# New GPU rig

Start on the Linux GPU host. Keep the existing rig online. This checkout
check does not provision an OS, install drivers, launch containers, change
power limits or grant a lease. It works before Gateway and Harness exist.
For a host already running services, use new directories and compare
revisions before deciding which installation should own hardware.

## 1. Obtain two sibling checkouts

Use Git and Python 3.11 or newer. From a new empty directory on a volume
with sufficient space, set PI to your authorized SSH alias for the controller
that holds the reviewed commits. Confirm the SSH host identity first.
The following paths are relative to that account's home directory.

    git clone --single-branch --branch master "${PI:?set PI}:benchmarking" benchmarking
    git clone --single-branch --branch main "${PI:?set PI}:llm_orchestration" llm_orchestration
    python3 -B benchmarking/scripts/integration/rig_preflight.py

If using another distribution remote, verify it contains the same commits.
The checkout report prints both commit IDs. To reproduce a reviewed run,
fetch and check out those exact revisions in dedicated clean clones.
A clone carries committed files only. Do not copy a live database, credentials,
leases, claims, old device indices or another rig's power configuration.
Use git pull --ff-only within each clean tracking branch for future updates.

## 2. Capture a local hardware receipt

Confirm the vendor driver works. NVIDIA telemetry needs nvidia-smi and AMD
telemetry needs readable DRM and hwmon data. Choose an existing private
directory on the intended results drive, verify its mount and check free space.
Do not assume the first rig's mount path exists here.

    umask 077
    run=$(mktemp -d "${RESULTS_ROOT:?set RESULTS_ROOT}/rig-check.XXXXXXXX")
    python3 -B benchmarking/scripts/integration/rig_preflight.py --inventory --output "$run/inventory.json"

The command queries the sibling Orchestration provider on this host. It
requires a nonempty inventory, distinct IDs and valid current/total memory
readings. Compare card count, bus topology, physical identities, memory,
temperature sensors and caps with the installed equipment. A bus address
can change after a card move. Keep the full report private. A successful
inventory is evidence of visibility only. Missing sensors, device mapping,
power limits and runtime health still need review. Preserve failed receipts
and use a fresh output path after fixes.

## 3. Prepare the runtime before any load

Follow the sibling llm_orchestration README and docs/CONTROL_PLANE.md.
Select a single controller, a new node identity, separate state storage and
a protected control credential. Confirm the hardware executor uses the
intended rig account, storage and runtime images. The reference rig's
prepare_rig.sh and check_rig.sh assume site paths and driver choices. Review
them locally. Never run the reference apply step blindly on another host.
A control service install alone does not install the GPU-side executor.

On a provisioned idle executor, review rig observe and the inventory scan
procedure in shared/scripts/rig/README.md. Stop if the controller is stale,
hardware is claimed, guard telemetry is missing or mapping is ambiguous.
Obtain model files and runtime images through the site's normal process.
Record model hashes, engine build and flags. Start with one admitted
loopback endpoint and an individually qualified card before testing splits.

## 4. Screen and qualify

Follow [GPU qualification](GPU_QUALIFICATION.md). Copy the example into the
private results directory. Replace every example device ID, cap, endpoint,
model and limit with reviewed local values. The example contains a specific
AMD card and is never a default plan. Run on the GPU host from benchmarking.

    python3 scripts/integration/gpu_qualification.py --plan "$run/plan.json" --output "$run/screen"

This is the live device preflight. Only add --execute after checking the
plan, reservation, runtime owner, independent guard and recovery procedure.
Keep the free-memory diagnostic separate from model-occupied phases.
After each case confirm cleanup and original service health. Compare solo
and paired requests before testing concurrent chat migration. See
[the handoff workflow](EXPERIMENT_WORKSPACE.md) before promoting a result.
No automatic scheduling policy is enabled by this procedure.

## Optional native replay

The experimental chat probe uses a private modified llama.cpp source tree.
The two product clones suffice for the preflight. They do not include this
tree, model weights, the build image or compiled binaries. If authorized on
the Pi, obtain the existing engine branch in a separate directory.

    git clone --single-branch --branch feature/independent-chat-bindings "${PI:?set PI}:llama.cpp" llama-native
    git -C llama-native checkout --detach 3376eb34e022e5b695be1b1b632057ff2375d77c
    python3 -B benchmarking/scripts/integration/rig_preflight.py --native-source llama-native

This checks the committed tree against the tested source. It does not prove
binary compatibility. Build the matching backends for the actual devices.
The original mixed build used CUDA architectures 61 and 86 and Vulkan.
Never transplant that list to a new host without checking its cards. Use
the [replay fixtures](../results/runtime_experiments/gpu_replay_20261213/README.md)
as historical inputs. The original matrix runner depends on its container
mounts, two AMD render nodes and original card ordinals. Rebind and verify
these before live replay. Gateway and Harness are needed only for their
respective end-to-end routing and agent tests.
