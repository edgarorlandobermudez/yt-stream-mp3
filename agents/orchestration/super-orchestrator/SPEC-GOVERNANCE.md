# Super Orchestrator Spec Governance

> **Purpose:** Eliminate contract drift between orchestrator specification files.

## Source of Truth Hierarchy

```
┌─────────────────────────────────────────────────────────────────┐
│                    AUTHORITATIVE (Level 1)                      │
│  agents/orchestration/super-orchestrator/workflow.md            │
│  • Full execution logic, gating rules, complexity triage        │
│  • When in doubt, THIS FILE GOVERNS                             │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    REFERENCE (Level 2)                          │
│  agents/orchestration/super-orchestrator/evolution-v3.2.md      │
│  • Detailed rationale and schemas for each improvement          │
│  • Read when needing WHY a rule exists                          │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    WRAPPERS (Level 3)                           │
│  .github/agents/super-orchestrator.agent.md                     │
│  internal-agents/orchestrator.agent.md                          │
│  • Summaries for specific runtimes (Codex, VS Code, CLI)        │
│  • MUST NOT add new rules — only summarize Level 1              │
│  • When contradicting Level 1, Level 1 wins                     │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    METADATA (Level 4)                           │
│  agents/catalog/agents.yaml                                     │
│  domains/control-plane/orchestrator/routing-rules.md            │
│  .atl/skill-registry.*                                          │
│  • Routing keywords, agent list, invoke_as names                │
│  • Operational data, not behavioral rules                       │
└─────────────────────────────────────────────────────────────────┘
```

## Current Contracts (v3.2)

### QA Gate Rule (Authoritative)

```yaml
# Source: workflow.md Step 3.5 + complexity_triage
qa_gate:
  level_1_simple: SKIP  # Direct delegation, conversational synthesis
  level_2_moderate: OPTIONAL  # Light validation only
  level_3_complex: MANDATORY  # Full QA report required

# When triggered:
trigger_conditions:
  - complexity_level == 3
  - impact_score > 10
  - environment == "production"
  - compliance_sensitive == true
```

### Documentation Gate Rule (Authoritative)

```yaml
# Source: workflow.md Step 3.5 + impact_gating
documentation_gate:
  level_1_simple: SKIP
  level_2_moderate: OPTIONAL (if impact > 20)
  level_3_complex: MANDATORY

# When triggered:
trigger_conditions:
  - complexity_level == 3
  - impact_score > 20
  - new_artifacts_created >= 2
  - architecture_changed == true
```

### Devsecops Gate Rule (Authoritative)

```yaml
# Source: workflow.md chain patterns
devsecops_gate:
  level_1_simple: SKIP
  level_2_moderate: OPTIONAL (lint-only if IaC present)
  level_3_complex: MANDATORY

# When triggered:
trigger_conditions:
  - complexity_level == 3
  - involves_infrastructure == true
  - involves_ci_cd == true
  - environment == "production"
```

## Deprecated Statements

The following statements in wrapper files are **DEPRECATED** as of v3.2:

| File | Line | Old Statement | Replacement |
|------|------|---------------|-------------|
| `.github/agents/super-orchestrator.agent.md` | 242 | "qa-validator OBLIGATORIO... **NADA se entrega sin QA**" | "qa-validator triggered by complexity and impact rules" |
| `internal-agents/orchestrator.agent.md` | 295 | "qa-validator — validate ALL... (MANDATORY)" | "qa-validator — see workflow.md for trigger conditions" |

## Validation Script

Run `make validate-orchestrator-spec-drift` to check for contradictions.

Checks performed:
1. All wrapper files reference workflow.md as source of truth
2. No wrapper file adds rules not present in workflow.md
3. QA/docs/devsecops gate statements are conditional, not absolute
4. Complexity triage is mentioned in wrapper summaries

## Sync Protocol

When updating orchestrator behavior:

1. **ALWAYS** update `workflow.md` first
2. Update `evolution-v3.2.md` if adding new improvement criteria
3. Update wrapper files to SUMMARIZE (not duplicate) the change
4. Run `make validate-orchestrator-spec-drift`
5. Sync to global bundle: `make refresh-super-orchestrator-inventory`

## File Purposes

| File | Purpose | Editable Rules? |
|------|---------|-----------------|
| `workflow.md` | Full execution logic | ✅ YES |
| `evolution-v3.2.md` | Rationale and detailed schemas | ✅ YES |
| `.github/agents/super-orchestrator.agent.md` | Codex/CLI runtime summary | ❌ NO — summary only |
| `internal-agents/orchestrator.agent.md` | State machine + protocol reference | ⚠️ LIMITED — state machine only |
| `agents/catalog/agents.yaml` | Agent metadata and routing | ❌ NO — metadata only |
| `examples.md` | Auditable templates | ✅ YES |
| `QUICKSTART-ORCHESTRATOR.md` | User onboarding | ❌ NO — summary only |

---

> **Last updated:** 2026-04-22  
> **Spec version:** v3.2  
> **Governance owner:** platform-orchestrator
