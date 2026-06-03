# Super Orchestrator — Source Reference

## Authoritative Sources

This bundle consolidates behavior from multiple authoritative sources:

### Primary Sources

- `internal-agents/orchestrator.agent.md` — original routing brain and responsibilities
- `domains/control-plane/orchestrator/orchestrator.md` — execution rules and operating model
- `domains/control-plane/orchestrator/routing-rules.md` — task-to-agent routing logic
- `domains/control-plane/orchestrator/execution-policy.md` — validation gates and stop conditions

### Protocol Sources

- `domains/knowledge/docs/standards/agent-invocation-protocol.md` — AIP v1 specification
- `agents/catalog/agents.yaml` — canonical agent registry with invoke targets

### Policy Sources

- `domains/security/enterprise-policies/` — all mandatory enterprise policies

### Memory Sources

- `memories/repo/super-orchestrator-routing-rules.md` — persisted routing decisions
- `memories/repo/skill-registry.md` — persisted skill discoveries
- `domains/knowledge/docs/agents-ref/super-orchestrator-inventory.md` — agent inventory

## Migration Status

| Source | Status |
|---|---|
| `internal-agents/orchestrator.agent.md` | Active (legacy authoritative) |
| `domains/control-plane/orchestrator/` | Active (control-plane) |
| `agents/orchestration/super-orchestrator/` | Active (canonical bundle, AIP v1) |

This bundle (`agents/orchestration/super-orchestrator/`) is the preferred entry point for runtimes that support `bundle-v1` contracts.

Runtimes that only support single-file agents should continue to use `internal-agents/orchestrator.agent.md`.
