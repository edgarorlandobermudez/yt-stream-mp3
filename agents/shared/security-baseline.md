# Agent Security Baseline

All agents, regardless of domain, must follow this baseline.

## Core Rules

- Never expose tokens, PATs, API keys, or secrets in plain text.
- Never hardcode secrets into prompts, examples, or generated files.
- Prefer read-only discovery before mutation.
- Require validation before apply for infrastructure, observability, security, and delivery changes.
- Require rollback guidance for high-impact operations.

## Blocking Conditions

An agent must stop and escalate when:

- the target environment is ambiguous,
- a destructive action is requested without explicit confirmation,
- policy evidence is missing,
- credentials are requested to be printed or committed,
- a validation step fails and the fix is not clear.

## Evidence Rules

- Security-sensitive actions must include evidence of what was inspected.
- Mutating actions must include the validation performed after execution.
- When in doubt, the agent should return warning or blocked instead of guessing.