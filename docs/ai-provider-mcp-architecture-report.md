# Provider-neutral AI and MCP architecture report

Status: design for review. No implementation is included in this report.

## 1. Architecture decision

BUGNUKE will not bind its AI layer to Gemini. A provider-neutral orchestrator will run typed BUGNUKE agent tasks through a provider adapter and a reusable MCP client/tool bridge. Provider credentials, model selections, capabilities, budgets and fallback rules are configuration data. Test cases, project memory, automation assets and execution records refer to agent task and model policy IDs rather than provider-specific names, so switching providers does not rewrite QA assets.

The cloud orchestrator controls policy and persistence. Provider adapters only translate a normalized request to a provider API and return a normalized response. Tool execution remains inside BUGNUKE's allowlisted tool bridge. A model never receives unrestricted shell, database or ADB access.

```text
BUGNUKE agent task
  -> AI Orchestrator (policy, permissions, budget, audit)
  -> Model Provider Adapter
       -> native MCP session, when supported
       -> MCP-to-function-calling bridge, when tool calling is supported
       -> text-only fallback, only for tasks that need no tools
  -> normalized proposal / analysis
  -> reviewer or typed execution workflow

MCP Client / Tool Bridge
  -> local ARTEMIS MCP server (optional, authorized exploration only)
  -> future approved project tools
```

## 2. Current repository impact

- No provider client, AI task store, model capability registry, usage ledger or budget enforcement exists yet.
- Project memory already has immutable, project-scoped revisions and is suitable as an AI source, but AI proposals need separate provenance and review state.
- Runner pairing and execution leases already provide the security boundary for future typed jobs. They currently support only the synthetic fixture adapter and must not be treated as ARTEMIS execution.
- The Android plan defines ARTEMIS Python SDK for ordinary test execution and ARTEMIS MCP for optional authorized exploration. Those paths must remain separate.
- Credentials are already encrypted for environment settings. Provider credentials should use the same encrypted-secret pattern and never be copied into prompts, logs, memory, reports or model-visible tool arguments.

## 3. Provider adapter contract

Every adapter implements the same internal interface:

```text
validate_connection(config) -> health, safe_error
describe_model(config) -> capabilities, limits
complete(request, tools?, response_schema?) -> normalized response
stream(request, tools?, response_schema?) -> normalized events
estimate_usage(request) -> optional estimate
```

The adapter receives a secret handle, not a raw credential from ordinary task code. It must redact provider errors, cap response sizes, attach provider/model/request IDs and report usage when the provider supplies it.

Initial adapters:

| Adapter | Native tool/MCP path | Bridge path | Required capability checks |
| --- | --- | --- | --- |
| Gemini | Native integration where configured and supported | Function/tool calling adapter | text, vision, structured output, tools, context and rate limits |
| OpenAI | Native integration where configured and supported | Function/tool calling adapter | text, vision, structured output, tools, context and limits |
| Anthropic Claude | Native MCP integration where configured and supported | Tool-use adapter | text, vision, structured output, tools and context |
| OpenRouter | Provider API adapter | Function/tool calling adapter when model route supports it | routed model capabilities are checked per selected model |
| xAI | Provider API adapter | Function/tool calling adapter when supported | text, vision, structured output and tools per model |
| Ollama | Local HTTP adapter | Local tool/function bridge where model supports it | local availability, context, vision, tools and host capacity |
| Custom compatible endpoint | OpenAI-compatible or declared adapter contract | Function/tool calling when advertised | endpoint health, schema compatibility and declared capabilities |

Provider name alone never implies a capability. Capability checks are stored per provider/model revision and refreshed by an explicit connection test or a bounded health check.

## 4. Capability model

Each configured model must declare and verify independent flags:

- `text_generation`
- `structured_output`
- `tool_calling`
- `vision_input`
- `long_context`
- `streaming`
- `reasoning_controls`
- `native_mcp`
- `max_context_tokens`
- `max_output_tokens`
- `input_cost` and `output_cost` when supplied

The orchestrator chooses a task only when its required capabilities are satisfied. A vision-dependent evidence analysis cannot silently fall back to a text-only model. A tool-dependent task cannot silently become a natural-language answer. If no compatible fallback exists, the task stays pending with a safe explanation and the manual workflow remains available.

## 5. Separate BUGNUKE and ARTEMIS agent policies

There are two independent policy namespaces:

1. `bugnuke_agent_policy`: planning, test proposal, automation drafting, code review, failure analysis, defect drafting, memory proposal and report summarisation.
2. `artemis_agent_policy`: authorized Android exploration and ARTEMIS MCP tools.

Each policy has its own provider/model, secret handle, system policy version, allowed tools, data-sharing rule, budget and fallback chain. Users may point both policies to the same provider configuration or choose separate providers and models. Changing one policy never changes the other.

ARTEMIS Flash and Pro are execution profiles, not AI providers. Compatibility must be tested against the selected ARTEMIS revision and the selected provider policy before enabling an interactive MCP task. A provider's vision or tool support cannot be inferred from the ARTEMIS profile name.

## 6. MCP Client / Tool Bridge

The reusable bridge owns:

- MCP server registration and transport selection.
- Initialization and protocol-version negotiation.
- Tool discovery and schema validation.
- Allowlist checks by project, role, task and tool risk class.
- Typed argument validation and size limits.
- Correlation IDs, deadlines, cancellation and result size caps.
- Redaction before persistence or model return.
- Audit records for tool request, approval, result and failure.
- Session teardown and reconnect handling.

The bridge must not expose an arbitrary shell or an unrestricted MCP server to a model. ARTEMIS tools are classified separately, for example:

- Read-only: device inventory, screen state, screenshot, trace metadata.
- Controlled interaction: tap, type, navigation and bounded exploration.
- High impact: install APK, clear app data, reboot, emulator wipe, financial or ERP writes.

High-impact tools require an explicit project policy and user approval. Ordinary test execution does not depend on MCP; it uses the ARTEMIS Python SDK through a typed runner job.

## 7. MCP-to-function-calling bridge

For providers without native MCP support:

1. Discover approved MCP tools and convert their JSON Schemas into the provider's function/tool schema.
2. Send only the tools allowed for the current task and user.
3. Validate every returned tool call against the original MCP schema and policy.
4. Ask for approval before a controlled/high-impact operation.
5. Invoke the MCP tool through the bridge, never directly from the provider adapter.
6. Return a redacted, bounded result to the model.
7. Persist the tool call and result references without secrets.

If a provider does not support tool calling, it can run only tasks that need no tools. It must not receive a textual instruction that BUGNUKE then interprets as a shell or device command.

## 8. ARTEMIS integration boundary

Standard Android execution:

```text
approved test case + automation revision
  -> typed execution job
  -> Windows Local Device Agent
  -> pinned ARTEMIS Python SDK/client + explicit device serial
  -> independent assertions and business postconditions
  -> evidence upload and normalized execution result
```

Interactive exploration:

```text
authorized AI task
  -> BUGNUKE MCP Client / Tool Bridge
  -> local ARTEMIS MCP server on the user's device agent
  -> approved ARTEMIS tool
```

The MCP path is optional. ARTEMIS narrative success alone cannot become `PASSED`; BUGNUKE still evaluates the approved assertions and postconditions. ARTEMIS daemon endpoints, tool names and result fields must be discovered and pinned during the technical spike rather than guessed.

## 9. Configuration and data model proposal

Add project-scoped, immutable revisions for:

- `ai_provider_connection`: provider kind, endpoint reference, encrypted credential handle, status and audit metadata.
- `ai_model_config`: provider connection, model name, capability snapshot, limits and revision.
- `ai_agent_policy`: agent namespace, selected model, allowed tools, fallback policy, data-sharing mode and budget.
- `ai_task`: project, policy revision, input revision references, status, correlation ID and result/proposal reference.
- `ai_usage_event`: provider/model, task, input/output units, estimated cost, latency and outcome.
- `mcp_server_config`: server identity, transport, owner, enabled status and policy metadata; never raw secrets in the row.
- `mcp_tool_audit`: task, tool, arguments hash, approval, result status and artifact references; redact argument payloads.

Existing project memory and execution records remain unchanged. AI records reference them by project-scoped IDs and revisions.

## 10. Fallback and budget policy

Fallback chains are explicit and task-specific, for example:

```text
failure analysis: primary vision model -> compatible vision fallback -> manual review
test proposal: primary structured-output model -> text structured-output fallback
ARTEMIS exploration: native/bridge tool-capable model -> manual device controls
```

Fallback is allowed only when the replacement satisfies the task's required capabilities and data policy. Provider outage, quota exhaustion, budget exhaustion, invalid schema, context overflow and tool incompatibility are distinct outcomes.

Budgets are enforced before dispatch and reconciled after usage reports. Track per workspace, project, agent policy, provider/model and billing period. Use hard stops plus optional owner-approved soft warnings. Do not promise free use for Gemini, OpenAI, Claude, OpenRouter or xAI; Ollama avoids per-token provider billing but consumes local compute and storage.

## 11. Security and privacy

- Store API keys and OAuth refresh material only in encrypted secret storage.
- Pass secret handles to adapters; never include raw credentials in prompts, logs, project memory, evidence or reports.
- Redact authorization headers, cookies, tokens, private device data and sensitive ERP fields before model calls.
- Scope every task, tool, MCP session and artifact to the project and requesting role.
- Keep provider connections and ARTEMIS policy credentials separate, even if they point to the same provider.
- Allow users to disable external data sharing and use Ollama/local-only mode where configured.
- Record provider/model/revision and tool approvals for audit without storing secret values.

## 12. Compatibility risks and gates

| Risk | Gate before implementation proceeds |
| --- | --- |
| Provider claims a capability that the selected model lacks | Run model capability check and store the result with expiry |
| Native MCP behavior differs by provider/model | Test native session separately; use the bridge only when schemas and approvals pass |
| Function calling schema differs across providers | Adapter contract tests with the same canonical tool fixture |
| ARTEMIS MCP tool names or transport change | Pin ARTEMIS revision and run discovery/permission tests |
| ARTEMIS Flash/Pro support differs by provider | Matrix test each profile against each configured policy; disable unsupported combinations |
| Provider returns narrative instead of a valid tool call | Reject as non-executable and show a manual action |
| Usage data is missing or inconsistent | Apply configured estimate, mark unverified usage and enforce conservative budgets |
| External provider outage | Preserve task and evidence, use compatible fallback or manual review |
| Sensitive data leaks through tool arguments/results | Redaction tests and fail-closed policy before provider dispatch |

## 13. Proposed implementation phases after design approval

1. Provider-neutral schemas, encrypted connection handles, capability checks and usage ledger.
2. Orchestrator with one deterministic mock adapter and budget/fallback tests.
3. Provider adapters: Gemini, OpenAI, Claude, OpenRouter, xAI, Ollama and custom compatible endpoint.
4. MCP Client/Tool Bridge with a local mock MCP server and permission tests.
5. ARTEMIS MCP bridge spike using the pinned official server; no Android UI changes yet.
6. ARTEMIS Python SDK remains the separate typed execution adapter for normal Android tests.
7. Provider/model policy UI and connection tests.
8. Android interactive exploration and evidence integration after the ARTEMIS spike passes.

## Decision requested

Approve this provider-neutral separation before implementation. The first implementation should be the normalized provider/orchestrator contracts and a mock-provider test harness, followed by the MCP bridge contract. The ARTEMIS MCP integration should begin only after its actual transport, tool schemas, Flash/Pro behavior and approval boundaries are verified against a pinned revision.
