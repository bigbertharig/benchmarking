# 3. Standalone desktop Gateway and private mobile access

> Start here. Prove an isolated cloud-only Gateway installation on the desktop, with a disposable registered workspace, saved conversation and restart. Record allowed and denied operations in results/desktop/. Keep the current Pi dashboard available throughout.

## Scope and starting evidence

Gateway owns the desktop instance, accounts, private mobile listener, network policy and approvals. Harness is optional for tools and durable execution. No local Orchestration endpoint is required for this product. Desktop SSH to the Pi was recovered. Previous Pi dashboard tests establish a pattern. Independent desktop installation and cellular acceptance remain open. Keep the Pi dashboard available during verification. The [GPU campaign](../campaigns/20261213-pool/README.md) tested native clients only. Desktop reconnect and session recovery need separate evidence.

Read Gateway docs/STANDALONE.md, docs/MOBILE_DASHBOARD.md, docs/REMOTE_ACCESS_SECURITY.md and docs/DASHBOARD.md. Check Harness docs/REMOTE_SESSIONS_DESIGN.md for replay semantics. Use a separate profile and checkout from [routing](02-routing.md). Inventory existing listeners and deployments before selecting local ports.

## Acceptance sequence

| ID | Test | Evidence to keep |
|---|---|---|
| D1 | Compare native Windows and WSL startup, path mapping and service lifetime. Install with GATEWAY_MODE=cloud and no rig dependency. | Record chosen runtime and why. Prove startup and ordinary cloud chat with Pi endpoint unavailable. Close terminals and reconnect. |
| D2 | Add one supported provider and coding integration using separate protected credentials. Register only a scratch project. | A synthetic coding turn reads, edits and transfers allowed files. Outside paths, links escaping the workspace and disabled grants are refused. Confirm the exact content sent to providers. |
| D3 | Configure a distinct desktop identity and private HTTPS address. Bind the restricted listener to loopback, with a fresh proxy token. | Private Tailscale Serve works from the intended phone. Wrong identity, host, origin, expired proxy proof and missing operation permission fail. Review effective access including broad grants. |
| D4 | Run phone and desktop views together. Disconnect mid-turn, switch Wi-Fi to cellular, reconnect and steer an accepted task. | Exactly one saved reply. Transcript order and pending approvals survive reconnect. Verify separate grants for viewing, file transfer, writes, tools and host control. |
| D5 | Restart desktop Gateway, sleep/wake and test a broken update in isolation. Simulate loss of each endpoint independently. | The other dashboard stays available. Recover saved sessions and pending decisions or report unavailable explicitly. Prove a local recovery and rollback path while physically present. |

Keep public ingress, raw backend ports, subnet routing and broad drive grants outside this design. Reuse the Pi pattern with new instance credentials. Preserve an intentional local recovery path. Capture sanitized service versions, startup logs, operation matrix and rollback proof. Record unsupported or skipped checks. No secrets, real provider transcripts or personal files in receipts.

## Home cloud backlog

Measure before buying. These tasks can proceed independently of D1-D5.

1. Inventory Pi USB storage, existing switches, VLAN boundaries, actual link speeds and model staging times. Compare local NVMe, existing shared reads and a candidate NAS with the same data and cold/warm cache. Separate same-switch transfers from routed and internet traffic. Use [fleet storage evidence](results/fleet/20261213-overnight/report/followups.md).
2. Trial independent NAS shares for hot staging, active projects and bulk archives. Verify permissions, database semantics, offline backup and an actual restore. Keep storage separate from job dispatch. Consider TrueNAS or Unraid after measuring requirements.
3. Benchmark 1/2.5/10 GbE only where devices support it. Verify isolation between controllers, GPU/worker networks, household devices and permitted NAS access. Preserve the standardized CPU pod. Record rack, cooling and UPS needs separately from throughput.
4. Pilot one application at a time with a restart and recovery drill. Candidates include private files, Jellyfin, Immich, Home Assistant, local cameras, MQTT, Zigbee/Thread coordination, Git and app hosting. Keep each application's data independently recoverable.

For design comparisons, review OpenClaw remote access, Hermes memory, NanoClaw isolation and ZeroClaw deployment. Verify actual permissions and licenses before reuse. [Desktop handoff](sources/04_DESKTOP_GATEWAY_REMOTE_ACCESS.md) / [Home infrastructure](sources/05_HOME_CLOUD_INFRASTRUCTURE.md) / [Reference catalog](sources/07_EXTERNAL_PROJECT_REFERENCES.md).
