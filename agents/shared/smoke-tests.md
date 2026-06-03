# Agent Smoke Tests Framework

> **Purpose:** Define golden-prompt smoke tests that verify every agent's structural
> integrity — SKILL.md exists, handoff fields are declared, catalog entry is present,
> and capability matrix lists the agent. No LLM calls; pure structural validation.

**Version:** 1.0 | **Runner:** `make test-agents` or `npm run agents:test`

---

## What Is a Smoke Test?

A smoke test pairs an agent with a **golden prompt** and an **expected output structure**.
The runner does NOT execute the prompt against an LLM — it validates that the agent
ecosystem is correctly wired to _be able_ to handle the prompt:

1. Agent exists in `agents/catalog/agents.yaml` with matching `invoke_as`.
2. Agent's `skill_file` (SKILL.md) exists on disk.
3. All `required_fields` from the test are declared in `agents/shared/handoff-schemas.md`.
4. Agent appears in `agents/shared/capability-matrix.md`.
5. Anti-pattern keywords (`must_not_contain`) are absent from the agent's SKILL.md.

---

## Test Case Format

```yaml
# tests/agents/golden-prompts.yaml
tests:
  - agent: cloud-agent                          # catalog name
    invoke_as: cloud-agent                      # user-facing invocation name
    golden_prompt: "Design a landing zone..."   # realistic prompt (docs only)
    expected_output:
      status: success                           # expected @result status
      confidence_min: 75                        # minimum confidence threshold
      required_fields:                          # handoff fields that MUST exist
        - region
        - provider
        - services
      required_artifacts_pattern: "domains/cloud/*"  # expected output path glob
      must_contain:                             # keywords in SKILL.md
        - "landing zone"
      must_not_contain:                         # anti-patterns in SKILL.md
        - "hardcoded"
        - "password"
        - "secret"
    timeout_seconds: 120                        # reference timeout (for future LLM runs)
```

---

## Validation Rules

| Check | Source | Pass Condition |
|---|---|---|
| Catalog entry | `agents/catalog/agents.yaml` | `invoke_as` matches test's `invoke_as` |
| SKILL.md exists | `skill_file` from catalog | File exists on disk |
| Handoff fields | `agents/shared/handoff-schemas.md` | Every `required_fields` entry appears |
| Capability listed | `agents/shared/capability-matrix.md` | Agent name appears at least once |
| No anti-patterns | Agent's SKILL.md content | None of `must_not_contain` found |

---

## Running Tests

```bash
# Run all agent smoke tests
make test-agents

# Or via npm
npm run agents:test

# Verbose output
VERBOSE=1 bash tests/agents/validate-smoke.sh
```

---

## Adding a New Smoke Test

1. Add a YAML entry to `tests/agents/golden-prompts.yaml`.
2. Ensure the agent has a catalog entry, SKILL.md, handoff schema, and capability listing.
3. Run `make test-agents` to verify.

---

## Regression Detection

Smoke tests catch regressions caused by:

- Renaming an agent without updating the catalog.
- Removing a required handoff field from `handoff-schemas.md`.
- Deleting or moving a SKILL.md file.
- Accidentally introducing secret patterns in SKILL.md content.
- Removing an agent from the capability matrix.

Store baseline results with `bash tests/agents/validate-smoke.sh > tests/agents/baseline.log`
and diff against future runs to detect drift.

---

## Future: LLM-Based Validation

When LLM-based smoke testing is enabled, the runner will:

1. Send `golden_prompt` to the agent via the orchestrator.
2. Parse the `@result` YAML block from the response.
3. Assert `status` matches `expected_output.status`.
4. Assert `confidence >= confidence_min`.
5. Assert all `required_fields` are present in `handoff_data`.
6. Assert output paths match `required_artifacts_pattern`.
7. Assert `must_contain` keywords appear; `must_not_contain` do not.
8. Fail if `timeout_seconds` is exceeded.

This phase is NOT yet implemented — the current runner is structural only.

---

## Related Files

| File | Purpose |
|---|---|
| `tests/agents/golden-prompts.yaml` | Golden prompt definitions |
| `tests/agents/validate-smoke.sh` | Runner script |
| `agents/catalog/agents.yaml` | Agent catalog (invoke_as, skill_file) |
| `agents/shared/handoff-schemas.md` | Handoff field declarations |
| `agents/shared/capability-matrix.md` | Agent capability listings |
