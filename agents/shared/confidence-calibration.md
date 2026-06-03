# Confidence Calibration Protocol

> **Version:** 1.0  
> **Status:** Active  
> **Scope:** Adjusts agent self-reported confidence scores based on historical outcome data.

---

## The Problem

Every agent returns a `confidence` field (0–100) in its `@result` packet. This score is self-assessed — the agent estimates how well it fulfilled the request. In practice, agents are systematically miscalibrated:

- **Over-confident agents** report 90+ but downstream steps fail or QA catches issues.
- **Under-confident agents** report 70 but consistently produce high-quality outputs.

Raw confidence scores are used by `intelligent-routing.md` for model selection and by the orchestrator for retry/escalation decisions. Miscalibration leads to wrong routing choices and unnecessary retries.

---

## Calibration Data

Calibration state is persisted in `memory/metrics/confidence-calibration.yaml`:

```yaml
calibration_data:
  cloud-agent:
    samples: 45
    avg_reported_confidence: 88
    avg_actual_quality: 82        # based on QA pass rate + downstream success
    calibration_offset: -6        # agent is 6 points over-confident
    reliability_score: 0.91       # correlation between predicted and actual
  infrastructure-agent:
    samples: 38
    avg_reported_confidence: 75
    avg_actual_quality: 79
    calibration_offset: +4        # agent is 4 points under-confident
    reliability_score: 0.85
  devops-agent:
    samples: 52
    avg_reported_confidence: 83
    avg_actual_quality: 84
    calibration_offset: +1        # well-calibrated
    reliability_score: 0.94
```

---

## Quality Signal Sources

Actual quality is computed as a weighted average of four signals:

| Signal | Weight | How Measured | Score Mapping |
|---|---|---|---|
| QA gate result | 0.40 | qa-validator `@result` status | pass=100, pass-with-warnings=80, fail=40 |
| Downstream success | 0.30 | Did the next agent in the chain succeed? | success=100, partial=70, failed=30 |
| Re-invocation rate | 0.20 | Was this agent called again with `phase: fix`? | no=100, yes=40 |
| User feedback | 0.10 | Explicit thumbs-up/down if captured | positive=100, neutral=70, negative=30 |

```
actual_quality = (qa_score × 0.40) + (downstream_score × 0.30)
               + (reinvocation_score × 0.20) + (feedback_score × 0.10)
```

When a signal is unavailable (e.g., no user feedback), redistribute its weight equally among the remaining signals.

---

## Calibrated Confidence Formula

```
calibration_offset    = avg_actual_quality - avg_reported_confidence
calibrated_confidence = reported_confidence + calibration_offset
```

The result is clamped to [0, 100].

**Example:** `infrastructure-agent` reports confidence 80 with `calibration_offset: +4` → calibrated confidence = 84.

---

## Impact on Routing

The `intelligent-routing.md` scoring formula uses **calibrated confidence** instead of raw confidence:

```
routing_score = calibrated_confidence × weight_confidence
              + complexity_match × weight_complexity
              + domain_affinity × weight_domain
```

This ensures that historically accurate agents are favored over agents that merely claim high confidence.

---

## Recalibration Schedule

| Trigger | Action |
|---|---|
| Agent reaches N+50 samples (50, 100, 150…) | Recalculate offset from full history |
| Monthly (1st of month) | Recalculate all agent offsets regardless of sample count |
| Agent spec is updated (new version deployed) | Reset samples to 0, offset to 0 — fresh calibration period |

Recalibration replaces the offset with the latest computed value. Historical invocation records are retained for audit but only the current offset is used for routing.

---

## Bootstrap Rules

| Condition | Behavior |
|---|---|
| Agent has < 10 samples | `calibration_offset = 0` — use raw confidence as-is |
| Agent has 10–29 samples | Compute offset but flag as `low_confidence_calibration` |
| Agent has ≥ 30 samples | Full calibration — offset is trusted |

New agents start uncalibrated and converge to accurate offsets as invocation data accumulates.

---

## Storage

- **Calibration state:** `memory/metrics/confidence-calibration.yaml`
- **Raw invocation logs:** `memory/metrics/invocations/{agent-name}.yaml` (append-only per invocation)
- **Recalibration audit:** `memory/metrics/calibration-history.yaml` (timestamped offset snapshots)

---

## Integration with Orchestrator

| Workflow Step | Calibration Action |
|---|---|
| Step 1 — Routing | Read calibration offsets, apply to candidate confidence scores |
| Step 3 — Post-execution | Record reported confidence + compute actual quality signals |
| Step 4 — Chain end | Check if any agent crossed a recalibration threshold |

---

## Anti-Patterns

- ❌ Manually editing `calibration_offset` — it must be computed from data only.
- ❌ Calibrating with fewer than 10 samples — statistical noise dominates.
- ❌ Applying calibration across model changes — reset offset when the underlying LLM changes.
- ❌ Using calibrated confidence for display to users — show raw confidence; calibration is an internal routing signal.
- ❌ Ignoring offset sign — a negative offset means over-confidence, not poor quality.
