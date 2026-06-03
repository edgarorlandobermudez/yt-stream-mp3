# Multi-Turn State Protocol

> **Version:** 1.0  
> **Status:** Active  
> **Scope:** Persists orchestration execution state across user messages so chains can be paused, resumed, and modified.

---

## The Problem

Each user message starts a fresh context window. If a multi-step chain (e.g., cloud → infrastructure → devops → devsecops → observability → documentation) completes steps 1–2 and then pauses — because the user needs to review, the context is full, or the session times out — the orchestrator has no memory of what was done. The user says "continue" and the orchestrator starts over from step 1.

This protocol solves that by persisting execution state to `memory/state.json`.

---

## State Persistence

After each agent completes, the orchestrator writes the current plan and progress:

```yaml
session:
  task_id: exec-20260501-001
  status: paused          # idle | running | paused | done | failed | rolled-back
  canonical_request: "Deploy AKS platform with full security and observability"
  execution_plan:
    - step: 1
      agent: cloud-agent
      status: done
      confidence: 92
      handoff: { region: eastus, provider: azure, services: [aks, acr, keyvault, apim] }
    - step: 2
      agent: infrastructure-agent
      status: done
      confidence: 85
      handoff: { module_path: "domains/infrastructure/modules/aks/", cluster_name: "platform-aks-eastus" }
    - step: 3
      agent: devops-agent
      status: pending
      handoff: null
    - step: 4
      agent: devsecops-agent
      status: pending
      handoff: null
  next_step: 3
  created_at: "2026-05-01T19:00:00Z"
  updated_at: "2026-05-01T19:15:00Z"
```

**Status transitions:**

```
idle → running → paused → running → done
                       ↘ failed → rolled-back
                       ↘ expired
```

---

## Resume Triggers

The orchestrator detects resume intent from these user messages:

| Pattern | Language | Action |
|---|---|---|
| "continue", "next step", "go on" | EN | Resume from `next_step` |
| "sigue", "continúa", "siguiente paso" | ES | Resume from `next_step` |
| "resume exec-{id}" | — | Resume specific task by ID |
| "retry step {N}" | — | Re-run step N (reset its status to `pending`) |
| "start over", "empezar de nuevo" | — | Reset all steps to `pending`, set `next_step: 1` |

---

## Resume Logic

When a resume trigger is detected:

1. **Read** `memory/state.json`.
2. **Validate** status is `paused` or `running`. If `expired`, require explicit `resume exec-{id}`.
3. **Find** `next_step` — the first step with `status: pending`.
4. **Reconstruct handoff** from the last completed step's `handoff` field.
5. **Set** session `status: running` and the current step to `status: in_progress`.
6. **Invoke** the agent for `next_step` with the reconstructed handoff.
7. **On completion**, write the agent's `@result` handoff to the step, set `status: done`, advance `next_step`.
8. **DO NOT** re-run steps already marked `done` unless explicitly requested via `retry step {N}`.

---

## Plan Modification Triggers

Users can modify the execution plan mid-flight:

| Command | Action |
|---|---|
| "skip step {N}" | Set step N `status: skipped`, advance `next_step` past it |
| "add {agent} after step {N}" | Insert new step at position N+1, shift subsequent steps |
| "remove step {N}" | Remove step N from plan if `status: pending` (cannot remove `done` steps) |
| "reorder: 3, 5, 4" | Reorder pending steps (done steps are immutable) |

After any modification:

1. Update `execution_plan` in `memory/state.json`.
2. Recalculate `next_step` as the first `pending` step.
3. Validate handoff compatibility — if a skipped step was supposed to produce handoff data needed by the next step, warn the user.

---

## Session Expiry

| Rule | Value |
|---|---|
| Inactivity timeout | 30 minutes without user message |
| On expiry | Set `status: expired` |
| Recovery | User must say `resume exec-{id}` to reactivate |
| Maximum session age | 24 hours — after this, state is archived to `memory/archive/` |

Expiry prevents stale plans from silently resuming after the user's context has shifted.

---

## Concurrent Protection

- Only **one execution** per `task_id` may be active at a time.
- If `memory/state.json` already has `status: running`, a new request must either:
  - Wait for the current execution to complete or pause, OR
  - Explicitly cancel it with "cancel exec-{id}" (sets `status: failed`, `reason: "user-cancelled"`).
- Multiple `task_id`s can coexist in state (array of sessions), but each must be unique.

---

## Integration with Orchestrator Workflow

| Workflow Step | State Management Action |
|---|---|
| Step 0 — Init | Check `memory/state.json` for active/paused sessions matching the user's intent |
| Step 0 — Resume detected | Load session, reconstruct context, skip to `next_step` |
| Step 0 — New request | Create new session entry with full `execution_plan` |
| Step 3 — Post-agent | Update step status, write handoff, advance `next_step`, persist to state.json |
| Step 4 — Chain end | Set session `status: done`, record `completed_at` timestamp |
| Step 4 — Failure | Set session `status: failed`, record error, preserve completed steps for retry |

---

## State File Format

`memory/state.json` holds an array of sessions:

```json
{
  "sessions": [
    { "task_id": "exec-20260501-001", "status": "done", "...": "..." },
    { "task_id": "exec-20260501-002", "status": "paused", "...": "..." }
  ],
  "schema_version": "1.0"
}
```

Completed and failed sessions are retained for 7 days, then archived to `memory/archive/`.

---

## Anti-Patterns

- ❌ Re-running completed steps on resume — wastes tokens and may produce different outputs.
- ❌ Storing full agent responses in state.json — only store handoff data; full responses go to execution traces.
- ❌ Resuming expired sessions without explicit user confirmation — context may have shifted.
- ❌ Modifying `done` steps in the execution plan — completed work is immutable.
- ❌ Running parallel executions under the same `task_id` — creates state corruption.
