# Agent Telemetry Specification

> **Version:** 1.0  
> **Status:** Active  
> **Applies to:** Super-orchestrator Steps 3–4, all agent invocations

---

## Purpose

Standardized telemetry for agent performance monitoring, cost tracking, and quality observability. Every agent invocation emits structured metrics that feed dashboards, alerts, and the `chain-optimizer`.

---

## Metrics Collected

Per-invocation metrics emitted by the orchestrator:

```yaml
metrics:
  # ── Execution metrics ──────────────────────────────────
  - name: agent_invocation_total
    type: counter
    labels: [agent_name, phase, status]
    description: Total number of agent invocations

  - name: agent_execution_duration_seconds
    type: histogram
    labels: [agent_name, phase]
    buckets: [1, 5, 10, 30, 60, 120, 300]
    description: Wall-clock execution time per agent

  - name: agent_confidence_score
    type: histogram
    labels: [agent_name]
    buckets: [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
    description: Self-reported confidence from @result

  # ── Chain metrics ───────────────────────────────────────
  - name: chain_length
    type: histogram
    labels: [macro_name]
    buckets: [1, 2, 3, 4, 5, 6, 8, 10]
    description: Number of agents in the execution chain

  - name: chain_completion_rate
    type: gauge
    labels: [macro_name]
    description: Percentage of chains that complete without failure

  - name: chain_total_cost_usd
    type: histogram
    labels: [model]
    buckets: [0.01, 0.05, 0.10, 0.50, 1.00, 5.00]
    description: Total estimated cost of the full chain

  # ── Quality metrics ─────────────────────────────────────
  - name: qa_gate_pass_rate
    type: gauge
    labels: [agent_name]
    description: Percentage of outputs passing QA validation

  - name: circuit_breaker_state
    type: gauge
    labels: [agent_name, state]
    description: "Current circuit breaker state (0=closed, 1=open, 0.5=half-open)"

  - name: cache_hit_rate
    type: gauge
    labels: [cache_layer]
    description: "Cache effectiveness by layer (policy, skill, handoff)"

  # ── Routing metrics ─────────────────────────────────────
  - name: routing_decisions_total
    type: counter
    labels: [tier, agent_name]
    description: Routing decisions by tier (keyword, semantic, fallback)

  - name: prompt_gate_activations
    type: counter
    labels: [reason]
    description: "Prompt gate activations by reason (too_long, ambiguous, missing_context)"

  - name: dynamic_agent_creations
    type: counter
    labels: [mode]
    description: "Dynamic agent creation events (scaffold, compose, clone)"
```

---

## Storage

Metrics are persisted as newline-delimited JSON (JSONL):

- **Path:** `memory/metrics/YYYY-MM.jsonl` (one file per calendar month)
- **Rotation:** Monthly; older files remain for historical analysis
- **Size budget:** ~50 KB per month for typical usage (~500 invocations)

---

## Event Format

Each line in the JSONL file is a self-contained JSON object:

```json
{
  "timestamp": "2026-05-01T19:30:00Z",
  "metric": "agent_invocation",
  "agent": "cloud-agent",
  "phase": "design",
  "status": "success",
  "confidence": 92,
  "duration_s": 12.5,
  "tokens_in": 15000,
  "tokens_out": 5000,
  "cost_usd": 0.12,
  "task_id": "exec-001"
}
```

**Chain-level event** (emitted after full chain completes):

```json
{
  "timestamp": "2026-05-01T19:35:00Z",
  "metric": "chain_complete",
  "macro": "full-platform",
  "chain": ["cloud-agent", "infrastructure-agent", "devops-agent", "devsecops-agent"],
  "chain_length": 4,
  "total_duration_s": 85.2,
  "total_cost_usd": 0.48,
  "completion_rate": 1.0,
  "task_id": "exec-001"
}
```

---

## Grafana Dashboard Spec

Reference dashboard panels for the key metrics above:

| Panel | Type | Metric Source | Description |
|-------|------|--------------|-------------|
| Agent Invocations | Time series | `agent_invocation_total` | Invocations over time by agent and status |
| Execution Duration | Heatmap | `agent_execution_duration_seconds` | Duration distribution per agent |
| Confidence Distribution | Histogram | `agent_confidence_score` | Score spread by agent |
| Chain Cost Tracker | Bar gauge | `chain_total_cost_usd` | Cost per chain, grouped by model |
| QA Pass Rate | Stat panel | `qa_gate_pass_rate` | Current pass rate per agent |
| Circuit Breaker Status | State timeline | `circuit_breaker_state` | Visual state transitions |
| Cache Effectiveness | Gauge | `cache_hit_rate` | Hit rate by cache layer |
| Routing Breakdown | Pie chart | `routing_decisions_total` | Distribution across routing tiers |

Dashboard JSON stored at: `domains/observability/observability/grafana/dashboards/agent-telemetry.json`

---

## Alerting Rules

| Rule | Condition | Severity | Action |
|------|-----------|----------|--------|
| High failure rate | Agent failure rate > 30% in 1h window | `critical` | Page on-call; consider opening circuit breaker |
| Low confidence | Average confidence < 60 for any agent over 10 invocations | `warning` | Review agent spec and prompt quality |
| Cost overrun | Cost per chain > $5.00 | `warning` | Flag for FinOps review; check model selection |
| Cold cache | Cache hit rate < 20% over 1h | `informational` | Investigate cache invalidation patterns |

---

## Integration Points

- **Step 3 (agent invocation):** Emit `agent_invocation` event after each agent completes, including confidence, duration, tokens, and cost.
- **Step 4 (chain completion):** Emit `chain_complete` event with aggregated chain-level metrics.
- **Chain optimizer:** Reads historical JSONL files to compute optimal chain patterns.
- **Pre-warming:** Uses `cache_hit_rate` to evaluate pre-warm effectiveness.
- **Context window guard:** Feeds `tokens_in` / `tokens_out` into budget tracking.
