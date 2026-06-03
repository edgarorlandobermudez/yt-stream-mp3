# Confidence Thresholds

> **Purpose:** Define per-phase and per-context confidence thresholds for agent results.
> **Who uses this:** `agents/orchestrator.md` — evaluated after every `@result`.
> **Related:** `agents/shared/escalation-protocol.md` for what to do when threshold is not met.

---

## Why Adaptive Thresholds Matter

A flat "confidence < 70 → retry" rule is wrong:
- In **discovery** phase, 55 is acceptable — the agent is still gathering information.
- In **implementation** phase, 80 is the minimum — writing wrong code is worse than writing no code.
- In **production** environments, all thresholds increase by +10.

---

## Phase Thresholds (Baseline)

| Phase | Min Confidence | Action if below |
|---|---|---|
| `discovery` | 50 | Log warning, continue — low confidence is expected during exploration |
| `design` | 65 | Retry once with enriched context (`handoff-enrichment.md` Layer 3+4) |
| `implement` | 80 | Retry once; if still below → invoke `analyzer` to diagnose; if 3rd attempt < 80 → escalate |
| `validate` | 85 | **Never skip** — low validation confidence means artifacts are questionable; retry mandatory |
| `document` | 70 | Retry once; documentation errors are recoverable |
| `fix` | 75 | Must be higher than the confidence of the broken artifact being fixed |
| `dry-run` | 60 | Lower threshold acceptable — dry-run produces no real artifacts |

---

## Environment Multiplier

When `environment: prod` → add **+10** to all minimum thresholds:

| Phase | Dev threshold | Prod threshold |
|---|---|---|
| discovery | 50 | 60 |
| design | 65 | 75 |
| implement | 80 | 90 |
| validate | 85 | 95 |
| document | 70 | 80 |

---

## Domain Adjustments

Some domains have naturally lower initial confidence due to incomplete context:

| Domain | Adjustment | Reason |
|---|---|---|
| `cloud-agent` (first in chain) | -5 | Starts without repo context |
| `devsecops-agent` | +5 required | Security checks must be high confidence |
| `qa-validator` | +5 required | QA validation must be reliable |
| `cost-agent` (exploratory) | -10 | Cost estimates have wide uncertainty bands |
| `data-science-agent` | -5 | Analytical results have inherent uncertainty |

---

## Chain Confidence Aggregation

When synthesizing a multi-agent chain result:

```
chain_confidence = weighted_average(
  agent_confidence × phase_weight
)

phase_weights:
  discovery:  0.5
  design:     0.8
  implement:  1.0
  validate:   1.2   # validation confidence counts MORE
  document:   0.6

chain_status rules:
  chain_confidence >= 80 → status: done
  chain_confidence 65–79 → status: pass-with-warnings
  chain_confidence < 65  → status: partial
  any agent confidence < 40 → status: partial (regardless of average)
```

---

## Retry Budget Per Step

| Situation | Max retries | Backoff strategy |
|---|---|---|
| confidence below phase threshold | 2 | Enrich handoff with Layer 3+4 on retry 1; Layer 5 on retry 2 |
| `status: partial` | 1 | Re-invoke with `phase: fix` + partial items |
| `status: failed` | 1 | Re-invoke with `phase: fix` + error context |
| `qa_status: fail` | 2 | Re-invoke origin agent with `broken_items` |
| Total retries per step | 3 | After 3 → DLQ + escalation check |

---

## Escalation Triggers (Confidence-Based)

Route to `escalation-protocol.md` when:

| Condition | Escalate? |
|---|---|
| confidence < 40 after 2 retries | YES — immediately |
| `validate` phase confidence < 70 after 2 retries | YES |
| `implement` phase confidence < 60 (first attempt) | YES — implementation is fundamentally uncertain |
| chain_confidence < 50 at synthesis | YES — entire chain unreliable |
| 3 consecutive DLQ items | YES |

---

## Confidence Factors (per-agent standard formula)

All agents compute confidence using this formula:

```
confidence = task_clarity(0-30) + policy_check(0-25) + output_completeness(0-30) + context_richness(0-15)
           − retry_penalty(10 × retry_count)
           − scope_uncertainty(0-10)   # added if scope unclear from task_brief

task_clarity:      30 = task_brief complete; 20 = partial; 10 = raw text only
policy_check:      25 = all policies verified; 15 = partial; 0 = skipped
output_completeness: 30 = all expected artifacts produced; 20 = some; 10 = minimal
context_richness:  15 = 5 enrichment layers present; 10 = 3 layers; 5 = 1 layer
```

---

## Anti-Patterns

- ❌ Using flat threshold 70 for all phases — causes over-retry in discovery, under-check in validation
- ❌ Ignoring environment when computing thresholds — prod demands higher confidence
- ❌ Treating `confidence: 0` as "agent didn't set it" — it means complete failure; escalate immediately
- ❌ Averaging confidence across all agents without phase weighting — validation agents count more
- ❌ Proceeding with chain_confidence < 50 without flagging to user

---

## Protocol Reference

- When threshold not met: `agents/shared/escalation-protocol.md`
- Enrichment to boost confidence: `agents/shared/handoff-enrichment.md` Layers 3-5
- Chain aggregation formula: `agents/shared/chain-patterns.md` § Chain Confidence Aggregation

---

## Confidence Decay Rule (NEW)

> **Rule:** Track the MINIMUM confidence across all agents in a chain, not the average.
> Average hides low-confidence outliers. A chain where agent 1 = 95, agent 2 = 45, agent 3 = 90
> has average = 76.6 (looks fine) but min = 45 (critical gap).

### Algorithm

```
chain_confidence = min(all agent confidence scores)  # NOT avg
if chain_confidence < 60 → synthesis.status = "partial"
if chain_confidence < 45 → STOP chain, escalate to human
if any single agent < 40 → immediate escalation (don't wait for chain end)
```

### Decay Tracking in state.json

```json
"confidence_tracking": {
  "scores": { "cloud-agent": 88, "infrastructure-agent": 72 },
  "chain_min": 72,
  "chain_avg": 80,
  "use_for_gate": "chain_min",
  "low_confidence_agents": []
}
```
