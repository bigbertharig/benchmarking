# GPU Rig cross-repo contract

Wire schemas remain version 1. Ownership decision updated 2026-11-25. This document defines two kinds of shared information: **published knowledge** (model and tool catalogs) and **live state** (admission, loaded routes, execution, diagnostics). A catalog entry never implies that a model is loaded or that a tool server is running. This document owns cross-repository responsibilities. Product guides describe active behavior; the [cleanup plan](REPOSITORY_CLEANUP_PLAN.md) tracks implementation against these decisions.

## Local-runtime authority decision: 2026-11-25

When ownership is ambiguous, Orchestration owns the decision and Gateway makes a request.
Gateway alone provides cloud-model access, conversations and the dashboard. Local models
require an explicit Orchestration connection. Orchestration alone operates through its
CLI/API; a polished standalone UI is not a requirement.

Orchestration owns local offers and profile resolution, fit, placement, admission, scheduling,
leases, loading/unloading, runtime configuration, shared-model admission, recovery and the
controller heartbeat. Gateway forwards user intent, authenticates access and renders results.
Gateway may retain a display projection, but it cannot use that projection as loading authority,
start a local runtime directly, or fall back to its own scheduler when Orchestration is absent.
Conversation activity and user confirmation remain Gateway concerns; hardware transitions
are validated and executed by Orchestration. Harness continues to own agent execution policy.

Implementation acceptance: move the existing Manager and its decision tests to Orchestration;
provide a versioned authenticated service and CLI; replace Gateway's Manager with a request
client; remove Gateway's profile generator and direct-rig fallback; test independent cloud
startup, control-service operation without Gateway, refusal/uncertain-write behavior, and an
actual producer/consumer roundtrip. Source acceptance and live deployment are separate.
## Product ownership decision

The four repositories are independently usable products with optional integrations.
Each owns its state and operations. Gateway coordinates the connected installation;
other products also accept direct clients. These are implementation rules. The
standalone workflows and interfaces labelled **Planned** below have not passed acceptance.

| Product | Owns | Standalone workflow |
|---|---|---|
| Gateway | Dashboard, conversations, authenticated remote access, cloud accounts and credentialed connectors, connection configuration, operator approvals, work requests and cloud-model selection. | Cloud coding and conversations with configured workspace tools, without a local rig or sibling checkout. |
| Harness | Agent loop, model-facing tool schemas and implementations, validation and bounded execution, workspace/file/Git tools, retrieval, context/compaction, delegation, execution journals and terminal receipts. | Use its library/CLI in another project with an explicit provider and tool policy; expose its tools independently through MCP. |
| Orchestration | All local-model decisions: offers and profiles, fit, placement, admission, scheduling, leases/reservations, loading/unloading, shared-context allocation, telemetry, recovery and controller heartbeats. | Register, load, observe and stop a user's local model through its own CLI/API without Gateway or Benchmarking. |
| Benchmarking | Evaluation tasks/datasets, experiment definitions, scoring, model/runtime/tool/harness comparisons, reproducible measurements, results and published evidence. | Run a supported suite against an explicitly configured endpoint/provider and save evidence without the other services. |

### Authority and state

- A model-facing tool belongs in Harness; the controlled operation belongs to its service.
  A model-load tool calls Orchestration, and a conversation-reset tool calls Gateway.
  Tool wrappers do not edit another product's database, state files, or private modules.
- Gateway owns conversation history and operator approval records. Harness owns run journals,
  context state and tool-execution receipts. Orchestration owns leases and observed runtime
  state. Benchmarking owns measurement records. References and events cross boundaries;
  mutable databases and filesystem layouts do not.
- Gateway authenticates users, grants capabilities and records approvals in its deployment.
  Harness validates the exact call and enforces the effective grant; the owning service
  authorizes the operation again. Approval binding and uncertain-write reconciliation
  remain required even when a transport retries. Some of these checks are still Planned.
- Account credentials remain with the configured connector/provider, outside model-visible
  inputs. Gateway owns cloud accounts in the connected installation. Standalone Harness
  callers configure their own provider/connector and permission authority without Gateway.
- Networking in Gateway means public ingress, authentication, routing and connection
  management. Tool/provider clients may communicate directly through their configured
  interfaces; Gateway is not a mandatory relay for every network operation.
- Each product keeps its own unit, contract and integration tests. Benchmarking owns
  comparative evaluations and experiment evidence. Harness keeps deterministic tool/engine
  conformance fixtures and development regressions. Historical trials remain attributable.

### Measured knowledge and executable configuration

Benchmarking is authoritative for its published model identities, measured configurations,
recommended generation settings and evidence. Orchestration is authoritative for executable
runtime configuration on a particular installation. Its standalone workflow must accept a
local model that has no Benchmarking record. A Benchmarking import is an optional source
of defaults/evidence; local configuration must preserve source identity and record explicit
changes separately from the immutable imported snapshot. Local changes do not rewrite
published evidence or promote a model to a reviewed Gateway offer.

Orchestration owns local startup sampling settings, using optional Benchmarking defaults with recorded provenance. Gateway submits model intent and Orchestration applies the resolved profile. Harness inherits those settings
and supplies its task output budget. The implemented standalone path uses explicit local
runtime/provider configuration and records its provenance. Harness and Gateway must not
silently invent model-specific sampler overrides. Evaluation runs record requested and,
where observable, effective settings and the exact environment.

## Published artifacts and live interfaces

| Owner | Publishes | Consumers |
|---|---|---|
| Benchmarking | `model_library_export.json`, schema `gpu-rig-model-library/1` | Optional import by Orchestration and Harness; Gateway displays owner-provided evidence |
| Harness | `tools/dashboard_tool_catalog.json`, schema version 1, generated from `tools/tool_registry.json`; reviewed MCP tool interfaces | Gateway, Benchmarking and external tool clients |
| Gateway | OpenAI-compatible inference/model discovery; active `/v1/manager`, `/v1/rig/status` and `/v1/rig/ready-roster`; authenticated account/conversation operations | Dashboard, Harness, Benchmarking and other clients |
| Orchestration | Rig inventory/observation, physical admission, leases/claims and runtime lifecycle through its CLI; versioned rig-lifecycle/1 direct API and rig-cli/1 transport are implemented | Gateway, Benchmarking, local users and other authorized controllers |

Hardware telemetry is owned by Orchestration's rig-local guard. Its standalone
`rig observe` and lifecycle `observe` response publish
`rig-hardware-telemetry/1`: owner level/admission/reason, UTC guard sample time,
freshness, aggregate power/temperature/available memory, and per-GPU readings.
The Pi manager forwards those fields; policy consumers use
`GET /v1/manager/status?fresh=true` (Gateway CLI
`rigctl status --json --fresh`) to bypass the short dashboard cache.
Benchmarking records each owner sample and pauses new campaign scheduling on
missing or stale telemetry; after three missed samples it releases owned work
with `telemetry_aborted`, or stops on fresh owner-critical with
`thermal_aborted`. Orchestration alone sets thresholds. The retired stress
driver's 500 ms per-GPU fan/clock diagnostics and all-load 88 C default stop
remain a specialized experiment, not the managed-campaign policy.

Orchestration does not import the tool catalog. Gateway and Benchmarking hold local tool
snapshots. Discovery does not grant permission. Active catalogs grant reviewed names and
live MCP supplies argument schemas; reviewed schema digests are exported and Gateway's MCP dispatcher refuses live mismatch. A catalog entry never establishes live availability.

### Gateway and Harness interfaces (implemented source contracts; limits below)

1. **Run interface, owned by Harness:** an embedding caller or Gateway submits an objective,
   explicit provider/model capabilities, workspace/artifact references, grants and budgets.
   Stable run/attempt/request IDs identify submission, additional input, cancellation and
   reconnect/resume. Harness returns ordered events and one terminal receipt per attempt.
   Gateway persists its conversation projection; it does not write Harness journal internals.
2. **Inference interface:** Harness selects a configured provider adapter. Gateway inference
   is one adapter; direct providers do not need `/v1/rig/*`. The Gateway adapter preserves
   versioned ready-roster validation and ready-only calls. Model identity, context/output
   limits and supported features must be explicit; unknown capabilities are not fabricated.
3. **Tool interface:** Harness tools use MCP independently of the agent engine. Gateway or
   an external coding engine can invoke approved tools without adopting the Harness loop.
   Installed packages or configured services provide tools; sibling source paths are not
   the installation contract. A missing optional provider disables that capability only.

These are separate integration levels. Another harness can use the configured inference
endpoint or standalone MCP tools without implementing the Harness run API. To appear as
Gateway-managed work, it needs an adapter for its claimed run-control capabilities.
The detailed terms belong in Harness's
[integration contract](https://github.com/bigbertharig/llm-harness/blob/main/docs/ENGINE_ADAPTERS.md).
New run-control adapters must define and test schemas, capability negotiation,
authentication, errors, and producer/consumer behavior before claiming compatibility.
This document does not allocate new HTTP endpoints or promise drop-in support.

## Model knowledge artifact

The producer-owned [model-library wire contract](https://github.com/bigbertharig/benchmarking/blob/master/MODEL_LIBRARY_CONTRACT.md)
lives in Benchmarking. It defines the versioned export, hash computation, consumer
projections and compatibility rules. This shared document owns product responsibilities,
not a duplicate wire-schema implementation.

## Integrated local-model requests: implemented source, rollout separate

1. Gateway requests current offers and display metadata from Orchestration through
   `orchestration-control/1`. Orchestration owns the executable profiles and optional
   imported model evidence. Gateway keeps an in-memory presentation projection.
2. Gateway submits user intent. Orchestration resolves the profile, chooses placement and
   context, obtains admission/leases, queues and executes the load, and verifies readiness.
   The local controller and its heartbeat/reconciler run in Orchestration's service.
3. Gateway publishes owner-observed ready routes and forwards inference over its configured
   network connection. `X-Require-Ready: true` asks the owner to refuse a cold, mismatched or
   unbounded route. `/v1/models` remains an offer list rather than proof of readiness.
4. Shared-chat assignment, explicit model switching/reset and stale unload checks belong to
   Orchestration. Gateway persists returned conversation bindings and guards active turns.
5. Missing connection, unknown protocol versions and uncertain writes have explicit outcomes.
   Gateway cannot launch local models directly, claim the controller, or choose a fallback
   placement. Durable operation IDs are owned by Orchestration; uncertain writes are reconciled.

Gateway's `/v1/manager/...` routes are an authenticated facade. Orchestration's `rig-control`
service and CLI work without Gateway. Its existing hardware `rig` CLI remains independently
usable. Gateway alone runs cloud workflows. Neither source checkout nor a mutable database
is shared between products.

For migration, reconcile the old Gateway controller before starting the owner service.
The November 25 live handoff passed ordinary load/inference/unload, shared-KV
main and attached turns, and benchmark power-session recovery after interruption.
Orchestration now owns the active controller; host edits and conversation history were preserved.
See [deployment receipt](LIVE_CONTROLLER_HANDOFF_20261125.md) for topology and acceptance limits.
## OpenAI compatibility boundary

Keep the client-facing `GET /v1/models`, Chat Completions and Responses shapes where supported. [OpenAI's model-list object](https://developers.openai.com/api/reference/resources/models/methods/list) identifies a callable model with fields such as `id`, `object`, `created`, and `owned_by`; it does not define rig placement, tested context by recipe, catalog provenance, lease/claim state, or benchmark evidence. Do not overload its `id` to carry that internal contract. Use canonical IDs in the GPU Rig artifact, route IDs at inference, and explicit `/v1/manager` and `/v1/rig` APIs for local hardware semantics.

MCP is the portable protocol for tool discovery and calls. Harness's registry is the ownership/approval record; gateway's imported projection is the grant; live MCP `tools/list` supplies the JSON argument schema. [OpenAI Responses](https://developers.openai.com/api/reference/resources/responses/methods/create) can declare function or MCP tools, but that request-time declaration is not a cross-repo source of truth for tool ownership or approval. External services are discovered and enabled deliberately; they do not become dashboard tools merely because `tools/list` returns them.

For sharing outside the rig, offer the OpenAI-compatible inference facade and MCP servers first. Publish the versioned GPU Rig model artifact only to consumers that need planning or reproducible model metadata, with a stable schema and its own compatibility policy. Never expose local GGUF paths, rig credentials or hardware-control endpoints as if they were required by an OpenAI-compatible client.

## Portability and replaceable implementations

The four repositories are product boundaries, not deployment topology. They may run on one host or
several hosts and communicate through versioned artifacts, requests, events, and receipts. They must
not import another repository's private Python modules or require another repository's checkout at
runtime. Site addresses, mount roots, credentials, model paths, and service identities are private
configuration. A portable installation supplies those values and remeasures its own hardware; it does
not edit a published contract to describe one machine.

The extension boundaries below are decisions; backend and generic engine extraction remain Planned:

| Replaceable part | Stable consumer boundary | Authority that cannot move with the replacement |
|---|---|---|
| Accelerator/runtime implementation | Orchestration inventory, capability, admission, lifecycle, observation, and receipt contract | Orchestration remains final authority for physical admission and observed state. |
| Harness engine | Our Harness uses a caller task envelope, configured provider and grants, ordered events, and terminal receipt. An external Gateway adapter declares its supported subset. | Gateway grants and operator policy cannot be expanded by an engine. Our Harness broker guarantees do not transfer automatically to an external engine. |
| Inference runtime | Reviewed Orchestration runtime adapter and explicit local profile; optional Benchmarking evidence | A runtime cannot self-publish a model offer or bypass admission. |
| Tool provider | MCP plus a reviewed, digest-bound Harness catalog entry | Discovery does not grant permission; Gateway policy and Harness execution checks still apply. |

Orchestration is NVIDIA/CUDA-focused today. AMD/ROCm and Apple Silicon/Metal integrations are planned.
The expansion path keeps one Orchestration control plane with versioned backend adapters, allowing each
backend to represent its own memory and topology model through normalized capabilities and lifecycle
outcomes. An adapter may become an external package later if its release, licensing, dependencies, or
maintainership require that split.

Portable benchmark records and recipes identify the hardware/runtime backend and measured environment.
Gateway requests capabilities and desired outcomes rather than selecting cards through a vendor API.
Harness remains accelerator neutral. Its active Gateway adapter consumes a ready route;
the direct-provider adapter accepts explicit provider capabilities. The project-owned
Harness is the maintained default engine. Another harness can reuse inference or MCP
directly where supported; Gateway-managed replacement requires a tested adapter for
the capabilities it claims, not universal parity with the six research candidates.

## Change rules

- Additive fields within version 1 may be ignored by consumers. Changing the meaning or type of an existing field requires a new major schema. Importers fail closed on unknown major versions and preserve their last good local snapshot.
- A model-status or role change is a deliberate benchmarking publish and consumer sync; observed load success alone does not promote a candidate.
- A new executable recipe requires Orchestration implementation and its admission path. The active integrated request client is Gateway; the Manager belongs to Orchestration. A research recipe in the artifact remains passive.
- A new production tool starts in harness registry, passes its review/tests, enters the generated enabled catalog, and is explicitly synced into gateway and benchmarking. Test fixtures and external observations stay out of the enabled projection until promoted.
- Keep receipts and old result context, but retire old one-off runners. If a new adapter replaces a historical procedure, note that the old test used another runner and results may vary.

## Implementation status and compatibility work

Use these labels when a cross-repository claim affects an operator or consumer:

- **Active** (also called deployed) means the behavior is present in the published artifact or live interface and has a maintained verification path.
- **Experimental** means an implementation and evidence exist, but it is not a supported default.
- **Planned** means an accepted direction or acceptance requirement awaits implementation.
- **Proposed** means an option still awaits a decision.
- **Retired** means the path is historical or compatibility-only and must not be selected for new work.

The hash-verified model-library export, explicit consumer sync, local projections, and separation between cold offers and the ready roster are **Active**. Candidate models, research recipes, and individually labelled trial runtimes remain **experimental** or passive evidence; their presence in an artifact does not promote them.

Benchmarking's scoreboard and model-library export now use one latest-validated headline selector. They identify the selected measurement, methodology version, and configuration hash; managed campaign records now inherit the exact suite launch argv; direct runs may supply one explicitly. Historical commands absent from old records remain unknown. Methodology-group history remains available separately.
Reviewed Harness tool-schema digests and Gateway's mismatched-tool refusal are Active.

The optional [tested compatibility set](COMPATIBLE_SET_20261125.json) is **Active** as an operator diagnostic. It records four tested repository revisions, Benchmarking's canonical model-library hash, and Harness's reviewed tool-catalog source hash. Gateway's `tools/check_compatibility.py` validates the manifest and the observed artifacts; its consumer fixtures cover revision, hash, and missing-connection cases. A revision difference warns. Offline planning can continue with an artifact mismatch; for live use the checker blocks only the requested connected capability whose artifact is missing or incompatible. A repo used alone does not need this manifest or its sibling repos. Individual producer-owned schema/hash checks remain authoritative at import and dispatch.

## Standalone product acceptance

Each product must support its own core workflow without the other repositories or
services. Optional integration is not a prerequisite for standalone use. This is an
acceptance requirement, not a claim about the current implementation. The
[2026-11-24 isolation audit](STANDALONE_ISOLATION_AUDIT_2026-11-24.md) records
current blockers, exact audited revisions, and the required independent-install tests.

Implementation follows the [repository cleanup plan](REPOSITORY_CLEANUP_PLAN.md).
The historical audit records the pre-cleanup code; this contract records the accepted division.

## Implementation update: 2026-11-24

Read-only Orchestration inspection and its Benchmarking consumer are implemented; see
[the producer CLI contract](llm_orchestration/docs/CLI_INSPECTION.md) and
[implementation receipts](REPOSITORY_CLEANUP_PLAN.md#implementation-receipt-2026-11-24).
This does not complete standalone model loading or the Gateway/Harness run interface.
The producer-owned [model artifact contract](benchmarking/MODEL_LIBRARY_CONTRACT.md)
remains in its repository. Shared project coordination stays in this general folder.

## Implementation update: 2026-11-25

Product-owned standalone quickstarts now describe the implemented interfaces:
[Harness](llm-harness/docs/STANDALONE.md), [Gateway](llm-gateway/docs/STANDALONE.md),
[Orchestration](llm_orchestration/docs/STANDALONE.md), and
[Benchmarking](benchmarking/docs/STANDALONE.md). The run service freezes
`harness-control/1` with existing `harness-event/v1`; Gateway restart uses
`gateway-reset/1`; Orchestration exposes `rig-lifecycle/1` and `rig-cli/1`.

Run submission fixes provider configuration, workspace and tool commands on the service
side; callers request bounded grants. Unknown versions and changed arguments under an
existing mutation ID are refused. Interrupted active execution requires owner reconciliation,
not automatic write replay. Reviewed MCP schema-digest enforcement is implemented for Gateway's dispatcher and both artifact importers. Full native external-engine substitution conformance remains separate. See the November 25 implementation receipt and
explicit deployment limits in the cleanup plan; source acceptance is not a production rollout.

