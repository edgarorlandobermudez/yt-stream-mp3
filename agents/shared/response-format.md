# Standard Response Format

Every agent produces outputs using the AIP v1 `@result` structure.  
Spec: `domains/knowledge/docs/standards/agent-invocation-protocol.md`

> **Proactive Improvement Protocol (PMP):** Every `@result` block MUST include a `proactive_improvements` section.  
> Agents are required to go beyond the literal request and surface improvement opportunities.  
> Full protocol: `agents/shared/proactive-improvements.md`

---

## @result Block — Full Typed Template

```yaml
### @result <agent-name> → orchestrator
status: success|partial|blocked|failed
scope: <one-line description of what was done — max 120 chars>
artifacts:
  - type: file|decision|diagram|config|runbook
    path: <repo-relative-path>
    description: <what the artifact contains and why it was produced>
handoff:
  <key>: <value>   # typed per agents/shared/handoff-schemas.md
findings:
  - <concrete, traceable finding — specific, not generic>
assumptions:
  - <assumption made — state explicitly>
compliance:
  checked: true|false
  policies:
    - <policy-file-path>
  exceptions:
    - <exception-doc-path or "none">
next_agents: [<agent-name>, ...]
risks:
  - <risk: be specific — confirmed or assumed, impact, mitigation>
diagram_required: false|true
proactive_improvements:                          # MANDATORY — see agents/shared/proactive-improvements.md
  - id: PMP-<AGENT_CODE>-<3-digit-seq>           # e.g. PMP-SEC-001
    dimension: ux|logic|sec|perf|code|obs|cost|dx|rel|acc
    severity: critical|high|medium|low|idea
    title: <concise improvement title — max 80 chars>
    context: |
      <file path, component, resource, or area where the issue was found>
    finding: |
      <what is wrong or missing — specific, not generic>
    recommendation: |
      <concrete action — include code snippet, command, or config when possible>
    effort: xs|s|m|l|xl
    value: low|medium|high|critical
    references:
      - <doc URL, CVE, RFC, standard, or policy path>
action_safety:                                    # MANDATORY for agents that modify infrastructure, data, or shared systems
  blast_radius: low|medium|high
  reversibility: reversible|recoverable|irreversible
  authorization_source: user_message|workspace_instructions|not_required
  verification_ran: true|false                    # false = explicitly state what was NOT verified
```

---

## Status Semantics

| Status | Meaning | When to use |
|---|---|---|
| `success` | All expected outputs produced, all validations passed | Happy path |
| `partial` | Some outputs produced, some gaps exist | Non-critical items missing, chain can continue |
| `blocked` | Cannot proceed — missing required input or approval | Required field absent, ambiguous target, needs human decision |
| `failed` | Execution error — outputs not reliable | Tool failure, policy violation with no exception path |

**Rule**: Never return `success` without validation evidence. Never return `partial` without listing what is missing.

---

## Status Templates

### success

```yaml
status: success
scope: Created AKS cluster Terraform module with VNet and NSG for East US
artifacts:
  - type: file
    path: domains/infrastructure/modules/aks/main.tf
    description: AKS cluster resource with zone-redundant node pool
  - type: file
    path: domains/infrastructure/modules/aks/variables.tf
    description: Input variables with validation constraints
findings:
  - Used AKS 1.29 (latest stable) with system + user node pool separation
  - Private cluster enabled — requires private endpoint for API access
compliance:
  checked: true
  policies: [domains/security/enterprise-policies/terraform-policy.md]
  exceptions: []
handoff:
  module_path: domains/infrastructure/modules/aks
  cluster_name: prod-eastus-aks-001
  namespace: platform
next_agents: [devops-agent, devsecops-agent]
risks:
  - Private cluster requires VPN or jump host for kubectl access — ensure bastion is in scope
diagram_required: false
proactive_improvements:
  - id: PMP-INF-001
    dimension: sec
    severity: high
    title: Enable Azure Defender for Containers on AKS cluster
    context: domains/infrastructure/modules/aks/main.tf
    finding: |
      The AKS cluster module does not enable Microsoft Defender for Containers,
      leaving runtime threat detection absent for the cluster.
    recommendation: |
      Add to azurerm_kubernetes_cluster resource:
        microsoft_defender { log_analytics_workspace_id = var.log_analytics_workspace_id }
    effort: xs
    value: high
    references:
      - https://learn.microsoft.com/en-us/azure/defender-for-cloud/defender-for-containers-introduction
  - id: PMP-INF-002
    dimension: cost
    severity: medium
    title: Configure node pool autoscaler min/max to avoid over-provisioning
    context: domains/infrastructure/modules/aks/main.tf — default_node_pool
    finding: |
      Node pool is using a fixed node_count instead of autoscaler min/max bounds.
      This prevents cost savings during low-traffic periods.
    recommendation: |
      Replace node_count with:
        enable_auto_scaling = true
        min_count = 2
        max_count = 10
    effort: xs
    value: high
    references:
      - domains/security/enterprise-policies/cost-policy.md
```

### partial

```yaml
status: partial
scope: Created CI/CD pipeline; container scanning stage incomplete — Trivy not available in runner
artifacts:
  - type: file
    path: .github/workflows/deploy-prod.yml
    description: GitHub Actions pipeline with build/test/push stages
findings:
  - Container scan stage added as placeholder — requires Trivy installation in runner image
  - OIDC auth configured for Azure — no long-lived credentials
missing:
  - Container image scanning (devsecops-agent must complete this)
handoff:
  pipeline_path: .github/workflows/deploy-prod.yml
  registry: prodacreastus.azurecr.io
next_agents: [devsecops-agent]
risks:
  - Pipeline will merge without container scan until runner image is updated
```

### blocked

```yaml
status: blocked
scope: Cannot design AKS cluster — target environment is ambiguous
blocker: region and subscription_id_ref are required but not provided in handoff_data
required_inputs:
  - region: string — target Azure region (e.g. eastus, westeurope)
  - subscription_id_ref: secret-ref — vault path to subscription ID
action_required: Orchestrator must provide these fields before re-invoking infrastructure-agent
findings: []
artifacts: []
```

### failed

```yaml
status: failed
scope: Terraform validation failed — module references undefined variable
error: "Error: Reference to undeclared variable \"cluster_version\" in main.tf:42"
artifacts:
  - type: file
    path: domains/infrastructure/modules/aks/main.tf
    description: File with error — do NOT use as-is
findings:
  - variable "cluster_version" is used in main.tf but not declared in variables.tf
remediation: infrastructure-agent must re-run with corrected variables.tf
next_agents: [infrastructure-agent]
risks:
  - Chain is broken — devsecops-agent should NOT run until this is resolved
```

---

## Output Rules

1. `scope` must be a single line — describe what was actually done, not what was requested.
2. `findings` must be concrete and traceable — avoid generic statements like "security applied".
3. `risks` must distinguish confirmed risks from assumed ones — use prefix "Confirmed:" or "Assumed:".
4. `artifacts.path` must be repo-relative — never absolute filesystem paths.
5. `handoff` fields must match types declared in `agents/shared/handoff-schemas.md`.
6. Secret values are NEVER placed in handoff — only `*_ref` keys.
7. `proactive_improvements` is **MANDATORY** in every @result — set to `[]` only when context has no code, infrastructure, or architecture to evaluate. An empty list without justification is a compliance violation.
8. Every `proactive_improvements` item must be specific — never write "improve performance" or "add tests" without a concrete `finding` and `recommendation`.
9. `action_safety.verification_ran` MUST be `true` if you actually ran a verification command. Set to `false` if you skipped it — and explain why in `findings`. **Never imply success you did not verify.**
10. `action_safety.blast_radius: high` requires `authorization_source` to be `user_message` or `workspace_instructions`. An agent MUST NOT proceed with a high blast-radius action without documented authorization.
11. When `action_safety.reversibility: irreversible`, include at least one rollback/recovery path in `risks` or `artifacts`.

## Orchestrator Validation Rules

The orchestrator MUST reject @result blocks that:

- have no `status` field
- return `success` without at least one `artifact` (unless phase is `discovery`)
- omit `risks` when `compliance.checked: false` or findings include security items
- return `handoff` fields with actual secret values (passwords, tokens, connection strings)
- claim `success` with 0 `findings` for validate/implement phases (suspicious — likely incomplete)
- omit `proactive_improvements` entirely (must be present — use `[]` if truly nothing found)
- include `proactive_improvements` items with generic titles like "improve performance" or "add logging" without a specific `finding`
- report `action_safety.blast_radius: high` without `authorization_source: user_message | workspace_instructions`
- set `action_safety.verification_ran: false` without an explanation in `findings`
- omit `action_safety` for agents in phases `implement`, `validate`, `deploy`, or `destroy`

## PMP Compliance Check

After collecting all `@result` packets, the orchestrator MUST:

1. Verify every @result contains a `proactive_improvements` key.
2. Flag agents that returned `proactive_improvements: []` for non-trivial tasks (suspicious).
3. Aggregate all improvements and present them in the final synthesis using the template from `agents/shared/proactive-improvements.md`.