# Pi experiment history

The main branch in ~/big-bertha tracks the briefs, original source documents, runner code, queues, timing summaries and terminal receipts. The project link resolves to Big-Bertha-20261212. The Pi external drive holds the raw measurements, binaries, older project evidence, CPU job files and recovery archives outside this Git history. Retain that drive for reproduction. A Git bundle on the same drive only protects revision history.

## December 13 baseline

- 6803663 preserves the project before the portability audit.
- 706e41c records five campaigns through pool64. The pool checksum now points at the byte-identical report-at-run.txt so the consolidated report can evolve.
- Use git log --oneline -- campaigns/20261213-portability for the next campaign. Use git log --oneline -- Big-Bertha-20261212 for brief changes.

## Code checkouts at the portability audit

| Pi checkout | Pi commit | Desktop commit | Additional Pi commits |
|---|---|---|---:|
| benchmarking | 500dc20 | 5ead388 | 32 |
| llm-gateway | 12d028e | 7bb611f | 32 |
| llm-harness | 4baa8e5 | 2c21546 | 24 |
| llm_orchestration | 69733e4 | 66a99ff | 31 |

Each Pi branch contained its corresponding desktop commit. The AMD bring-up notes and portability guidance are present on the Pi. The desktop has local changes and historical evidence. No checkout was reset or overwritten. These are local ancestry checks. Remote branch freshness was not checked.

The runtime uses the existing independent-chat build on GPU NVMe. The campaign freezes its native client and Python runner on the Pi. The production checkout revisions above do not identify that build. See the per-campaign manifests and the project patch.

## Verification

Check the terminal receipt, then run sha256sum -c SHA256SUMS inside a completed campaign. For the portability run also use python3 -B verify.py. Inspect git status --short before staging. Keep active telemetry and caches out of commits. Never copy a runner's claim or ordinal assignments to a new rig without checking its controller inventory.

## Portability handoff

- 5338d1d reconciles the five briefs with experiment and fleet evidence.
- 400af7b records the runner and placement checks.
- 3360cee contains the verified results for all five layouts.

Run python3 -B verify_archive.py from the Pi project root to check local links and the GPU campaigns and discovery evidence. The recovery bundle lives under archives with its short Git revision in the name. Verify it with git bundle verify before use. Raw data and the original handoff archives remain on the mounted drive.

## Serving, depth and live inventory

See the [depth audit](campaigns/20261213-depth/README.md) for the original exit 2, restored services and corrected offline validation. The [discovery screen](campaigns/20261213-discovery/README.md) is read-only. The controller remains the reservation authority.

## December 13 product commits

The [product revision map](PRODUCT_REVISIONS_20261213.json) records each Pi checkout, parent and paths. The first nine experiment commits remain here through 89b95a4. Each product has a scoped change with its own history. Keep raw logs, hardware captures, one-off launch scripts and recovery bundles on this external drive. Develop reusable changes in the owning product first.

| Pi checkout | Commit | Responsibility and checks |
|---|---|---|
| benchmarking | 13b6510 | Measurement record and frozen probe inputs. 31 files verified byte for byte against the archive and all nine source revisions indexed. |
| llm_orchestration | 3dcef09 | Offline device qualification and isolated admission regression. 30 tests passed. The memory decisions matched five plans on three archived inventories with a simulated active claim. |
| llm-gateway | a0724e7 | Trusted route identity and conversation recovery gates. 14 focused tests passed. |
| llm-harness | 85fe17f | Run journal isolation across cancellation and retry. 9 focused tests passed. |

The server RAM size, CPU and NUMA topology, GPU model, partitioning and usable VRAM await observation. Qualify the single-server CPU baseline before comparing independent swarm shards and GPU acceleration. Do not combine per-node memory budgets. The next live gate is authenticated multi-node recovery. No runtime or production defaults changed and no external Git push was performed.
