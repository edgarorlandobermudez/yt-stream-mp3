# Token Cost Tracker Protocol

> **Version:** 1.0 · **Status:** Active · **Owner:** super-orchestrator
> Tracks token consumption and cost per agent invocation and chain execution.

---

## 1. Cost Model

Approximate USD per 1M tokens (2026 pricing). Update quarterly.

```yaml
token_costs:
  claude-sonnet:  { input: 3.00,  output: 15.00 }
  claude-opus:    { input: 15.00, output: 75.00 }
  claude-haiku:   { input: 0.25,  output: 1.25  }
  gpt-4o:         { input: 2.50,  output: 10.00 }
  gpt-4o-mini:    { input: 0.15,  output: 0.60  }
  gemini-pro:     { input: 1.25,  output: 5.00  }
```

### Cost Formula

```
cost_usd = (input_tokens / 1_000_000 × input_rate) + (output_tokens / 1_000_000 × output_rate)
```

---

## 2. Tracking Schema

Every chain execution is logged to `memory/metrics/cost-per-chain.yaml`:

```yaml
chains:
  - task_id: exec-20260501-001
    timestamp: "2026-05-01T19:30:00Z"
    model: claude-sonnet
    chain_pattern: full-infra-stack
    total_tokens: { input: 45000, output: 12000 }
    total_cost_usd: 0.315
    duration_seconds: 38.4
    steps:
      - agent: prompt-architect-agent
        tokens: { input: 3000, output: 1500 }
        cost_usd: 0.032
        duration_seconds: 4.2
        cache_hit: false
      - agent: cloud-agent
        tokens: { input: 15000, output: 5000 }
        cost_usd: 0.120
        duration_seconds: 12.5
        cache_hit: false
      - agent: infrastructure-agent
        tokens: { input: 18000, output: 3500 }
        cost_usd: 0.107
        duration_seconds: 14.1
        cache_hit: false
      - agent: devsecops-agent
        tokens: { input: 9000, output: 2000 }
        cost_usd: 0.057
        duration_seconds: 7.6
        cache_hit: false
```

Each step records the agent name, token counts, computed cost, wall-clock duration, and whether the result was served from cache.

---

## 3. Integration with Orchestration Workflow

### After Each Agent (Step 3 — Execution)

```yaml
post_agent_hook:
  - Capture token usage from model response metadata.
  - Compute cost_usd using the cost model.
  - Append step entry to the in-flight chain record.
  - Check budget thresholds (see §4).
```

### After Chain Completion (Step 4 — Synthesis)

```yaml
post_chain_hook:
  - Aggregate total_tokens and total_cost_usd across all steps.
  - Write completed chain record to memory/metrics/cost-per-chain.yaml.
  - Emit telemetry metrics (see §6).
  - If monthly report day, trigger summary generation (see §5).
```

---

## 4. Budget Alerts

Define budget thresholds in `memory/config/budget.yaml`:

```yaml
budget:
  daily_limit_usd: 50.00
  monthly_limit_usd: 500.00
  alert_threshold_pct: 80
  block_threshold_pct: 100
```

| Condition | Action |
|-----------|--------|
| Daily spend ≥ 80% of `daily_limit_usd` | Log warning, emit `cost.budget.warning` metric |
| Daily spend ≥ 100% of `daily_limit_usd` | Block new chain executions, emit `cost.budget.blocked` |
| Monthly spend ≥ 80% of `monthly_limit_usd` | Log warning, notify in chain summary |
| Monthly spend ≥ 100% of `monthly_limit_usd` | Block new chain executions until next billing cycle |

Budget checks run at Step 0 (before routing) and after each agent step. A blocked chain returns `status: blocked` with `reason: budget_exceeded`.

---

## 5. Cost Optimization Rules

| Rule | Description |
|------|-------------|
| **Model tiering** | Use `claude-haiku` or `gpt-4o-mini` for routing classification (Step 1) and simple lookups. Reserve `claude-sonnet`/`gpt-4o` for complex generation. Use `claude-opus` only when explicitly requested. |
| **Cache first** | Check semantic cache (see `semantic-cache.md`) before invoking any agent. Cache hits cost zero tokens. |
| **Batch similar requests** | If multiple requests map to the same macro or agent, batch context into a single invocation. |
| **Trim context** | Only pass relevant `handoff_data` fields to each agent — do not forward the entire chain history. |
| **Early termination** | If a gate agent fails, stop the chain immediately — do not execute remaining agents. |

---

## 6. Telemetry Metrics

| Metric | Type | Labels |
|--------|------|--------|
| `cost.tokens.input` | counter | `agent`, `model` |
| `cost.tokens.output` | counter | `agent`, `model` |
| `cost.usd.total` | counter | `agent`, `model`, `chain_pattern` |
| `cost.chain.duration_seconds` | histogram | `chain_pattern` |
| `cost.budget.warning` | counter | `scope={daily,monthly}` |
| `cost.budget.blocked` | counter | `scope={daily,monthly}` |
| `cost.cache_savings_usd` | counter | `layer={L1,L2,L3}` |

---

## 7. Monthly Reporting

On the first day of each month, generate `memory/metrics/cost-summary-YYYY-MM.md`:

```markdown
# Cost Summary — 2026-05

| Metric | Value |
|--------|-------|
| Total chains executed | 342 |
| Total tokens (input) | 12,450,000 |
| Total tokens (output) | 3,180,000 |
| Total cost (USD) | $84.97 |
| Average cost per chain | $0.248 |
| Cache hit rate | 34.2% |
| Estimated cache savings | $43.80 |

## Top 5 Agents by Cost
| Agent | Invocations | Cost (USD) |
|-------|-------------|------------|
| cloud-agent | 89 | $22.40 |
| infrastructure-agent | 76 | $18.10 |
| devsecops-agent | 112 | $14.30 |
| backend-engineer-agent | 45 | $12.80 |
| documentation-agent | 98 | $8.20 |

## Top 3 Chains by Cost
| Chain Pattern | Runs | Total Cost |
|---------------|------|------------|
| full-infra-stack | 34 | $28.50 |
| full-app-stack | 18 | $19.20 |
| data-platform | 12 | $14.40 |
```

---

## 8. Anti-Patterns

- ❌ **Never invoke `claude-opus` for routing or classification** — use haiku or mini models.
- ❌ **Never skip cost logging** — every agent invocation must record token usage, even if zero.
- ❌ **Never ignore budget blocks** — a blocked chain must not be retried without budget adjustment.
- ❌ **Never store cost data with PII** — task_id and agent names only, no user identifiers.
- ❌ **Never estimate tokens when actual counts are available** — always use model response metadata.
