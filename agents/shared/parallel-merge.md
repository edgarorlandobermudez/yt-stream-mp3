# Parallel Agent Merge Protocol

> **Purpose:** Define how the orchestrator merges results when two or more agents
> run in parallel (`[A ∥ B]` pattern). Without merge rules, parallel execution
> creates conflicts and undefined behavior.
> **Who uses this:** Super Orchestrator Step 2 (Build Execution Plan) when pattern = parallel.

---

## When to Use Parallel Execution

| Condition | Use parallel | Use sequential |
|---|---|---|
| Agents have no shared output fields | ✅ yes | — |
| Agent A's output feeds Agent B | — | ✅ yes |
| Agents write to different file paths | ✅ yes | — |
| Both agents write to same config | — | ✅ yes |
| Time-to-complete is critical | ✅ yes | — |

---

## Merge Algorithm

After both parallel agents complete:

```
1. Collect @result from Agent A and Agent B
2. Check for field conflicts (same key, different values in handoff)
3. For each conflict → apply Conflict Resolution Rules below
4. Merge artifacts lists (union, no dedup needed — different paths)
5. Merge risks lists (union)
6. chain_confidence = min(A.confidence, B.confidence)
7. status = "success" only if BOTH are success
   if either is "partial" → merged status = "partial"
   if either is "failed"  → STOP, escalate
8. Pass merged handoff to next agent in chain
```

---

## Conflict Resolution Rules

| Conflict Type | Resolution |
|---|---|
| Same field, compatible values (e.g. region: eastus vs eastus2) | Keep A (first agent), log conflict |
| Same field, incompatible values (e.g. provider: azure vs aws) | STOP — escalate to orchestrator for decision |
| A has field, B doesn't | Use A's value |
| B has field, A doesn't | Use B's value |
| Both null | Leave null, flag as `unresolved_field` |

---

## Merge handoff Template

```yaml
# After parallel [cloud-agent ∥ cost-agent]:
merged_handoff:
  source_agents: [cloud-agent, cost-agent]
  pattern: parallel
  merge_timestamp: <ISO8601>
  conflicts_detected: 0
  conflicts_resolved: []
  unresolved_fields: []
  # merged fields from both agents:
  region: eastus           # from cloud-agent
  provider: azure          # from cloud-agent
  estimated_monthly_cost: 4200  # from cost-agent
  rightsizing_recommendations: [...]  # from cost-agent
  services: [aks, acr, keyvault]  # from cloud-agent
```

---

## Anti-Patterns

- ❌ Never run agents in parallel if either agent modifies `memory/state.json` — race condition
- ❌ Never run `qa-validator` in parallel with anything — it must be sequential after all domain agents
- ❌ Never run `documentation-agent` in parallel — it must be the absolute last step
- ❌ Don't merge by overwriting A with B blindly — always check for conflicts first
