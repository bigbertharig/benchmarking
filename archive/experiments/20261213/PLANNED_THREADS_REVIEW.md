# Planned threads across the four rig repositories

The active repository-isolation work follows the [cleanup plan](REPOSITORY_CLEANUP_PLAN.md)
and [accepted ownership contract](cross%20repo%20communication%20contract.md), updated
2026-11-24. The dated thread observations below remain historical until rechecked.

Reviewed 2026-11-20 after the hardware-fit handoff and live published-profile test. This is a pickup index for unfinished work, not a deployment plan. Read current code and receipts before starting a thread.

| Thread | Current state and next step | Pickup point |
|---|---|---|
| Mobile actions and tool authority | The phone can view and continue conversations. Broader rig actions, per-tool capability checks, and process isolation need a deliberate mobile contract. | [Gateway mobile rollout](llm-gateway/docs/MOBILE_DASHBOARD.md), [security model](llm-gateway/docs/REMOTE_ACCESS_SECURITY.md) |
| Mobile conversation parity and recovery | Prompt, reply, tool, network-switch, and approval flows have been exercised. Recheck the latest transcript UI on phone and laptop, cross-device steering of a desktop-started turn, and pending approval recovery after restart. | [Gateway dashboard](llm-gateway/docs/DASHBOARD.md), [security model](llm-gateway/docs/REMOTE_ACCESS_SECURITY.md) |
| Durable Harness sessions | Gateway saved chats exist; the proposed Harness session store, event replay, conflict handling, scoped approvals, and crash reconciliation remain to implement. | [Harness session design](llm-harness/docs/REMOTE_SESSIONS_DESIGN.md) |
| Owned Harness and model comparisons | Working tool servers and comparison suites exist. Keep improving the owned Harness with evidence from external harnesses; no wholesale external harness is the target. | [Harness direction](llm-harness/docs/OWN_HARNESS_DIRECTION.md), [test playbook](llm-harness/docs/HARNESS_TEST_PLAYBOOK.md) |
| Gateway work model | The old Markdown work-plan and NFS brain/worker engine were removed. A new Gateway-owned work graph with assignment, progress, validation, retry, and receipts is future work; tool suites can supply predictable steps. | [Work organization direction](llm-gateway/docs/WORK_ORGANIZATION_DIRECTION.md) |
| Hardware authority cleanup | Orchestration now calculates detailed fit and placement; Gateway performs rough catalog and waiting policy. A live published-profile fit, load, inference, and unload passed on 2026-11-20. Remove remaining test-only duplicate fit helpers after their coverage is moved to rig tests. | [Rig model fit](llm_orchestration/shared/scripts/rig/MODEL_FIT.md), [Manager](llm-gateway/docs/MANAGER.md) |
| Model evidence and offers | Benchmarking owns the candidate/active registry and versioned export. Reviewed profiles become Gateway offers through explicit sync; a research recipe alone is not an offered route. Continue validating Strata layouts before promotion. | [New model integration](benchmarking/NEW_MODEL_INTEGRATION.md), [model loading](benchmarking/MODEL_LOADING_AND_CHAT_PLACEMENT.md) |
| Benchmark campaign packaging | Benchmarking has deterministic managed campaign submission and receipts. Package the runner and suite contract so a rig need not have a full Benchmarking checkout. | [Campaign runner](benchmarking/docker/CAMPAIGN_RUNNER.md), [cross-repo contract](cross%20repo%20communication%20contract.md) |

Email, Drive, and schedules are output channels for now; they do not start autonomous jobs. The shared drive is a data store in this installation. It is not a work queue or a required code deployment layout. The four repo READMEs and this folder's [cross-repo contract](cross%20repo%20communication%20contract.md) describe current ownership; dated reports describe the state at their recorded time.
