# GPU Rig: start here from this Windows desktop

Updated 2026-11-27. This folder owns shared project documentation; the four sibling
folders are desktop checkouts. Check Git status and the owning README before using a
checkout. Pi commits and desktop revisions can differ; no synchronization is implied by
this date.

This folder is outside the four repositories. `SECURITY_PRIVATE.md` records this installation's access paths and dated security checks. Keep credentials in their protected host stores, never in these Markdown files or the public repos.

## Shared documentation

- [Cross-repo ownership and communication contract](cross%20repo%20communication%20contract.md): accepted division and integration rules.
- [Repository cleanup plan](REPOSITORY_CLEANUP_PLAN.md): implementation order and acceptance gates.
- [Standalone isolation audit](STANDALONE_ISOLATION_AUDIT_2026-11-24.md): findings at pinned revisions.
- [Big Bertha project queue](Big-Bertha-20261212/README.md) lists the December 12 priorities, tests and chat briefs.
- [Planned threads](PLANNED_THREADS_REVIEW.md): dated historical thread review.
- [Unification report](Big%20Bertha%20LLM%20System%20Unification%20Report.md): historical findings at its recorded revisions.

Keep documents coordinating all four products here, outside their Git repositories.
Each public repo retains its own README, API/artifact contracts, tests, operating guide
and implementation status. Public repos must remain understandable without this private
folder. This desktop copy is the authoritative shared-doc location; transfer copies on
other hosts are working mirrors.

## Project map

| Repository | Owns | Start with |
|---|---|---|
| [benchmarking](benchmarking/README.md) | Published model evidence, comparative evaluations, recipes, suites and results | `README.md`, `NEW_MODEL_INTEGRATION.md`, `RIG_LIMIT_TEST.md` |
| [llm_orchestration](llm_orchestration/README.md) | Local executable model profiles, hardware fit/admission, leases, runtime lifecycle and observations | `shared/scripts/rig/README.md`, `shared/scripts/rig/MODEL_FIT.md` |
| [llm-gateway](llm-gateway/README.md) | Dashboard, conversations, networking, accounts/connectors, approvals and work coordination | `docs/MANAGER.md`, `docs/DASHBOARD.md` |
| [llm-harness](llm-harness/README.md) | Model-facing tools, bounded agent execution, context, journals/receipts and conformance tests | `README.md`, `docs/OWN_HARNESS_DIRECTION.md` |

Benchmarking exports a versioned model library; Orchestration and Harness may import local projections with source hashes. Gateway displays Orchestration-provided runtime offers and evidence. Both candidate and active models are visible to back-end tests. The active label gates routine dashboard offers. Gateway submits model intent and presents results; Orchestration resolves the local model and owns all runtime decisions. The shared drive stores model files and benchmark data in this installation; it is not a task queue or control bus. See [the cross-repo contract](cross%20repo%20communication%20contract.md).

The former brain/worker plan engine, NFS task queues, and dashboard batch tab have been removed. The rig's `plan` queue now executes hardware load and unload actions only. User work and future tool-suite plans belong to Gateway and Harness.

## Connect and inspect live state

The Windows SSH aliases are in `C:\Users\Bryan\.ssh\config`. `pi-wifi` normally reaches this installation's Pi; the wired `pi` alias may be unreachable from this desktop. Addresses and the private mobile bookmark are in `SECURITY_PRIVATE.md`. The rig is reachable from the Pi. If Codex cannot read the SSH config or key, use approved access to those files rather than treating the Pi as offline.

```powershell
ssh -o BatchMode=yes pi-wifi 'hostname'
ssh -o BatchMode=yes pi-wifi 'python3 ~/llm-gateway/tools/rigctl.py status'
ssh -o BatchMode=yes pi-wifi 'ssh gpu rig observe'
ssh -N -L 8080:127.0.0.1:8080 pi-wifi  # local /dashboard/ on port 8080
```

`rigctl.py` is in the Gateway checkout on the Pi. The rig's `rig scan` refreshes its versioned hardware inventory; `rig observe` reports current GPUs, loads, leases, and work. The active managed deployment runs the Orchestration controller on the Pi; Gateway forwards local-model requests to it. Standalone model loading is documented in [Orchestration's quickstart](llm_orchestration/docs/STANDALONE.md), and live GPU load/inference/unload passed during the November 25 handoff. Preserve unrelated GPU-host edits during updates. The Pi does not currently have `rg`; use `grep`, `find`, or `sed` there.

The Pi checkouts are `/home/bryan/llm-gateway`, `/home/bryan/llm_orchestration`, `/home/bryan/benchmarking`, and `/home/bryan/llm-harness`. Each code-running host has its own checkout. The Pi's shared drive is an additional model/data store, not the canonical source tree for Benchmarking.

## Synchronize the desktop checkouts

GitHub is the shared revision source for the four repos. From this desktop, fetch and fast-forward each clean branch from `origin`; Benchmarking uses `master`, the other three use `main`. Inspect `git status --short` first and preserve untracked data. The Pi has all four checkouts; the GPU host has Benchmarking and Orchestration. As of this check, `benchmarking/docker/bench-checkpoint/` is untracked on the desktop and was left untouched.

```powershell
git -C 'C:\Users\Bryan\Desktop\GPU Rig\llm-gateway' fetch origin
git -C 'C:\Users\Bryan\Desktop\GPU Rig\llm-gateway' merge --ff-only origin/main
```

If a desktop branch diverges, inspect its commits before merging. Do not reset or delete the checkpoint directory to make a pull succeed.

## Model testing and external runtimes

For another card mix, run `rig scan`, then Benchmarking's `RIG_LIMIT_TEST.md`. For a new model, follow `NEW_MODEL_INTEGRATION.md`: prove load, placement, context, and speed first, then submit deterministic benchmark suites. Reviewed evidence is promoted through the model library and explicit Gateway offers. The November 25 live handoff passed ordinary model load/inference/unload, shared-KV main and attached turns, and benchmark power-session recovery after an interrupted runner. The final rig state was idle with no leases or claims.

Each repo's `EXTERNAL_REPOS.md` records upstream runtime links, versions, and licenses. Use the Benchmarking Strata notes for proven layouts; do not assume a recipe tested on one GPU layout generalizes to another.

Current isolation implementation and rollout limits: [November 25 receipt](REPOSITORY_CLEANUP_PLAN.md#implementation-receipt-2026-11-25).


Local-runtime authority source extraction: Orchestration now owns the Manager and exposes
`rig-control serve` / `rig-control request`. Gateway uses an authenticated
`orchestration-control/1` connection and has no local scheduler or direct command fallback.
See [Orchestration setup](llm_orchestration/docs/CONTROL_PLANE.md). The November 25 live
handoff is complete: `orchestration-control.service` owns controller `orchestration` on the Pi,
and Gateway connects over authenticated loopback HTTP on port 8092.
See [live deployment and rollback](LIVE_CONTROLLER_HANDOFF_20261125.md).

