# Multi-Model Routing Configuration

> Strategic model assignment based on task type for optimal cost/quality balance.

## Model Assignments

| Task Type | Primary Model | Fallback Model | Rationale |
|-----------|---------------|----------------|-----------|
| **Planning & Architecture** | Claude Opus | Claude Sonnet | Best reasoning for complex design |
| **Code Generation** | Claude Sonnet | GPT-4 | Strong code + fast |
| **Code Review** | Claude Sonnet | Claude Opus | Balance of speed + depth |
| **Documentation** | Claude Haiku | Gemini Pro | Fast, good prose |
| **Simple Queries** | Claude Haiku | GPT-4-mini | Cost-effective |
| **Security Analysis** | Claude Opus | Claude Sonnet | Requires deep analysis |
| **Data Analysis** | Gemini Pro | Claude Sonnet | Good at structured data |
| **Creative Writing** | Claude Opus | GPT-4 | Best creative output |

---

## Routing Rules

```yaml
model_routing:
  # Planning & Design
  - pattern: ["architecture", "design", "plan", "strategy", "decision"]
    model: claude-opus-4
    fallback: claude-sonnet-4
    max_tokens: 8000
    temperature: 0.3

  # Code Generation
  - pattern: ["implement", "create", "build", "code", "function", "class"]
    model: claude-sonnet-4
    fallback: gpt-4-turbo
    max_tokens: 4000
    temperature: 0.2

  # Code Review
  - pattern: ["review", "audit", "analyze code", "check"]
    model: claude-sonnet-4
    fallback: claude-opus-4
    max_tokens: 6000
    temperature: 0.1

  # Documentation
  - pattern: ["document", "explain", "describe", "readme", "guide"]
    model: claude-haiku
    fallback: gemini-pro
    max_tokens: 3000
    temperature: 0.4

  # Security
  - pattern: ["security", "vulnerability", "owasp", "penetration", "threat"]
    model: claude-opus-4
    fallback: claude-sonnet-4
    max_tokens: 6000
    temperature: 0.1

  # Quick Queries
  - pattern: ["what is", "how to", "list", "show", "explain briefly"]
    model: claude-haiku
    fallback: gpt-4-mini
    max_tokens: 1000
    temperature: 0.3

  # Data/Analysis
  - pattern: ["analyze data", "sql", "query", "metrics", "statistics"]
    model: gemini-pro
    fallback: claude-sonnet-4
    max_tokens: 4000
    temperature: 0.2

  # Default
  - pattern: ["*"]
    model: claude-sonnet-4
    fallback: claude-haiku
    max_tokens: 4000
    temperature: 0.3
```

---

## Agent-Specific Overrides

```yaml
agent_model_overrides:
  # High-stakes agents always use best model
  devsecops-agent:
    model: claude-opus-4
    reason: "Security-critical decisions"

  architecture-reviewer-agent:
    model: claude-opus-4
    reason: "Complex architectural analysis"

  self-reflection-agent:
    model: claude-opus-4
    reason: "Meta-validation requires deep reasoning"

  # Documentation can use faster models
  documentation-agent:
    model: claude-haiku
    reason: "Prose generation, speed matters"

  # Code agents use balanced models
  backend-engineer-agent:
    model: claude-sonnet-4
    reason: "Good code + reasonable speed"

  frontend-engineer-agent:
    model: claude-sonnet-4
    reason: "Good code + reasonable speed"

  # Review agents need depth
  code-reviewer-agent:
    model: claude-sonnet-4
    upgrade_to_opus_if: "critical_count > 0"
    reason: "Upgrade when critical issues found"
```

---

## Cost Optimization Rules

```yaml
cost_rules:
  # Use cheaper models for low-complexity tasks
  - condition: "token_estimate < 500"
    prefer: claude-haiku
    
  # Use expensive models for high-stakes
  - condition: "security_sensitive == true"
    prefer: claude-opus-4
    
  # Batch similar requests to same model
  - condition: "batch_size > 5"
    prefer: "maintain_model_consistency"

  # Time-of-day routing (off-peak = try expensive)
  - condition: "hour >= 22 OR hour <= 6"
    prefer: "allow_opus_for_all"
```

---

## Implementation

The orchestrator reads this config and routes requests:

```python
def select_model(request, agent_name):
    # Check agent-specific override
    if agent_name in agent_model_overrides:
        return agent_model_overrides[agent_name].model
    
    # Check pattern matching
    for rule in model_routing:
        if matches_pattern(request, rule.pattern):
            return rule.model
    
    # Default
    return "claude-sonnet-4"
```

---

## Metrics to Track

| Metric | Purpose |
|--------|---------|
| `model_usage_by_agent` | Which models each agent uses |
| `cost_per_agent` | Token cost tracking |
| `quality_by_model` | Confidence scores per model |
| `latency_by_model` | Response time comparison |
| `fallback_rate` | How often primary fails |
