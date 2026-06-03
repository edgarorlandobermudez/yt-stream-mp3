# Agent A/B Testing Protocol

> **Version:** 1.0  
> **Status:** Active  
> **Scope:** Orchestrator routing layer — enables controlled experiments comparing agent versions.

---

## Purpose

When upgrading an agent spec (e.g., improved prompts, new handoff fields, restructured execution steps), this protocol lets you run the old and new versions side-by-side, measure which performs better, and auto-promote the winner — without risking full traffic on an unproven change.

---

## Experiment Definition

Each experiment is declared in `memory/metrics/ab-tests/experiments.yaml`:

```yaml
experiments:
  - id: exp-001
    agent: infrastructure-agent
    description: "Test upgraded Terraform patterns vs current"
    variant_a:
      spec: ".github/agents/infrastructure-agent.agent.md"      # current (control)
      skill: ".github/skills/infrastructure-agent/SKILL.md"
    variant_b:
      spec: ".github/agents/infrastructure-agent-v2.agent.md"   # candidate
      skill: ".github/skills/infrastructure-agent-v2/SKILL.md"
    traffic_split: 80/20    # 80% A, 20% B
    metrics:
      - confidence_score    # from @result
      - qa_pass_rate        # from qa-validator
      - chain_completion    # did downstream agents succeed?
      - user_satisfaction   # from feedback if available
    primary_metric: qa_pass_rate
    min_samples: 20         # minimum invocations before deciding
    auto_promote: true      # auto-replace A with B if B wins
    started: "2026-05-01"
    status: running         # draft | running | concluded | aborted
```

---

## Traffic Routing

The orchestrator decides which variant to invoke **deterministically** using the task ID:

```
variant = (hash(task_id) % 100) < split_a_pct ? "A" : "B"
```

- `split_a_pct` = 80 means values 0–79 → A, 80–99 → B.
- Deterministic hashing ensures the same `task_id` always gets the same variant (important for retries).
- The orchestrator checks `experiments.yaml` in **Step 1 (routing)** before loading the agent spec.
- If no active experiment exists for the routed agent, use the default spec (equivalent to 100% A).

---

## Metrics Collection

After each invocation, the orchestrator appends a record to `memory/metrics/ab-tests/exp-{id}.yaml`:

```yaml
invocations:
  - task_id: exec-20260501-042
    variant: B
    timestamp: "2026-05-01T14:32:00Z"
    confidence_score: 88
    qa_pass_rate: 100        # 100 = pass, 80 = pass-with-warnings, 40 = fail
    chain_completion: true   # downstream agents succeeded
    user_satisfaction: null   # not captured
    error: null
```

The variant label **must** appear in the execution trace so post-hoc analysis can attribute outcomes.

---

## Statistical Significance

A simple, conservative decision rule (no external stats libraries required):

1. Both variants must have ≥ `min_samples` invocations.
2. Compute the mean of `primary_metric` for each variant.
3. **B wins if:** `mean_B > mean_A * 1.10` (B beats A by more than 10% on the primary metric).
4. **A wins if:** after `min_samples * 3` total invocations, B has not won.
5. If neither condition is met, the experiment continues collecting data.

---

## Auto-Promotion

When `auto_promote: true` and B wins:

1. Copy B's spec to A's path (overwrite the control).
2. Copy B's SKILL.md to A's SKILL.md path.
3. Archive A's original files to `memory/metrics/ab-tests/archive/exp-{id}/`.
4. Set experiment `status: concluded` with `winner: B` and `concluded_at` timestamp.
5. Run `make refresh-super-orchestrator-inventory` to update routing references.

When `auto_promote: false`, the experiment concludes with a recommendation but requires manual promotion.

---

## Guardrails

| Condition | Action |
|---|---|
| B failure rate > 2× A failure rate | Auto-abort experiment, revert to 100% A |
| B confidence_score avg < 50 after 5 samples | Auto-abort early |
| Experiment running > 30 days without conclusion | Flag for manual review |
| Agent spec deleted or renamed during experiment | Abort experiment, log error |

On abort: set `status: aborted`, `reason: "<guardrail triggered>"`, restore 100% A traffic immediately.

---

## Integration with Orchestrator Workflow

| Workflow Step | A/B Testing Action |
|---|---|
| Step 1 — Routing | Check `experiments.yaml` for active experiments on the target agent |
| Step 1 — Spec Load | Load variant A or B spec based on traffic hash |
| Step 3 — Post-execution | Log invocation metrics to `exp-{id}.yaml` |
| Step 4 — Chain end | Evaluate significance rules; promote or abort if thresholds met |

---

## Anti-Patterns

- ❌ Running multiple experiments on the same agent simultaneously — results become unattributable.
- ❌ Changing the variant B spec mid-experiment — invalidates collected samples.
- ❌ Setting `min_samples` below 10 — insufficient data for any meaningful comparison.
- ❌ Using A/B testing for breaking handoff schema changes — downstream agents will fail on the new schema.
- ❌ Manually overriding traffic split without updating `experiments.yaml` — creates split-brain routing.
