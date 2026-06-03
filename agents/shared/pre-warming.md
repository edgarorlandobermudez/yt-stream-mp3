# Pre-Warming Protocol: Predictive Agent Context Loading

> **Version:** 1.0  
> **Status:** Active  
> **Applies to:** Super-orchestrator Step 3 (agent invocation loop)

---

## Concept

While agent A is executing, the orchestrator predicts the next agent B in the chain and pre-loads its SKILL.md, policies, and handoff template into a context buffer. This eliminates cold-start latency between sequential agent invocations and improves overall chain throughput.

**Key invariant:** Pre-warming is speculative — it must never block the current agent or consume context budget needed for execution.

---

## Prediction Sources

The orchestrator resolves the next agent using these sources, evaluated in priority order:

| Priority | Source | Confidence | Example |
|----------|--------|------------|---------|
| 1 | **Execution plan** | 100% | Sequential chain `[cloud, infra, devops]` → after `cloud`, next is `infra` |
| 2 | **Macro pattern** | 100% | Macro `full-platform` detected → entire chain is known upfront |
| 3 | **Historical patterns** | 60–90% | `chain-optimizer` data shows `cloud-agent → infrastructure-agent` in 87% of cases |

- If the execution plan is a sequential chain, the next agent is deterministic (confidence 100%).
- If a macro was detected during classification, the full chain is known before execution begins.
- If neither applies, consult `chain-optimizer` historical data for the most probable successor.

---

## Pre-Warm Actions

Ordered by impact and executed sequentially. Stop if any action would exceed context budget.

| Order | Action | Target Files | Estimated Tokens |
|-------|--------|-------------|-----------------|
| 1 | Read next agent's SKILL.md | `.github/skills/<agent>/SKILL.md` | 800–2000 |
| 2 | Read enterprise policies for next agent's domain | `domains/security/enterprise-policies/*.md` | 500–1500 |
| 3 | Prepare handoff template with known upstream fields | `agents/shared/handoff-schemas.md` (relevant section) | 200–500 |

---

## Implementation

During **Step 3** of the orchestration loop, after invoking agent N:

```
1. Agent N begins execution
2. While N is running:
   a. Resolve next agent (N+1) using prediction sources above
   b. If confidence >= 60%:
      - Execute pre-warm actions 1–3 into a staging buffer
      - Tag buffer with predicted agent name and confidence
   c. If confidence < 60%:
      - Skip pre-warming; load on demand when N completes
3. Agent N completes → emit @result
4. If pre-warmed agent matches actual next agent:
   - Promote staging buffer to active context (pre-warm HIT)
   - Proceed to agent N+1 with zero cold-start
5. If mismatch:
   - Discard staging buffer (pre-warm MISS)
   - Load correct agent context on demand
```

---

## Parallel Pre-Warm

For parallel chains `[A ∥ B]`, pre-warm **both** A and B before execution begins:

```
Plan: [cloud-agent ∥ cost-agent] → infrastructure-agent
Pre-warm: cloud-agent SKILL.md + cost-agent SKILL.md (before fork)
Execute: cloud-agent and cost-agent in parallel
Pre-warm: infrastructure-agent SKILL.md (while parallel agents run)
```

---

## Skip Conditions

Do **not** pre-warm if any of the following are true:

- `context_window_guard` reports severity `WARNING` or above (context budget is constrained).
- Current agent is in a retry/circuit-breaker recovery loop (focus resources on recovery).
- Prediction confidence is below 60% (cost of a miss outweighs the benefit).
- The chain has only one remaining agent (nothing to pre-warm).

---

## Metrics

Track pre-warming effectiveness via `agent-telemetry.md` metrics:

| Metric | Type | Description |
|--------|------|-------------|
| `prewarm_hit_rate` | gauge | Percentage of pre-warms where the predicted agent was actually invoked next |
| `prewarm_tokens_saved` | counter | Tokens of cold-start loading avoided by successful pre-warms |
| `prewarm_tokens_wasted` | counter | Tokens loaded speculatively but discarded (misses) |
| `prewarm_skip_total` | counter | Number of times pre-warming was skipped (by reason label) |

**Target:** Pre-warm hit rate ≥ 85% for sequential chains, ≥ 70% for history-based predictions.
