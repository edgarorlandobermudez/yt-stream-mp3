# Escalation Protocol

> **Purpose:** Define exactly when and how the orchestrator escalates to a human vs retries automatically.
> **Who uses this:** `agents/orchestrator.md` — evaluated after every retry budget is exhausted.
> **Related:** `agents/shared/confidence-thresholds.md` for trigger thresholds.

---

## Principle

> **Escalate early rather than produce wrong artifacts.**
> The cost of a wrong implementation is higher than the cost of asking a human once.

Escalation is NOT a failure. It is a correct decision when the orchestrator cannot proceed safely.

---

## Escalation Decision Tree

```
After each agent @result:
│
├─ confidence < 40?                              → ESCALATE (Level 1)
├─ status: blocked + blocked_reason?            → ESCALATE (Level 2)
├─ security policy violation detected?          → ESCALATE (Level 0 — IMMEDIATE)
├─ credentials / access required?               → ESCALATE (Level 0 — IMMEDIATE)
│
After retry budget exhausted (3 attempts):
├─ confidence still < phase_threshold?          → ESCALATE (Level 1)
├─ qa_status: fail after 2 qa retries?          → ESCALATE (Level 2)
├─ 3 consecutive DLQ items?                     → ESCALATE (Level 2)
├─ chain_confidence < 50 at synthesis?          → ESCALATE (Level 1)
│
Recovery attempts:
├─ Same step failed 3 times with same strategy? → ESCALATE (Level 1) — change strategy or stop
├─ Loop hash repeated (anti-loop mechanism)?    → ESCALATE (Level 1)
│
OTHERWISE:
└─ Retry with enriched context (see retry rules in confidence-thresholds.md)
```

---

## Escalation Levels

### Level 0 — IMMEDIATE STOP (Security / Credentials)

Triggered by:
- Security policy violation in any artifact
- Credentials, secrets, or access tokens required to proceed
- Blast radius classified as `high` and environment is `prod`

Action:
```
STOP all chain execution immediately.
DO NOT produce or save any artifacts.
Report to user with:
  - escalation_level: 0
  - blocked_reason: <exact reason>
  - safe_action: "Review and provide secure access before proceeding"
  - artifacts_produced_so_far: <list of already-created safe artifacts only>
```

### Level 1 — Quality/Confidence Escalation

Triggered by:
- confidence < 40 after 2 retries
- chain_confidence < 50 at synthesis
- Anti-loop mechanism triggered

Action:
```
Pause chain execution.
Produce partial synthesis with what was completed.
Report to user with:
  - escalation_level: 1
  - completed_steps: [list]
  - stuck_step: <step description>
  - attempted_strategies: [list of what was tried]
  - recommended_action: <what the human should provide/clarify>
  - resume_from: <step number when ready to continue>
```

### Level 2 — Blocked/QA/DLQ Escalation

Triggered by:
- status: blocked (cannot proceed without external input)
- qa_status: fail after 2 retries
- 3 consecutive DLQ items

Action:
```
Mark chain as status: partial.
Preserve all progress in memory/state.json.
Report to user with:
  - escalation_level: 2
  - status: partial
  - completed_artifacts: [list]
  - blocked_items: [list with specific reasons]
  - dlq_count: N
  - suggested_resolution: <actionable suggestion per blocked item>
  - resumable: true   # chain can resume after human action
```

---

## Auto-Recovery vs Escalate Decision

Before escalating, the orchestrator MUST attempt these recoveries:

| Issue | Auto-Recovery Strategy | Max attempts | Then |
|---|---|---|---|
| Low confidence | Enrich handoff with all 5 layers | 2 | Escalate Level 1 |
| `status: partial` | Re-invoke with `phase: fix` + partial items | 1 | Escalate Level 2 |
| `status: failed` | Re-invoke with error context + adjusted phase | 1 | Escalate Level 2 |
| `qa_status: fail` | Fix origin agent → re-validate | 2 | Escalate Level 2 |
| Wrong agent selected | Switch to semantic routing Tier 2/3 | 1 | Create agent (Tier 4) |
| Missing handoff field | Re-invoke upstream agent with `phase: fix` + `missing_fields` | 1 | Escalate Level 2 |

---

## Escalation Report Format

When escalating, ALWAYS produce this report (not just a plain text message):

```yaml
escalation_report:
  task_id: <exec-id>
  escalation_level: <0|1|2>
  timestamp: <ISO8601>
  triggered_by: <condition that triggered escalation>
  
  chain_state:
    completed_steps: [<agent: phase> ...]
    current_step: <agent: phase>
    stuck_reason: <specific reason>
    
  attempted_recoveries:
    - strategy: <what was tried>
      result: <outcome>
      confidence: <number>
  
  artifacts_produced:
    - path: <repo-relative path>
      status: <complete|partial>
      
  recommended_human_action: "<specific actionable instruction>"
  
  resumable: <true|false>
  resume_instruction: "When ready: re-invoke orchestrator with task_id: <id> and phase: resume"
```

---

## When Escalation is WRONG (Anti-Patterns)

- ❌ Escalating on the FIRST failure — always attempt auto-recovery first
- ❌ Escalating because the request is complex — complexity is handled by chain-patterns.md
- ❌ Escalating for missing optional context — use defaults from request-intent.md
- ❌ Escalating when `status: partial` (partial is acceptable) — escalate only on `blocked` or repeated failure
- ❌ Producing a generic "I need more information" message — always include specific `recommended_human_action`
- ❌ Stopping without saving state — ALWAYS update memory/state.json before escalating

---

## Post-Escalation: Resume Protocol

After the human provides the required information:

1. Orchestrator reads `memory/state.json` — finds `completed_steps` and `next_steps`
2. Skips all `completed_steps` (idempotency — do not re-run)
3. Re-invokes the stuck agent with:
   - Original `task_brief`
   - Human-provided context as additional `upstream_context`
   - `phase: resume` or `phase: retry`
4. Continues chain from that point forward

---

## Protocol Reference

- Threshold values: `agents/shared/confidence-thresholds.md`
- Retry enrichment: `agents/shared/handoff-enrichment.md`
- DLQ spec: `agents/orchestrator.md` § Dead Letter Queue
- Anti-loop: `agents/orchestrator.md` § Anti-Loop Mechanisms
- State resume: `agents/orchestrator.md` § Idempotency
