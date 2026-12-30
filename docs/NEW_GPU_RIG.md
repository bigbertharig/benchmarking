# Optional benchmarking on a GPU rig

For initial setup, clone **llm_orchestration alone** and use its
docs/NEW_GPU_RIG.md. From the Orchestration root run
`python3 -B scripts/rig_preflight.py`. The local runtime owns device
discovery, profiles, admission, placement, startup and recovery.
A rig can serve local models without this repository.

Use Orchestration's `--summary` preflight on the target host before
selecting a device. Store raw receipts under the ignored `results/local`
directory or a private external mount. Keep GPU UUIDs, hostnames, network
addresses, operator paths and live claims out of shared examples. Historical
placements are evidence for their source hosts. Discover fresh device IDs
and recheck fit before replay.

## Add the experiment tools

For measurements, use a sibling checkout of Benchmarking. From the parent
of `llm_orchestration`, clone the published repository or use a reviewed
mirror. For an existing clone, check its upstream with `git branch -vv`.
If it points to retired hardware, fetch the published branch under a new
remote name and compare histories before merging. Keep local results private.

    git clone --single-branch --branch master https://github.com/bigbertharig/benchmarking.git benchmarking
    python3 -B benchmarking/scripts/integration/rig_preflight.py

The experiment check validates a plan example without executing it.
Only --inventory invokes the sibling Orchestration preflight. Record private
results in a fresh directory on the intended mounted drive.

    umask 077
    run=$(mktemp -d "${RESULTS_ROOT:?set RESULTS_ROOT}/rig-check.XXXXXXXX")
    python3 -B llm_orchestration/scripts/rig_preflight.py --inventory --output "$run/inventory.json"

## Screen and qualify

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
The product repositories do not include this
tree, model weights, the build image or compiled binaries. Set `ENGINE_REPO`
to an authorized repository with the tested branch and commit. Skip this
optional replay if you lack that source.

    git clone --single-branch --branch feature/independent-chat-bindings "${ENGINE_REPO:?set ENGINE_REPO}" llama-native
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
