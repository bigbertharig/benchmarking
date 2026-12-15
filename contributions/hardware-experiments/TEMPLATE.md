# Hardware experiment: <descriptive name>

Status: community submission; untrusted candidate build/evidence; not promoted.

## Summary

- Contributor:
- Test dates in UTC:
- Experiment class:
- Hypothesis:
- Baseline/control:
- Changed variable:
- Main result:
- Safety or validity limitation:

## Hardware topology

Describe CPUs, accelerators, VRAM/RAM, storage, buses, links, switches, worker
roles and relevant power/thermal constraints using generic node labels. Include
enough topology to explain placement and bottlenecks without publishing network
addresses, serial numbers, private hostnames, or account names.

## Software and build

- Owning project/runtime:
- Source repositories and exact commits:
- Compiler/toolchain and versions:
- Build flags:
- Patches in this submission:
- Sanitized build commands:
- Artifact checksums; do not include binaries or model weights:

## Experimental design

- Independent variable:
- Controlled variables:
- Workload/model/fixture identity and hashes:
- Placement/split/sharding:
- Warmup, repetitions and run order:
- Timing and measurement boundaries:
- Monitoring interval and sensors:
- Admission, lease or exclusivity controls:
- Abort thresholds and stop procedure:
- Expected failure modes:

Change one main variable at a time or explain why the experiment is factorial.
Preserve negative and interrupted runs.

## Results

| Run | Configuration | Output/correctness | Throughput | Latency | Memory | Power | Peak temp | Stops/errors |
|---|---|---|---:|---:|---:|---:|---:|---|
| control-1 | | | | | | | | |
| candidate-1 | | | | | | | | |

Include individual measurements behind every aggregate and distinguish observed,
derived and estimated values.

## Analysis

Explain the mechanism suggested by the evidence, plausible confounders, order
effects, measurement uncertainty, regressions and the next discriminating test.

## Reproduction and cleanup

Provide ordered commands, prerequisites, expected duration, resource claims,
safe abort steps, cleanup, and how to verify that processes, clocks, power limits,
mounts and reservations returned to their prior state.

## Proposed promotion

State whether this should remain evidence, become a repeatable campaign, add a
runner, change a runtime recipe, or require changes in another owning repository.
The maintainer makes promotion changes separately after review.
