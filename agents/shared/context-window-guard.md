# Context Window Guard

> **Version:** 1.0 | **Consumer:** Super Orchestrator workflow.md

## Purpose
Prevent context overflow during long chains by monitoring accumulated context size and auto-summarizing when approaching limits.

## Token Budget Model

```yaml
context_limits:
  # Model-specific limits (approximate usable tokens after system prompt)
  claude-sonnet: 180000
  claude-opus: 180000
  gpt-4o: 120000
  gemini-pro: 900000
  
  # Safety thresholds (percentage of limit)
  warning_threshold: 0.60    # 60% - start summarizing optional context
  critical_threshold: 0.80   # 80% - aggressive summarization
  emergency_threshold: 0.90  # 90% - drop non-essential context entirely
```

## Context Categories (by priority)

| Priority | Category | Drop Strategy |
|----------|----------|---------------|
| P0 (never drop) | Current agent SKILL.md, active handoff | Never summarized |
| P1 (summarize last) | Enterprise policies, routing rules | Summarize to bullet points |
| P2 (summarize first) | Previous agent @results | Compress to handoff-only |
| P3 (drop if needed) | Memory entries, historical context | Drop entirely |
| P4 (always droppable) | Verbose logs, full file contents | Drop first |

## Estimation Heuristic

Since exact token counting isn't available at orchestration time:

```
estimated_tokens = character_count / 4  # rough heuristic
                                        # English: ~4 chars/token
                                        # Code: ~3.5 chars/token
                                        # YAML: ~3.8 chars/token
```

## Context Accumulation Tracking

Track per-step context growth:

```yaml
context_tracker:
  task_id: exec-20260501-001
  model: claude-sonnet
  limit: 180000
  steps:
    - step: 0
      added: 12000      # system prompt + SKILL.md + policies
      cumulative: 12000
      percentage: 6.7%
    - step: 1
      added: 8500       # cloud-agent @result
      cumulative: 20500
      percentage: 11.4%
    - step: 2
      added: 15000      # infrastructure-agent @result (large TF output)
      cumulative: 35500
      percentage: 19.7%
  current_percentage: 19.7%
  status: normal
```

## Guard Actions

### At WARNING (60%):
```
1. Summarize all P3 context (memory entries → 1 paragraph each)
2. Compress P2 context (@results → handoff block only, drop artifacts content)
3. Log: "⚠️ Context at {pct}% — summarized P2/P3 context"
```

### At CRITICAL (80%):
```
1. Drop ALL P4 context
2. Drop ALL P3 context
3. Summarize P2 to single-line per agent: "{agent}: {status}, handoff: {key fields}"
4. Summarize P1 policies to: "Apply: security, naming, tagging policies"
5. Log: "🔴 Context at {pct}% — aggressive summarization applied"
```

### At EMERGENCY (90%):
```
1. Keep ONLY: current agent SKILL.md + immediate upstream handoff + current request
2. Add note: "Prior chain context summarized due to context limits. Key decisions: {list}"
3. Log: "🚨 Context EMERGENCY at {pct}% — minimal context mode"
4. Consider: split remaining chain into new orchestration session
```

## Handoff Compression Format

When compressing @results to handoff-only:

```yaml
# BEFORE (full @result, ~2000 tokens):
@result cloud-agent → orchestrator
status: success
confidence: 92
scope: "Designed AKS platform architecture for East US"
artifacts:
  - type: file
    path: domains/cloud/aks/architecture.md
    description: "Full architecture document with diagrams..."
  - type: file
    path: domains/cloud/aks/services.yaml
findings:
  - severity: medium
    description: "Consider multi-region for DR..."
handoff:
  region: eastus
  provider: azure
  services: [aks, acr, keyvault, apim]
  cluster_sku: standard
  node_pools: [system, user-general, user-gpu]

# AFTER (compressed, ~200 tokens):
# cloud-agent: success (92) → region:eastus, provider:azure, services:[aks,acr,keyvault,apim]
```

## Chain Splitting

If context exceeds EMERGENCY after compression:

```
1. Save current execution_trace to memory/state.json with status: "split-pending"
2. Record completed steps and their handoff outputs
3. Start new orchestration session with:
   - Minimal context: task_id, completed_steps summary, pending_steps
   - Latest handoff_data (uncompressed)
   - Remaining execution plan
4. Mark original session as "split → {new_task_id}"
```

## Anti-Patterns
- ❌ Never pass full file contents between agents (pass file paths instead)
- ❌ Never accumulate raw terraform plan output in context (summarize to resource counts)
- ❌ Never skip context tracking "because the chain is short" (chains grow unpredictably)
- ❌ Never compress P0 context (current agent needs full instructions)
