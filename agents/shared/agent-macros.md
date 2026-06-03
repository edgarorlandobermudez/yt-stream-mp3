# Agent Macro System

> **Version:** 1.0 · **Status:** Active · **Owner:** super-orchestrator
> Predefined composite agent chains that expand into standard execution plans.

---

## 1. Macro Definition Format

Macros are declared in YAML with a fixed schema. Each macro defines a reusable chain pattern.

```yaml
macros:
  full-infra-stack:
    description: "Complete infrastructure from design to security validation"
    chain: [cloud-agent, infrastructure-agent, devops-agent, devsecops-agent]
    gates: [qa-validator, documentation-agent]
    triggers: ["deploy infrastructure", "create platform", "new environment"]

  full-delivery:
    description: "End-to-end delivery pipeline"
    chain: [devops-agent, devsecops-agent]
    gates: [qa-validator]
    triggers: ["CI/CD pipeline", "deployment pipeline", "release pipeline"]

  security-audit:
    description: "Comprehensive security review"
    chain: [devsecops-agent, compliance-reporter-agent]
    gates: [qa-validator]
    triggers: ["security audit", "compliance check", "penetration test prep"]

  data-platform:
    description: "Full data platform setup"
    chain: [cloud-agent, infrastructure-agent, data-agent, dba-agent]
    gates: [devsecops-agent, qa-validator, documentation-agent]
    triggers: ["data platform", "data warehouse", "analytics platform"]

  cost-review:
    description: "Complete cost analysis with forecast"
    chain: [cost-agent, cost-forecast-agent]
    gates: []
    triggers: ["cost review", "spending analysis", "budget check"]

  incident-response:
    description: "Full incident handling workflow"
    chain: [incident-response-agent, sre-agent, observability-engineer]
    gates: [documentation-agent]
    triggers: ["P0", "P1", "outage", "service down"]

  full-app-stack:
    description: "Frontend + Backend + Infrastructure"
    parallel_phase:
      - [frontend-engineer-agent, backend-engineer-agent]
    sequential_phase:
      - [infrastructure-agent, devops-agent, devsecops-agent]
    gates: [test-engineer-agent, qa-validator, documentation-agent]
    triggers: ["full application", "new app", "new service end-to-end"]
```

---

## 2. Macro Resolution

The orchestrator detects macros during the routing step (workflow.md Step 1):

1. **Extract intent** from the normalized request.
2. **Match triggers** — compare intent against each macro's `triggers` list using keyword overlap (similarity ≥ 0.80).
3. **Rank matches** — if multiple macros match, rank by trigger specificity (longer trigger phrases score higher).
4. **Confirm selection** — the highest-ranked macro is selected. Log the match in telemetry.

```
request: "Set up a new data warehouse on Azure with proper security"
matched_triggers: ["data warehouse", "data platform"]
selected_macro: data-platform (score: 0.92)
```

If no macro matches, the orchestrator falls back to standard single-agent or manual chain routing.

---

## 3. Macro Execution

Once a macro is selected, it expands into a standard execution plan:

1. **Expand chain** — each agent in `chain` becomes a sequential step in the execution plan.
2. **Expand parallel phases** — agents listed together in `parallel_phase` execute concurrently; results merge before the next phase.
3. **Append gates** — gate agents run after the chain completes. All gates must pass for the chain to succeed.
4. **Apply handoff protocol** — each agent receives `handoff_data` from its predecessor, exactly as in standard orchestration (AIP v1).
5. **Follow all policies** — macro execution does not bypass enterprise policies or security checks.

```yaml
# Expanded plan for data-platform macro
execution_plan:
  - step: 1
    agent: cloud-agent
    receives_from: orchestrator
  - step: 2
    agent: infrastructure-agent
    receives_from: cloud-agent
  - step: 3
    agent: data-agent
    receives_from: infrastructure-agent
  - step: 4
    agent: dba-agent
    receives_from: data-agent
  - gate: devsecops-agent
  - gate: qa-validator
  - gate: documentation-agent
```

---

## 4. Macro Override

Users can modify any macro at invocation time:

| Override | Syntax | Example |
|----------|--------|---------|
| **Add agent** | `+agent-name` after chain | `macro: full-infra-stack +observability-engineer` |
| **Remove agent** | `-agent-name` | `macro: full-infra-stack -devops-agent` |
| **Insert at position** | `+agent-name@N` | `macro: data-platform +cost-agent@3` |
| **Replace agent** | `~old=new` | `macro: full-delivery ~devops-agent=gitops-agent` |
| **Skip gates** | `--skip-gates` | For development only; blocked in production chains |

Overrides are applied after macro expansion, before execution begins.

---

## 5. Custom Macro Creation

Teams can define project-specific macros in `memory/macros/custom.yaml`:

```yaml
custom_macros:
  team-onboarding:
    description: "New team member platform setup"
    chain: [infrastructure-agent, devops-agent]
    gates: [documentation-agent]
    triggers: ["onboard team", "new team setup"]
    owner: platform-team
    created_at: "2026-05-01T10:00:00Z"
```

Custom macros are loaded after built-in macros. If a custom macro has the same name as a built-in, the custom version takes precedence (with a warning logged).

---

## 6. Macro Validation

Before a macro executes, the orchestrator validates:

- [ ] All agents in `chain` exist in `agents/catalog/agents.yaml`.
- [ ] All gate agents exist and support the `qa-gate` interface.
- [ ] No circular dependencies in the chain.
- [ ] Handoff schemas are compatible between consecutive agents (`agents/shared/handoff-schemas.md`).

Validation failures abort the macro with `status: blocked` and a diagnostic message.

---

## 7. Anti-Patterns

- ❌ **Never hardcode `handoff_data` in macros** — handoff is dynamic, generated at runtime by each agent.
- ❌ **Never skip gates defined in a macro** — gates are mandatory unless `--skip-gates` is explicitly set in non-production.
- ❌ **Never create macros that duplicate existing single-agent capabilities** — macros are for multi-agent chains only.
- ❌ **Never bypass policy enforcement via macros** — enterprise policies apply to every agent in the chain.
- ❌ **Never define macros with unnamed agents** — every agent must resolve to a catalog entry.
