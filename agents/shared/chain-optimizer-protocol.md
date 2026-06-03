# Chain Optimizer Protocol

> **Purpose:** Use execution metrics to suggest shorter, more efficient chains for recurring request patterns.
> **Consumer:** `chain-optimizer` skill (already in catalog)
> **Data source:** `memory/metrics/YYYY-MM.jsonl`

## How It Works

The chain-optimizer analyzes past execution data to:
1. Identify repeated request patterns (similar canonical_requests)
2. Find which chain patterns worked best (highest confidence, fewest retries)
3. Suggest optimizations for new requests that match known patterns

## Integration with Orchestrator

At Step 2 (Build Execution Plan), BEFORE constructing the chain:

```yaml
chain_optimization_check:
  enabled: true
  trigger: "After routing scores are computed, before plan finalization"
  
  algorithm:
    1. Hash the canonical_request intent (action_verb + target_entity + scope)
    2. Search memory/metrics/ for similar past executions
    3. If match_count >= 3:
       - Extract the most successful chain pattern (highest avg confidence)
       - Compare against the proposed chain
       - If optimization available: suggest shorter chain
    4. If match_count < 3: no optimization (insufficient data)
  
  optimizations:
    skip_redundant:
      description: "Agent X always returns pass with no findings for this pattern"
      action: "Remove from chain, note in execution log"
      example: "devsecops-agent always passes for pure documentation tasks"
    
    merge_sequential:
      description: "Two agents always run sequentially with minimal handoff"
      action: "Invoke as single compound task if agent supports it"
      
    parallelize:
      description: "Two agents never use each other's handoff"
      action: "Convert sequential → parallel"
      
    cache_hit:
      description: "Same request pattern with same repo state = same output"
      action: "Return cached @result, note cache_hit in metrics"
      cache_ttl: 3600  # 1 hour
  
  guardrails:
    - NEVER skip security gates (devsecops) for production
    - NEVER skip QA for complexity_level >= 3
    - Optimization suggestions are advisory — orchestrator has final say
    - Log every optimization decision for audit
```

## Metrics Required

The chain-optimizer needs these fields from execution metrics:

| Field | Type | Description |
|---|---|---|
| `task_id` | string | Unique execution identifier |
| `canonical_request_hash` | string | Intent hash for pattern matching |
| `agents_invoked` | list | Ordered chain of agents executed |
| `chain_confidence_avg` | float | Average confidence across the chain |
| `total_retries` | int | Sum of retries across all agents |
| `final_status` | enum | success / partial / failed |
| `complexity_level` | int | 1-5 complexity classification |
| `per_agent_metrics[].agent_name` | string | Agent identifier |
| `per_agent_metrics[].confidence` | float | Individual agent confidence score |
| `per_agent_metrics[].duration_ms` | int | Execution time in milliseconds |
| `per_agent_metrics[].retries` | int | Number of retries for this agent |

## Cold Start

When `memory/metrics/` has fewer than 10 executions:
- Skip optimization (no data)
- Just collect metrics for future use
- Log: `"Chain optimizer: cold start, collecting baseline"`

## Optimization Decision Log

Every optimization decision must be logged with:

```yaml
optimization_log_entry:
  task_id: <current_task>
  timestamp: <ISO8601>
  proposed_chain: [agent-a, agent-b, agent-c]
  optimized_chain: [agent-a, agent-c]  # or null if no optimization
  optimization_type: skip_redundant | merge_sequential | parallelize | cache_hit | none
  reason: "<explanation>"
  historical_matches: <count>
  confidence_delta: <expected improvement>
```

## Guardrails Summary

- Security agents (`devsecops-agent`) are NEVER skippable for production targets
- QA validation (`qa-validator`, `analyzer`) is NEVER skippable for complexity >= 3
- Cache TTL must be respected — stale cache = no optimization
- Orchestrator always has final authority over chain composition
- All optimizations are suggestions, not mandates
