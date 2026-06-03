# Super Orchestrator — Security

## Security Baseline

The super-orchestrator enforces the following security controls in every execution:

### Mandatory Policy Gates

Before any `@invoke`, validate:

1. `domains/security/enterprise-policies/security-policy.md` — applies to all agents.
2. `domains/security/enterprise-policies/naming-conventions.md` — applies to infrastructure and delivery agents.
3. `domains/security/enterprise-policies/tagging-policy.md` — applies to cloud and infrastructure agents.
4. `domains/security/enterprise-policies/terraform-policy.md` — applies when `infrastructure-agent` is invoked.
5. `domains/security/enterprise-policies/delivery-controls-policy.md` — applies when `devops-agent` is invoked.

### Mandatory Security Agent Invocation

`devsecops-agent` MUST be invoked (as validate phase) whenever:

- `infrastructure-agent` produces Terraform or Kubernetes artifacts.
- `devops-agent` produces pipeline or container artifacts.
- `data-agent` handles PII or sensitive data streams.
- `ai-agent` deploys a model endpoint or LLM integration.

Skipping `devsecops-agent` requires a documented exception in:
`domains/security/enterprise-policies/policy-exception-template.md`

### Secret Handling

- Never include secrets, tokens, or credentials in `@invoke` task packets.
- Always reference secrets via `<secret-ref>` or vault path in `handoff_data`.
- `devsecops-agent` must scan all produced artifacts for secret leakage.

### Destructive Action Gate

If any `@invoke` would trigger a destructive action (delete, purge, force-replace):
- Require explicit human approval before executing.
- Log the approval reference in `handoff_data.approval_ref`.

### Circular Invocation Guard

The orchestrator must track the invocation chain and reject any cycle:
- Permitted: A → B → C
- Forbidden: A → B → A (circular)

### Audit Trail

Every orchestration session must produce an audit entry with:
- `task_id`
- `agents_invoked` list
- `artifacts_produced` list
- `compliance_status` per agent
- `open_risks` list

## Inherited Baseline

See `agents/shared/security-baseline.md` for the shared cross-agent security rules.
