# Chain Context Injection

> **Purpose:** Inject a standardized `chain_context` block into every agent invocation so each agent
> knows its position in the chain, the overall goal, prior decisions, and what the next agent needs.
> **Who uses this:** `agents/orchestrator.md` Step 3 — BEFORE every `@invoke`.
> **Problem solved:** Without this, each agent operates in isolation and may produce outputs that
> conflict with prior agents or don't satisfy the next agent's input requirements.

---

## The Problem

When `infrastructure-agent` is invoked at step 3 of a 6-step chain, it doesn't know:
- The overall goal: "deploy microservices platform on AKS"
- What cloud-agent decided: `region: eastus, provider: azure, services: [aks, acr, keyvault]`
- What devops-agent will need: `module_path, resource_names`
- That this is step 3/6 — context window budget is shared

Without this context, agents make locally correct but globally inconsistent decisions.

---

## chain_context Block (Inject in Every Invocation)

```yaml
chain_context:
  # Chain metadata
  task_id:         <exec-id>
  chain_position:  <N of M>          # e.g. "3 of 6"
  agent_role:      <role in chain>   # e.g. "infrastructure builder"
  
  # Overall goal (from task_brief)
  overall_goal: <one line from task_brief.raw_request>
  action_verb:  <from task_brief.action_verb>
  scope:        <from task_brief.scope>
  environment:  <from task_brief.environment>
  
  # Key decisions from prior agents (cumulative — add each step)
  prior_decisions:
    - agent: cloud-agent
      step: 1
      key_outputs: {region: eastus, provider: azure, services: [aks, acr]}
    - agent: api-designer-agent
      step: 2
      key_outputs: {api_style: REST, endpoints: [/users, /auth], auth: JWT}
  
  # What the NEXT agent in the chain needs from THIS agent
  # (orchestrator looks up next agent's required handoff fields)
  next_agent: devops-agent
  next_agent_needs:
    - module_path     # required by devops-agent
    - resource_names  # required by devops-agent
    - provider        # required by devops-agent
  
  # Constraints to respect (non-negotiable)
  active_constraints:
    - "All resources in region: eastus"
    - "No public endpoints without WAF"
    - "Tagging policy: env=dev, team=platform"
```

---

## When to Build chain_context

Build and inject at the START of every agent invocation (Step 3 of execution loop):

```
FOR each agent_B in chain:
  chain_context = {
    task_id:         execution.task_id,
    chain_position:  f"{step_index} of {total_steps}",
    agent_role:      AGENT_ROLES[agent_B],
    overall_goal:    task_brief.raw_request,
    action_verb:     task_brief.action_verb,
    scope:           task_brief.scope,
    environment:     task_brief.environment,
    prior_decisions: [extract_key_outputs(r) for r in completed_results],
    next_agent:      chain[step_index + 1] if not last else None,
    next_agent_needs: HANDOFF_CONTRACTS.get(agent_B, next_agent, []),
    active_constraints: accumulated_constraints_from_task_brief,
  }
  INJECT chain_context INTO agent_B's task_packet
```

---

## Agent Role Descriptions

| Agent | Role in chain |
|---|---|
| `cloud-agent` | Architecture decision maker — sets provider, region, service list |
| `infrastructure-agent` | Platform builder — produces IaC modules for cloud services |
| `devops-agent` | Delivery automation — wraps infrastructure in CI/CD pipelines |
| `devsecops-agent` | Security gate — validates all artifacts before delivery |
| `api-designer-agent` | Contract designer — produces OpenAPI spec consumed by builder |
| `backend-engineer` | Service implementer — produces code from API contract |
| `test-engineer` | Quality assurer — produces tests for service code |
| `qa-validator` | Final gate — validates all artifacts are production-ready |
| `documentation-agent` | Knowledge capturer — documents everything produced |
| `cost-agent` | Cost analyst — evaluates financial impact of infrastructure |
| `architecture-reviewer` | Design critic — validates architecture decisions |
| `planner` | Task decomposer — breaks request into executable micro-goals |

---

## Prior Decision Extraction Rules

When building `prior_decisions`, extract only the KEY outputs — not the full handoff:

```
From @result:
  KEEP: status, confidence, key domain-specific outputs (region, provider, module_path, etc.)
  DROP: full artifact content, verbose descriptions, intermediate steps
  
Per-agent extraction:
  cloud-agent:           [region, provider, services, resource_group, network_topology]
  infrastructure-agent:  [module_path, resource_names, cluster_name, namespace]
  api-designer-agent:    [openapi_spec_path, api_style, endpoints, auth, base_url]
  backend-engineer:      [source_path, language, framework, test_path]
  devops-agent:          [pipeline_path, registry, deploy_target]
  devsecops-agent:       [compliance_status, critical_findings, risk_level]
```

---

## Context Budget Management

For chains ≥ 5 agents, the accumulated `prior_decisions` grows large.
Apply compression at step 4+ (cross-reference `agents/shared/handoff-enrichment.md`):

```
steps 1-3: full prior_decisions (all agents, all key outputs)
steps 4+:  compressed — keep only the last 2 prior agents' full outputs
           + a "decisions_summary" field with the most critical decisions
```

---

## Invocation Template with chain_context

Add this block to the Skill Invocation Template:

```
## Task for <skill-name>

**Phase**: <phase>
**Request**: <task description>

### chain_context
task_id: <id>
chain_position: <N of M>
overall_goal: <raw_request>
prior_decisions:
  - agent: <prev_agent>
    key_outputs: {<field>: <value>}
next_agent_needs: [<field1>, <field2>]
active_constraints:
  - <constraint>

### Upstream handoff_data
<full handoff from previous agent>

### Expected outputs
- <artifact>
```

---

## Validation

After injecting `chain_context`, verify:
- [ ] `chain_position` is correctly incremented
- [ ] `prior_decisions` contains at least the IMMEDIATELY prior agent's key outputs
- [ ] `next_agent_needs` is populated from `handoff-validation.md` contracts
- [ ] `active_constraints` reflects cumulative constraints (not just current step)

---

## Anti-Patterns

- ❌ Invoking agents without `chain_context` — each agent must know its role in the chain
- ❌ Including full artifact content in `prior_decisions` — use key outputs only
- ❌ Setting `next_agent_needs: []` — always look up the handoff contract
- ❌ Skipping `chain_position` — agents use this to calibrate output detail level
- ❌ Using stale `prior_decisions` from a previous session's state.json

---

## Protocol Reference

- Handoff contracts: `agents/shared/handoff-validation.md`
- Context compression: `agents/shared/handoff-enrichment.md` § Context Compression
- Agent roles: `agents/shared/capability-matrix.md`
- Task brief: `agents/shared/request-intent.md`
