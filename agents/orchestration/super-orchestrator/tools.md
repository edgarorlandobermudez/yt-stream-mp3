# Super Orchestrator — Tools

## Runtime Tools Available

The super-orchestrator uses these tools during an orchestration session:

### Catalog & Discovery

| Tool | Usage |
|---|---|
| Read `agents/catalog/agents.yaml` | Discover available agents and their skills |
| Read `.atl/skill-registry.tsv` | Grep for specific skill coverage |
| Read `.atl/superpowers-registry.tsv` | Discover advanced capabilities |
| Read `domains/control-plane/orchestrator/routing-rules.md` | Match task to agent |

### Agent Loading

| Tool | Usage |
|---|---|
| Read `<source_path>` | Load legacy single-file agent instructions |
| Read `<bundled_path>/agent.md` + `workflow.md` | Load bundled agent contract |
| Read `agents/shared/conventions.md` | Apply shared conventions |
| Read `agents/shared/security-baseline.md` | Apply security baseline to every invocation |

### Policy Enforcement

| Tool | Usage |
|---|---|
| Read `domains/security/enterprise-policies/naming-conventions.md` | Naming gate |
| Read `domains/security/enterprise-policies/tagging-policy.md` | Tagging gate |
| Read `domains/security/enterprise-policies/terraform-policy.md` | IaC gate |
| Read `domains/security/enterprise-policies/security-policy.md` | Security gate |
| Read `domains/security/enterprise-policies/cost-policy.md` | Cost gate |
| Read `domains/security/enterprise-policies/delivery-controls-policy.md` | Delivery gate |

### Session State Management

| Tool | Usage |
|---|---|
| Accumulate `@result.handoff_data` | Propagate context between agents |
| Track `artifacts[]` | Build complete artifact list |
| Track `open_risks[]` | Aggregate risks from all agents |

### Output & Documentation

| Tool | Usage |
|---|---|
| Write `domains/knowledge/docs/agents-ref/super-orchestrator-inventory.md` | Sync inventory after changes |
| Write `agents/catalog/agents.yaml` | Register new agents |
| Generate draw.io `.drawio` file | Architecture/workflow diagrams |
| Write `domains/knowledge/diagrams/` | Store diagram artifacts |

## AIP Invocation Commands

```
@invoke <agent-name>     — Delegate a task to a specialist agent
@result <agent> → orchestrator  — Collect agent's structured output
[PARALLEL BLOCK]         — Execute multiple agents simultaneously
[PARALLEL BLOCK END]     — Merge parallel results
```
