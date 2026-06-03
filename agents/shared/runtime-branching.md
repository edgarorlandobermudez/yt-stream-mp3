# Runtime Branching

> **Purpose:** Dynamically modify the execution plan based on agent outputs at runtime.
> The plan built in Step 2 is an initial estimate — it MUST adapt when agents return
> unexpected conditions, flags, or requirements.
> **Who uses this:** `agents/orchestrator.md` — evaluated after EVERY `@result`, before invoking the next agent.
> **Problem solved:** Static plans fail when early agents discover requirements not visible at planning time.

---

## Why Static Plans Fail

A static plan built from the user request alone cannot anticipate:
- cloud-agent returning `compliance_required: true` → needs devsecops-agent added
- infrastructure-agent returning `ha_required: true` → needs sre-agent added
- api-designer returning `breaking_change: true` → needs contract-testing-agent added
- devsecops-agent returning `critical_findings > 0` → needs infra fix loop before qa-validator

Runtime branching closes this gap.

---

## Branch Evaluation Loop

After every `@result`, BEFORE invoking the next agent:

```
@result received from <agent>
→ Extract branch_signals from @result
→ Evaluate BRANCH_RULES against branch_signals
→ For each rule that matches:
    ACTION: add_agent | remove_agent | insert_before | reorder | escalate
→ Update remaining_plan
→ Log branch decision in memory/state.json#execution.branches
→ Continue with updated plan
```

---

## Branch Rules (Trigger → Action)

### Security & Compliance Branches

| Trigger | Condition | Branch Action |
|---|---|---|
| `compliance_required: true` | Any agent returns this | INSERT `devsecops-agent` (phase: compliance) before `qa-validator` |
| `critical_findings > 0` | devsecops-agent result | INSERT `<origin-agent>` (phase: fix) + re-INSERT `devsecops-agent` (phase: re-validate) |
| `pii_data_detected: true` | Any agent returns this | INSERT `devsecops-agent` (phase: pii-scan) + ADD constraint "GDPR: required" |
| `secrets_detected: true` | Any agent returns this | STOP chain immediately → escalation Level 0 |
| `blast_radius: high` AND `environment: prod` | Any agent | INSERT `architecture-reviewer` before next agent |

### Reliability Branches

| Trigger | Condition | Branch Action |
|---|---|---|
| `ha_required: true` | cloud-agent or infra-agent | INSERT `sre-agent` (phase: slo-definition) after devops-agent |
| `rps_estimate > 10000` | api-designer or cloud-agent | INSERT `performance-engineer` (phase: load-test-plan) after test-engineer |
| `slo_defined: false` | sre-agent result | INSERT `sre-agent` (phase: slo-definition) and retry |
| `dr_required: true` | Any agent | INSERT `sre-agent` (phase: dr-runbook) before documentation-agent |

### Data & Schema Branches

| Trigger | Condition | Branch Action |
|---|---|---|
| `schema_changes: true` | backend-engineer or dba-agent | INSERT `database-migrations` before test-engineer |
| `breaking_change: true` | api-designer result | INSERT `contract-testing-agent` after test-engineer |
| `data_pipeline_required: true` | Any agent | INSERT `data-agent` in parallel with backend-engineer |

### Quality Branches

| Trigger | Condition | Branch Action |
|---|---|---|
| `test_coverage < 60` | test-engineer result | INSERT `test-engineer` (phase: coverage-improvement) before qa-validator |
| `accessibility_required: true` | frontend-engineer result | INSERT `accessibility-agent` after frontend-engineer |
| `i18n_required: true` | frontend-engineer result | INSERT `i18n-agent` after frontend-engineer |
| `qa_status: fail` (2nd time) | qa-validator result | INSERT `architecture-reviewer` before re-invoking origin agents |

### Cost & Infrastructure Branches

| Trigger | Condition | Branch Action |
|---|---|---|
| `estimated_cost > budget` | cloud-agent or infra result | INSERT `cost-agent` (phase: rightsizing) before documentation-agent |
| `multi_cloud: true` | cloud-agent result | REPLACE `infrastructure-agent` WITH `terraform-multicloud-iac-factory` |
| `k8s_required: true` | cloud-agent result | INSERT `infrastructure-agent` (phase: helm-charts) after IaC phase |

---

## Plan Mutation Operations

| Operation | Description | Syntax |
|---|---|---|
| `INSERT after <agent>` | Add agent immediately after position | `plan.insert_after("cloud-agent", new_agent)` |
| `INSERT before <agent>` | Add agent immediately before position | `plan.insert_before("qa-validator", new_agent)` |
| `REPLACE <agent> WITH <new>` | Swap one agent for a more capable one | `plan.replace("infrastructure-agent", "terraform-multicloud-iac-factory")` |
| `ADD PARALLEL <agent>` | Run agent in parallel with current step | `plan.add_parallel(current_step, new_agent)` |
| `REMOVE <agent>` | Remove agent from remaining plan | `plan.remove("cost-agent")` |
| `REORDER <A> before <B>` | Change execution order | `plan.reorder("sre-agent", before="documentation-agent")` |
| `STOP` | Halt chain (Level 0 escalation) | immediate |

---

## Branch Decision Logging

Every branch decision MUST be logged in `memory/state.json`:

```yaml
execution:
  branches:
    - step: 3
      trigger_agent: cloud-agent
      trigger_signal: "compliance_required: true"
      action: "INSERT devsecops-agent (phase: compliance) before qa-validator"
      original_plan: [infra-agent, devops-agent, devsecops-agent, qa-validator, doc-agent]
      updated_plan:  [infra-agent, devops-agent, devsecops-agent, devsecops-agent:compliance, qa-validator, doc-agent]
      rationale: "Cloud-agent detected SOC2 compliance requirement — compliance scan mandatory"
```

---

## Idempotency of Branch Actions

Same trigger should not add the same agent twice:

```
BEFORE applying a branch action:
  IF target_agent already IN remaining_plan → SKIP (do not duplicate)
  IF target_agent already IN completed_steps → SKIP (already done)
  ELSE → apply branch action
```

---

## Branch Limits

| Limit | Value | Reason |
|---|---|---|
| Max branches per execution | 5 | Prevent infinite plan growth |
| Max total agents in chain | 10 | Context window budget |
| Max parallel groups | 2 | Merge complexity |
| No circular branches | FORBIDDEN | Agent A adds agent B which adds agent A |

---

## Anti-Patterns

- ❌ Ignoring branch signals from `@result` — always scan for them after every agent
- ❌ Branching when the same effect is already in the plan — check idempotency first
- ❌ Branching into a circular dependency — validate graph before applying
- ❌ Not logging branch decisions — orchestrator must be able to explain every plan change
- ❌ Branching more than 5 times — if >5 branches needed, the original plan was badly scoped (re-plan)

---

## Protocol Reference

- Handoff field extraction: `agents/shared/handoff-validation.md`
- Escalation triggers: `agents/shared/escalation-protocol.md`
- Chain patterns: `agents/shared/chain-patterns.md`
- Parallel merge rules: `agents/orchestrator.md` § Parallel Agent Result Merge
