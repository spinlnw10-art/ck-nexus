# External Solution Assessment: MCP Gateway & Registry

Status: OBSERVED / RESEARCH ONLY / NOT INSTALLED / NOT INTEGRATED

Source repository: https://github.com/agentic-community/mcp-gateway-registry
Observed documentation/source revision: `d730ca616edc811929282c84ef13fa21b444a996` (retrieved 2026-12-03). Re-check and pin the upstream commit immediately before any build.
License: Apache-2.0 (confirmed from the repository LICENSE file).
Project: agentic-community/mcp-gateway-registry.

## What it provides

The upstream project describes itself as a unified AI asset control plane and gateway. Its registry covers MCP servers, A2A agents, reusable skills, and schema-defined custom entities. Its documented capabilities include:
- One authenticated gateway in front of MCP servers and HTTP services.
- Dynamic discovery using semantic and lexical search.
- Virtual MCP servers that aggregate tools from multiple backends.
- OAuth/OIDC integration with Keycloak, Entra ID, Okta, Auth0, Cognito, and PingFederate.
- Per-user egress authentication and credential brokering.
- Security scanning and fail-closed admission for registered servers, agents, and skills.
- Federation with external registries, including the Anthropic MCP Registry.
- Audit logs, health monitoring, and OpenTelemetry metrics.

Documented architecture separates a registry control plane from a gateway data plane. The registry stores asset inventory, policy, and audit records; the gateway validates authentication/authorization, rate-limits, and routes calls.

## Runtime and operational dependencies

The upstream installation guide documents Docker/Podman, Keycloak or another identity provider, MongoDB/DocumentDB, and an embeddings model for the standard Docker setup. Production options include Kubernetes/EKS and AWS ECS. The default deployment is not a lightweight single-binary addition. The API reference documents public `GET /health` and `GET /.well-known/ai-catalog.json` discovery surfaces; management endpoints such as `GET /api/servers` are permission-filtered and most management APIs require an authenticated session or bearer token. The public Git repository itself is source code, not a running registry service, so CK-NEXUS still needs a separately deployed registry URL before it can connect.

The current CK-NEXUS Ubuntu development VM has 1 vCPU and 3 GiB RAM. Do not deploy the complete upstream stack into the CK-NEXUS production host or assume the development VM is sufficient for a representative full-stack evaluation. First measure a separate disposable lab or a dedicated test host.

## Fit with CK-NEXUS

Potentially complementary:
- External MCP server inventory and discovery.
- Federation and catalog interoperability.
- A gateway for third-party MCP services.
- Upstream security-scanning and audit capabilities.

Potential overlap:
- CK-NEXUS already has its own MCP server, connector fabric, tool discovery, policy/approval boundary, AGNES execution gateway, evidence ledger, and global-knowledge discovery.
- Duplicating the upstream registry as a second authority could create conflicting identities, permissions, and audit truth.

## Recommended integration shape

1. Keep CK-NEXUS as the authority for its own task state, policy decisions, approvals, sandbox execution, verification, and release evidence.
2. Treat MCP Gateway & Registry as an optional external MCP catalog/gateway, not as a replacement for CK-NEXUS Policy Kernel or Execution Gateway.
3. Start with a read-only adapter: health/discovery, list/search metadata, server/tool manifests, version, license, and provenance. Do not register, enable, or invoke remote tools during initial evaluation.
4. Normalize upstream assets into CK-NEXUS Tool Discovery records. Preserve upstream ID, canonical URL, source commit/version, observation time, declared scopes, auth type, license, and manifest digest.
5. Diff manifests on every refresh. Any changed tool description, schema, endpoint, auth requirement, or declared write capability returns to NEEDS_REVIEW.
6. Require independent security review, scope mapping, explicit per-tool approval, and sandbox conformance before a connector can be enabled.
7. Only then consider write-enabled registration and gateway routing. Keep the default state disabled and fail closed.
8. Preserve attribution and Apache-2.0 notices if code is reused; prefer a narrow adapter over copying upstream internals.

## Key risks to resolve before integration

- Identity and permission mapping between CK-NEXUS users/agents and the external IdP.
- Whether upstream authentication and token exchange can preserve CK-NEXUS actor/delegation identity.
- Tool metadata poisoning and manifest drift.
- Egress URL allowlisting, DNS rebinding, SSRF, redirects, and private-address blocking.
- Credential storage, per-user token isolation, and log redaction.
- Rate limits, upstream outage behavior, and audit correlation IDs.
- Resource use and operational burden of Keycloak + MongoDB + gateway services.
- License and dependency review at a pinned upstream commit.

## Research sources

- Repository README: https://github.com/agentic-community/mcp-gateway-registry
- Feature overview: https://github.com/agentic-community/mcp-gateway-registry/blob/main/docs/FEATURES.md
- Architecture diagrams: https://github.com/agentic-community/mcp-gateway-registry/blob/main/docs/architecture-diagrams.md
- Gateway design: https://github.com/agentic-community/mcp-gateway-registry/blob/main/docs/gateway.md
- API reference: https://github.com/agentic-community/mcp-gateway-registry/blob/main/docs/api-reference.md
- Fine-grained scopes: https://github.com/agentic-community/mcp-gateway-registry/blob/main/docs/scopes.md
- Installation: https://github.com/agentic-community/mcp-gateway-registry/blob/main/docs/installation.md
- Security guidelines: https://github.com/agentic-community/mcp-gateway-registry/blob/main/docs/SECURITY_GUIDELINES.md

No source code from the upstream project has been copied. No dependency, service, or external registry has been installed or enabled.
