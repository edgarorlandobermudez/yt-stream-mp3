# Output Contract Validation

> **Purpose:** Structural validation of every `@result` block BEFORE the orchestrator accepts it
> and passes the handoff to the next agent. Catches malformed results early.
> **Who uses this:** `agents/orchestrator.md` — IMMEDIATELY after receiving any `@result`.
> **Problem solved:** `handoff-validation.md` checks required fields. This checks structural
> correctness: types, enums, path formats, security constraints.

---

## Validation Checklist (run after every @result)

```
@result received from <agent>

VALIDATE:
  □ status is valid enum
  □ confidence is numeric 0-100
  □ artifacts paths are repo-relative (not absolute)
  □ handoff_data contains no secrets
  □ scope is non-empty string
  □ confidence_factors present when confidence < 80
  □ risks is list (not null)
  □ next is list or null (not string)

IF any check fails:
  → Re-invoke agent with phase: fix + validation_errors list
  → Max 1 retry
  → If still fails → log in DLQ + escalation Level 1
```

---

## Field-by-Field Contract

### `status` — ENUM validation

```
VALID values:   success | partial | blocked | failed | timeout
INVALID:        "ok", "done", "complete", "error", null, ""

IF invalid:
  → Treat as status: failed
  → Log malformed_status: "<received>" in DLQ
```

### `confidence` — NUMERIC validation

```
VALID:   integer or float, 0 ≤ confidence ≤ 100
INVALID: string "high", null, missing, > 100, < 0

IF missing or null:
  → Assign confidence: 0 (worst case — triggers escalation)
IF > 100:
  → Clamp to 100, log warning
IF string:
  → Map: "high" → 85, "medium" → 65, "low" → 40
  → Log normalization in execution.trace
```

### `artifacts` — PATH validation

```
VALID:   list of repo-relative paths (no leading /)
         e.g. ["domains/cloud/architecture.md", ".github/workflows/ci.yml"]
INVALID: absolute paths (/home/user/..., C:\Users\...)
         URLs (https://...)
         Empty list when status: success

IF absolute path detected:
  → Strip filesystem prefix to make repo-relative
  → Log path_normalized: true
IF empty list AND status: success:
  → Flag: missing_artifacts = true
  → Treat as status: partial
```

### `handoff_data` — SECURITY validation

```
Scan handoff_data for:
  FORBIDDEN keys:   password, secret, token, api_key, private_key, connection_string
  FORBIDDEN values: patterns matching r"[A-Za-z0-9+/]{40,}=*" (base64 secrets)
                    patterns matching r"(sk|pk|gh|glpat|AKIA)[A-Za-z0-9_\-]{16,}"

IF forbidden key found:
  → REJECT the handoff
  → Log security_violation: "secret field in handoff" in DLQ
  → Escalation Level 0 IMMEDIATELY
  
ALLOWED pattern for sensitive references:
  → *_ref: "vault://path/to/secret"   (vault reference, not value)
```

### `confidence_factors` — PRESENCE validation

```
REQUIRED when confidence < 80:
  confidence_factors must be present and non-empty
  
VALID structure:
  confidence_factors:
    task_clarity: <0-30>
    policy_check: <0-25>
    output_completeness: <0-30>
    context_richness: <0-15>

IF missing when confidence < 80:
  → Log missing_confidence_factors: true (warning, not error)
  → Do NOT reject the result — just log
```

### `scope` — NON-EMPTY validation

```
VALID:   non-empty string, < 200 characters
INVALID: null, "", whitespace-only

IF empty:
  → Use agent name + phase as fallback: "<agent>:<phase>"
  → Log scope_inferred: true
```

### `risks` — TYPE validation

```
VALID:   list (can be empty [])
INVALID: null, string, missing

IF null or missing:
  → Replace with []
  → No error (optional field)
```

### `next` — TYPE validation

```
VALID:   list of agent names OR null
INVALID: string like "documentation-agent"

IF string:
  → Wrap in list: ["documentation-agent"]
  → Log next_normalized: true
```

---

## Validation Result Format

```yaml
validation_result:
  agent: <agent-name>
  passed: <true|false>
  errors:                          # blocking — must fix before accepting
    - field: confidence
      received: "high"
      issue: "string instead of numeric"
      action: "normalized to 85"
  warnings:                        # non-blocking — log but accept
    - field: confidence_factors
      issue: "missing when confidence=75"
  security_violations:             # always blocking — escalate immediately
    - field: api_key
      issue: "secret value in handoff_data"
```

---

## Accept vs Reject Decision

```
IF security_violations present             → REJECT + Escalation Level 0
IF errors present AND retry_budget > 0     → REJECT + re-invoke phase: fix
IF errors present AND retry_budget = 0     → REJECT + DLQ + Escalation Level 1
IF warnings only                           → ACCEPT (with warnings logged)
IF passed: true                            → ACCEPT
```

---

## Fast-Path (Skip Detailed Validation)

For agents in the chain at `phase: discovery` with `confidence >= 70`:
- Only run security scan (handoff secrets check) — always mandatory
- Skip path and type validations
- Reason: discovery phase produces exploratory output, not final artifacts

---

## Anti-Patterns

- ❌ Accepting `@result` without checking for secrets in handoff_data
- ❌ Treating `status: "ok"` as valid — always normalize to valid enum first
- ❌ Passing absolute artifact paths to documentation-agent (causes broken links)
- ❌ Skipping validation when chain length > 5 (long chains NEED validation more, not less)
- ❌ Logging `security_violations` as warnings — they are ALWAYS Level 0 escalations

---

## Protocol Reference

- When validation fails: `agents/shared/escalation-protocol.md`
- Field presence checks: `agents/shared/handoff-validation.md`
- Confidence thresholds: `agents/shared/confidence-thresholds.md`
- Security baseline: `agents/shared/security-baseline.md`
