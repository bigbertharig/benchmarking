# Read-only GPU discovery and placement

Run from this directory on the Pi with the sibling 20261213-portability campaign intact.

    python3 -B discover.py --host gpu --margin 256
    python3 -B check.py

The first command streams probe.py to Python over SSH and prints a fresh JSON report to stdout. It reads nvidia-smi telemetry and Linux DRM sysfs. It needs an existing trusted SSH alias, Python 3 and working drivers. No remote script files, GPU workloads, reservations or controller changes are required. Transport, malformed memory, missing required identity and duplicate device failures abort the report. Review snapshot.warnings for missing vendor coverage. The second command replays the committed snapshot offline, including its original busy outcome. Preserve that fixture when capturing a new report.

## Observation

At 2026-12-13 21:38:40 UTC, [observed.json](receipts/observed.json) recorded six NVIDIA and two AMD cards. All passed the limited telemetry screen. All five measured plans fit nominal total memory with a 256 MiB per-card sensitivity margin. All five lacked sufficient current free VRAM. [checks.json](receipts/checks.json) records 16 passing offline checks including synthetic full availability, order and index changes, replacement IDs and rejection cases. No additional rig was benchmarked.

The existing [placement checker](../20261213-portability/placement.py) provides measured role requirements and matching for both views. It uses the larger measured Vega peak for either AMD role. The capacity view substitutes total VRAM for free VRAM and ignores health. Driver overhead alone may prevent that result. The live view uses current free VRAM and excludes cards missing a temperature, outside 0 to below 85 C or reporting a non-default NVIDIA compute mode. These are conservative local screening choices. They cannot certify health or detect all GPU faults.

- live_fit means the live screen found an assignment.
- busy means nominal capacity fits but current memory alone prevents a match. This cannot identify who holds memory.
- health_exclusion means free memory fits before the health filter.
- no_capacity_match means model, backend, count or total memory prevents a nominal match.

## Device identity and limits

NVIDIA uses the GPU UUID. AMD uses the nonzero unique_id when available and otherwise a host-local PCI address that may change or be reused. Confirm physical identity on each host. DRM names and NVIDIA indices are observations only. The recorded Vega device, revision and subsystem tuple is the sole AMD class mapped to the historical label. Unknown AMD signatures stay unmatched. CUDA and Vulkan are candidate backend labels inferred from hardware. Backend availability, engine enumeration and physical correspondence require independent verification, especially for Vulkan. No assignment is a runtime command.

Sampling is sequential and can miss peaks. Before using any fit, recheck live claims, thermals, free VRAM, host RAM, model hashes, engine and backend mappings through the controller. Fresh hardware classes require their own qualification.

## Pi controller cross-check

Use python3 -B controller_screen.py on this Pi for the configured gpu host. It reads controller status before and after discovery. The conservative exclusion rule applies to a whole-rig experiment. Any claim or lease means this run needs to wait. Even an empty controller requires a fresh reservation and confirmed physical mapping. The tool cannot authorize a load.

In [the reserved sample](receipts/reserved.json), all five plans fit the memory snapshot but the controller reported a claim at both reads. The [other sample](receipts/under-claim.json) had enough available memory for only two. Controller ownership and free memory can change independently. The controller check is local to this installation. Other hosts require their own controller adapter.
