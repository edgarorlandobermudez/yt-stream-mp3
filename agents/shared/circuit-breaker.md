# Circuit Breaker Protocol

> **Version:** 1.0 | **Consumer:** Super Orchestrator workflow.md

## Purpose
Prevent cascading failures by auto-disabling agents that fail repeatedly.

## States

```
CLOSED (normal) ──failure──→ HALF-OPEN ──failure──→ OPEN (disabled)
      ↑                          │
      └────── success ───────────┘
```

### State Definitions

| State | Behavior | Transition |
|-------|----------|------------|
| CLOSED | Normal routing, failures counted | failure_count >= 3 within 10 min → HALF-OPEN |
| HALF-OPEN | Route 1 request as probe | success → CLOSED (reset counter) / failure → OPEN |
| OPEN | Route to fallback-agent or next-best match | After cooldown_period → HALF-OPEN |

## Configuration Schema

```yaml
circuit_breaker:
  default:
    failure_threshold: 3          # consecutive failures before HALF-OPEN
    failure_window_minutes: 10    # time window for counting failures
    cooldown_minutes: 5           # time in OPEN before probing
    probe_request: "health-check" # lightweight request for probe
  
  per_agent_overrides:
    devsecops-agent:
      failure_threshold: 5        # more tolerant (security scans can be flaky)
    infrastructure-agent:
      cooldown_minutes: 10        # longer cooldown (IaC changes are expensive)
```

## State Storage

State is persisted in `memory/metrics/circuit-breaker-state.yaml`:

```yaml
agents:
  cloud-agent:
    state: CLOSED
    failure_count: 0
    last_failure: null
    opened_at: null
  infrastructure-agent:
    state: OPEN
    failure_count: 3
    last_failure: "2026-05-01T19:00:00Z"
    opened_at: "2026-05-01T19:05:00Z"
    fallback: generic-fallback-agent
```

## Orchestrator Integration

### Before invoking any agent:
```
1. Read circuit-breaker-state.yaml for target agent
2. IF state == OPEN:
   a. Check if cooldown_period has elapsed
   b. If yes → transition to HALF-OPEN, proceed with probe
   c. If no → route to fallback agent, log DLQ entry
3. IF state == HALF-OPEN:
   a. Send request normally
   b. On success → CLOSED, reset failure_count
   c. On failure → OPEN, reset cooldown timer
4. IF state == CLOSED:
   a. Send request normally
   b. On failure → increment failure_count
   c. If failure_count >= threshold → HALF-OPEN
```

### After agent response:
```
IF status in [failed, blocked] AND reason != "user_error":
  increment failure_count for agent
  IF failure_count >= failure_threshold:
    transition to HALF-OPEN
    log: "⚡ Circuit breaker HALF-OPEN for {agent}: {failure_count} consecutive failures"

IF status in [success, partial]:
  IF state == HALF-OPEN:
    transition to CLOSED
    log: "✅ Circuit breaker CLOSED for {agent}: probe succeeded"
  reset failure_count to 0
```

## Fallback Routing

When circuit is OPEN, route to:
1. `generic-fallback-agent` (Tier 5) — always available
2. Next-best agent from intelligent-routing.md scoring (exclude OPEN agents)
3. If no alternative → `status: blocked`, `blocked_reason: "All capable agents circuit-broken"`

## Dashboard Metrics (for telemetry)

| Metric | Type | Labels |
|--------|------|--------|
| `agent_circuit_state` | gauge | agent_name, state |
| `agent_circuit_trips` | counter | agent_name |
| `agent_circuit_fallbacks` | counter | agent_name, fallback_agent |

## Anti-Patterns
- ❌ Never reset circuit state manually without investigating root cause
- ❌ Never set failure_threshold < 2 (single flaky response shouldn't trip)
- ❌ Never circuit-break prompt-architect-agent (critical path, no fallback)
- ❌ Never circuit-break ALL agents simultaneously (deadlock)
