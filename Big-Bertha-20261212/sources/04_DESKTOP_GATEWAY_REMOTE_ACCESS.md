# Gateway — independent cloud-only desktop deployment

**Date:** 2026-12-12  
**Status:** Proposed second installation; core cloud-only mode exists.  
**Owner:** Gateway / private deployment operations.

## Objective

Install a second Gateway on the desktop to access its local project files and work remotely via cloud models. It is not an additional GPU-rig controller, and it should not depend on the Pi or Orchestration. This is a separately accessible AI workspace, not necessarily a full remote desktop or general-purpose network drive.

```text
Approved phone / laptop
   |-- private HTTPS dashboard 1 --> Pi Gateway --> existing Big Bertha services
   `-- private HTTPS dashboard 2 --> Desktop Gateway --> cloud models / coding tools
                                                      --> explicitly registered desktop files
```

The same tailnet can host both dashboards at separate device addresses. There is no requirement for a second Tailscale account. Keep independent credentials, configuration, data stores and authorization policies. No shared mutable Gateway database or implicit administrative access across installations.

## Minimal components

- Gateway standalone installation with `GATEWAY_MODE=cloud`. Leave Orchestration unconfigured; no local GPU model dependencies.
- Existing supported cloud accounts / native coding integrations, configured separately. Additional Harness services or MCP tools are optional and should be installed only as needed.
- Explicit desktop workspace registrations and file-transfer permissions. Prefer least privilege rather than general drive access for every agent.
- Tailscale private Serve HTTPS ingress, dedicated restricted mobile listener and fresh local proxy secret. Separate network membership from application permission.
- Persistent service startup and an appropriate desktop sleep policy. Decide whether Gateway runs natively or in WSL; confirm that Windows paths are reachable through the selected runtime and that WSL remains running when no terminal is open.

Gateway already documents cloud-only use and independent installed-package tests in [STANDALONE.md](https://github.com/bigbertharig/llm-gateway/blob/main/docs/STANDALONE.md). Some deployment scripts remain Pi/Linux-specific. Reuse the mobile design and adapt installation, not the Pi's real site configuration.

## Remote security

The original Pi has a deliberately restricted phone ingress. The user temporarily lost remote access after an upgrade and could not escalate or reboot remotely. Preserve that security model; recover locally rather than enabling broad SSH or router forwarding to bypass it.

The second instance should reuse the same principles:

- Deny by default; narrow phone/operator access to the intended HTTPS service; audit effective policy for any broader grants. Device approval and separate service identity/tag for desktop.
- Use private Serve, not public Funnel or general subnet routing. Do not expose raw Gateway APIs, SSH, SMB/NFS, control endpoints or the entire desktop merely by adding it to the tailnet.
- Bind the mobile listener to loopback; validate authenticated proxy identity, exact host, origin and operation-specific grants. Use unique instance credentials and a fresh server-to-server token. Keep secrets and site paths out of public Git.
- Explicitly authorize workspace operations and tool execution; separate file browsing/transfer from privileged write or host-control access. Cloud model use can transmit selected file content, prompts and tool results to the provider. It is not fully local/private processing.
- Maintain an intentional local recovery path and test service updates/restarts while physically present. If a future independent recovery path is needed, design it explicitly with limited authority rather than broadening the mobile dashboard.

## Acceptance checklist

- Cloud-only startup with no Pi/Orchestration connection; ordinary cloud chat and coding work.
- Local workspace access, authorized reads and edits, file transfer and persisted conversations; blocked access outside the allowed workspace.
- Desktop and Pi dashboards both reachable through their distinct private addresses; wrong identity/host and disabled permissions are denied.
- Remote access works over cellular; phone disconnect does not interrupt accepted work; reconnect and saved conversation continuation work.
- Desktop service survives normal restart and appropriate sleep/wake conditions, or reports an explicit unavailable state.
- Pi and desktop remain independent: disable one or restart it without breaking the other's dashboard.

This is a useful product portability test: a user without GPU hardware can install only Gateway and use their existing cloud accounts. Adding Orchestration later is optional.

## Sources

- [Gateway standalone installation](https://github.com/bigbertharig/llm-gateway/blob/main/docs/STANDALONE.md)
- [Mobile dashboard](https://github.com/bigbertharig/llm-gateway/blob/main/docs/MOBILE_DASHBOARD.md)
- [Remote access security model](https://github.com/bigbertharig/llm-gateway/blob/main/docs/REMOTE_ACCESS_SECURITY.md)
- [Tailscale activation preparation](https://github.com/bigbertharig/llm-gateway/blob/main/docs/TAILSCALE_ACTIVATION_PREP.md)
- [Gateway installation boundaries](https://github.com/bigbertharig/llm-gateway/blob/main/docs/PORTABILITY.md)
