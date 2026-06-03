# Intelligent Routing Decision Engine

> **Used by:** Super Orchestrator (Step 1 — after keyword detection, before plan construction)
> **Purpose:** Replace flat keyword-matching with multi-signal weighted scoring that investigates context before committing to a route.
> **Problem solved:** The orchestrator always routes the same way regardless of context — this engine forces it to INVESTIGATE before deciding.

---

## Why This Exists

Keyword matching alone produces incorrect routing when:
- A request matches multiple agents with similar confidence (e.g., "optimize my API" → performance-engineer? backend-engineer? code-reviewer?)
- The real intent requires a different agent than what keywords suggest (e.g., "fix my terraform" might need devsecops-agent if the issue is a security policy violation)
- The request is contextual — what's already in the repo determines the right route
- The same verb ("create", "fix", "improve") means different things in different contexts

---

## Multi-Signal Scoring Algorithm

For EVERY routing decision, compute a **Routing Score** per candidate agent:

```yaml
routing_score:
  formula: |
    score = (keyword_match × 0.25)
          + (intent_alignment × 0.30)
          + (context_relevance × 0.25)
          + (capability_fit × 0.20)
  
  signals:
    keyword_match:           # 0-100: How many keywords from routing-rules.md match?
      exact_match: 100
      partial_match: 60
      synonym_match: 40
      no_match: 0
    
    intent_alignment:        # 0-100: Does the agent's PRIMARY capability match the action?
      lookup: capability-matrix.md → Primary Capability column
      scoring:
        action_verb_matches_primary: 100
        action_verb_matches_secondary: 60
        action_verb_is_tangential: 20
        action_verb_contradicts_cannot_do: 0
    
    context_relevance:       # 0-100: Does the repo context support this agent?
      checks:
        - existing_artifacts_in_agent_domain: +30
        - recent_memory_involves_this_agent: +20
        - upstream_handoff_provides_required_fields: +25
        - no_related_artifacts_exist: +15 (creation scenario)
        - agent_was_recently_invoked_same_session: -10 (avoid loops)
    
    capability_fit:          # 0-100: Can this agent ACTUALLY produce what's needed?
      lookup: capability-matrix.md → "Cannot do" column
      scoring:
        can_produce_all_expected_outputs: 100
        can_produce_most_but_needs_downstream: 70
        cannot_produce_primary_output: 0
```

---

## Investigation Protocol (BEFORE routing)

The orchestrator MUST run this investigation for any request where:
- More than 1 agent has `keyword_match > 50`
- OR the highest keyword_match is < 80
- OR the request uses vague verbs ("fix", "improve", "help", "do")

### Investigation Steps:

```
1. EXTRACT intent signals:
   - action_verb: What does the user want to DO? (create, fix, review, optimize, deploy, design, migrate)
   - target_entity: WHAT is being acted upon? (API, database, pipeline, infrastructure, code, dashboard)
   - constraint_hint: Any quality attribute? (performance, security, cost, reliability, accessibility)
   - scope: How big? (single file, module, service, system, platform)

2. CHECK existing context:
   - What files/artifacts already exist in the target domain?
   - What was the last agent invoked in this session?
   - Is there an upstream handoff that constrains the route?
   - Does memory/state.json indicate an in-progress chain?

3. DISAMBIGUATE using capability-matrix.md:
   - For each candidate agent, check: Primary Capability, Secondary, Cannot Do
   - Apply the "Routing Decision" lookup tables (§ "Which Agent for Which Task?")
   - Check Agent Exclusivity Rules

4. SCORE all candidates:
   - Compute routing_score for each agent with keyword_match > 30
   - Rank by total weighted score
   - Select top-scoring agent(s)

5. VALIDATE selection:
   - Does the selected agent exist in agents/catalog/agents.yaml?
   - Is it NOT in the "Cannot do" column for the target task?
   - Is there no circular invocation risk?
   - Does confidence >= 70? (if not → enrich context and re-score)
```

---

## Decision Tree for Common Ambiguities

### When multiple agents match with similar scores:

```
IF score_diff(agent_1, agent_2) < 15:
  → Apply these tiebreakers in order:
  
  1. SPECIFICITY: Prefer the more specialized agent
     Example: "optimize database queries" → dba-agent (specific) over performance-engineer (general)
  
  2. PHASE: Prefer design-phase agents before implementation-phase
     Example: "create microservice" → api-designer (design) before backend-engineer (implement)
  
  3. RECENCY: If one agent just ran, prefer a DIFFERENT agent for the next step
     Exception: same-agent re-invocation is valid for phase:fix
  
  4. CHAIN PATTERN: Lookup chain-patterns.md for the standard pattern
     If a known pattern exists, follow it — don't improvise

  5. SPLIT: If truly equal and independent, mark as parallel_with
```

### When NO agent scores > 50:

```
IF max_score < 50:
  → Tier 2 escalation: semantic matching against agent descriptions in catalog
  → Tier 3 escalation: invoke planner sub-agent to classify
  → Tier 4 escalation: Dynamic Agent Creation (agents/shared/dynamic-agent-creation.md)
  
  NEVER respond with "I don't have an agent for that" without exhausting all 4 tiers.
```

---

## Routing Reasoning Log (MANDATORY)

Every routing decision MUST produce a reasoning log:

```yaml
routing_decision:
  request_analysis:
    action_verb: "optimize"
    target_entity: "database queries"
    constraint_hint: "performance"
    scope: "service-level"
  
  candidates_scored:
    - agent: dba-agent
      keyword_match: 85
      intent_alignment: 90     # Primary: query tuning
      context_relevance: 70    # Found .sql files and slow query logs
      capability_fit: 95       # Can produce optimized queries
      total_score: 85.5
      
    - agent: performance-engineer-agent
      keyword_match: 70
      intent_alignment: 60     # Secondary: DB profiling
      context_relevance: 50    # No load test config found
      capability_fit: 50       # Can identify issues but not fix DB directly
      total_score: 57.5
      
    - agent: backend-engineer-agent
      keyword_match: 30
      intent_alignment: 30     # Tangential: code patterns
      context_relevance: 40    # Has code files but not DB focus
      capability_fit: 30       # Cannot do: DB tuning
      total_score: 32.5
  
  selected: dba-agent
  reason: "Highest weighted score (85.5). Primary capability matches action_verb 'optimize' + target_entity 'database'. Existing .sql artifacts confirm context relevance."
  confidence: 86
  alternatives_rejected:
    - agent: performance-engineer-agent
      why: "Lower intent_alignment — perf-engineer profiles bottlenecks but dba-agent directly produces optimized queries"
```

---

## Context Investigation Checklist

Before finalizing routing, the orchestrator MUST check these:

| Check | How | Impact on routing |
|---|---|---|
| Existing artifacts in target domain | `glob` or `ls` the relevant domain folder | Determines create vs modify vs extend |
| Active session state | Read `memory/state.json` | May already be mid-chain — continue vs new chain |
| Recent memory | Scan `memories/repo/control-plane/` for similar past tasks | Reuse pattern if found |
| Upstream handoff | Check if previous agent produced handoff_data | Constrains downstream agent options |
| Agent availability | Verify agent exists in catalog + source_path exists | Prevent invocation of ghost agents |
| Policy constraints | Check which policies apply to target domain | May force inclusion of devsecops-agent |

---

## Adaptive Re-Routing

After each agent completes (returns `@result`), the orchestrator MUST re-evaluate:

```yaml
re_routing_triggers:
  - status: partial
    action: "Check if a DIFFERENT agent can complete the missing part"
    example: "infrastructure-agent couldn't add network policy → route to devsecops-agent"
    
  - unexpected_output_type:
    action: "If agent produced an artifact type not in the plan, re-evaluate chain"
    example: "backend-engineer produced an API spec → skip api-designer in downstream"
    
  - confidence_drop:
    threshold: "< 60 on @result"
    action: "Invoke prompt-optimizer-agent to enrich context, then retry"
    
  - new_domain_discovered:
    action: "Agent revealed need for another domain (e.g., found security issue) → add agent to remaining plan"
    example: "infra-agent found hardcoded secrets → add secrets-rotation-agent"
```

### When No Agent Can Handle the Gap

If re-routing discovers that NO existing agent has the required capability:

1. Check if the capability BELONGS to an existing agent's domain → **EVOLVE** (Mode 2)
2. If it's a completely new domain → **CREATE** new agent (Mode 1)
3. Protocol: `agents/shared/dynamic-agent-creation.md` (v2.0 — Agent Evolution Protocol)

This ensures the orchestrator is SELF-IMPROVING — it never permanently fails for a capability gap.

---

## Integration Point

This engine is invoked at **workflow.md Step 1** (Classify & Route).

The orchestrator MUST:
1. Run keyword match (existing behavior — fast first pass)
2. If ambiguity detected (multiple matches OR vague request) → run full scoring algorithm
3. Produce `routing_decision` with `reasoning_log`
4. Use selected agent(s) to build execution plan
5. After each step completes, run `re_routing_triggers` check

**Files that feed this engine:**
- `domains/control-plane/orchestrator/routing-rules.md` — keyword → agent mapping
- `agents/shared/capability-matrix.md` — what each agent can/cannot do
- `agents/shared/chain-patterns.md` — pre-validated execution chains
- `agents/shared/task-decomposition.md` — domain detection matrix
- `agents/catalog/agents.yaml` — full agent registry

---

## Anti-Patterns

- ❌ Routing based ONLY on keyword match without scoring intent alignment
- ❌ Always selecting the first keyword match without checking alternatives
- ❌ Routing to a "generic" agent when a specialist exists (e.g., using backend-engineer for GraphQL when graphql-agent exists)
- ❌ Not investigating repo context before routing (e.g., routing to "create" when the artifact already exists → should be "modify" or "extend")
- ❌ Repeating the same routing pattern for every request without adapting to complexity/scope
- ❌ Ignoring the "Cannot do" column — routing database optimization to performance-engineer instead of dba-agent
- ❌ Not re-routing after partial results when a better agent exists for the remaining work
