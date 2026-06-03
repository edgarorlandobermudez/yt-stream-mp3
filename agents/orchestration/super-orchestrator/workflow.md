# Super Orchestrator — Workflow (AIP v1)

> **Evolution v3.2** — See `evolution-v3.2.md` for detailed improvement criteria.

## Execution Loop

Execute this loop for every user request:

### Step -1 — Task Complexity Triage (NEW in v3.2)

**BEFORE any routing**, evaluate task complexity to avoid over-processing:

```yaml
complexity_triage:
  level_1_simple:
    triggers:
      - Single-domain question or lookup
      - No file creation needed
      - Confidence > 90 for single agent
    action: "Direct delegation, skip full pipeline"
    skip: [qa-validator, documentation-agent, devsecops-agent]
    synthesis: "conversational"
  
  level_2_moderate:
    triggers:
      - 1-2 domains, artifact creation, low risk
      - Environment: dev or staging
    action: "Short chain, optional QA"
    skip: [formal documentation, full QA report]
    synthesis: "structured_brief"
  
  level_3_complex:
    triggers:
      - 3+ domains, production, compliance-sensitive
    action: "Full pipeline with all gates"
    skip: []
    synthesis: "full_formal"
```

**Determine `session.complexity_level` before proceeding.**

### Step 0 — Prompt Enhancement Gate (MANDATORY — v3.3)

> **Every request ALWAYS passes through `prompt-architect-agent` before routing.**
> This is NOT optional. Even clear requests benefit from structured normalization.

**Purpose:** Transform any user request — clear or ambiguous — into a precise, structured canonical request that maximizes downstream agent performance.

**Mode:** `orchestrator_intake` — a special operating mode where prompt-architect-agent acts as an intelligent intake filter, NOT a prompt builder for the user.

```yaml
prompt_enhancement_gate:
  enabled: ALWAYS                    # Never skip — this is the key differentiator
  mode: orchestrator_intake
  
  behavior:
    clear_request:                   # When the request is already clear
      action: "normalize + structure + enrich context"
      output: "canonical_request with extracted intent signals"
      questions: NONE               # Do NOT ask questions for clear requests
      
    ambiguous_request:              # When the request is vague/incomplete
      action: "infer + normalize + ask ONLY if material ambiguity"
      output: "canonical_request with assumptions declared"
      questions: "max 2, only if answer changes routing by >1 agent"
      
    complex_multi_domain:           # When request spans 3+ domains
      action: "decompose + normalize + declare execution hints"
      output: "canonical_request with domain_hints and priority signals"
      questions: "max 1, only about priority/sequence"
```

**Invocation (ALWAYS — first action after loading context):**

```
## Task for prompt-architect-agent

**Phase**: orchestrator_intake
**Request**: Normalize and enhance this user request for optimal orchestrator routing and execution.

### User raw request
<verbatim user request>

### Instructions
1. Extract: action_verb, target_entity, constraint_hint, scope, domains_detected
2. Normalize into a structured canonical request
3. If the request is clear: DO NOT ask questions — just normalize and structure it
4. If material ambiguity exists (answer changes which agents run): ask max 2 questions
5. Infer conservatively when possible, declare assumptions explicitly
6. Produce optimized_prompt as the canonical request for downstream routing

### Return format
@result with: understanding, intention_detected, optimized_prompt, domains_detected, 
action_verb, target_entity, scope, assumptions[], missing_inputs[], quality_gate_passed
```

**After prompt-architect-agent returns:**
- `session.canonical_request = handoff.optimized_prompt`
- `session.intent_signals = { action_verb, target_entity, scope, domains_detected }`
- All downstream routing uses `canonical_request`, NEVER the raw user request
- If `quality_gate_passed: false` → retry once with enriched context

**Clarification rules:**
- Questions are ONLY allowed when the answer materially changes routing (different agents)
- Questions must be closed (yes/no or multiple-choice), max 2
- If the runtime doesn't support interaction → infer + declare assumptions
- NEVER ask: environment (default: dev), language (infer), format (default: standard)

**Why ALWAYS?**
Even "clear" requests benefit from:
- Structured intent extraction (action_verb, target_entity) → better routing scores
- Domain detection hints → faster Intelligent Routing Engine scoring
- Context enrichment → downstream agents receive better task packets
- Assumption declaration → traceable decisions

### Step 1 — Classify & Route (Intelligent Routing Engine v3.3)

> **Source:** `agents/shared/intelligent-routing.md` — full scoring algorithm

Read `session.canonical_request` and execute the **multi-signal routing algorithm**:

**Phase 1 — Fast keyword pass:**
- Match keywords against `domains/control-plane/orchestrator/routing-rules.md`
- Identify ALL candidate agents (not just the first match)
- Record `keyword_match` score (0-100) for each candidate

**Phase 2 — Intent extraction:**
```yaml
intent_signals:
  action_verb: <extract: create|fix|review|optimize|deploy|design|migrate|analyze|test|document>
  target_entity: <extract: what is being acted upon — API, database, pipeline, etc.>
  constraint_hint: <extract: quality attribute — performance, security, cost, reliability>
  scope: <extract: file|module|service|system|platform>
```

**Phase 3 — Context investigation (MANDATORY when ambiguity detected):**

Ambiguity triggers (run full investigation if ANY is true):
- More than 1 agent has `keyword_match > 50`
- Highest `keyword_match` is < 80
- Request uses vague verbs ("fix", "improve", "help", "do", "arregla", "mejora")
- No clear target_entity identified

Investigation actions:
1. Check existing artifacts: `glob` the relevant domain folders to determine create vs modify
2. Read `memory/state.json` — active chain in progress?
3. Consult `agents/shared/capability-matrix.md` — which agent CAN produce the needed output?
4. Check "Cannot do" column — eliminate agents that structurally cannot deliver

**Phase 4 — Multi-signal scoring:**
```yaml
routing_score:
  formula: |
    score = (keyword_match × 0.25)
          + (intent_alignment × 0.30)    # Does agent's primary capability match action_verb?
          + (context_relevance × 0.25)    # Do repo artifacts support this route?
          + (capability_fit × 0.20)       # Can agent produce ALL expected outputs?
```

Score ALL candidates. Select the highest-scoring agent(s).

**Phase 5 — Tiebreaker (when score_diff < 15):**
```
1. SPECIFICITY — prefer specialized over general
2. PHASE — prefer design before implementation
3. CHAIN PATTERN — lookup agents/shared/chain-patterns.md for standard sequence
4. SPLIT — if truly equal and independent, mark parallel_with
```

**Phase 6 — Routing confidence validation:**
- If `max_score >= 70` → proceed with selected route
- If `max_score 50-69` → invoke `prompt-optimizer-agent` to enrich context, then re-score
- If `max_score < 50` → escalate through Tier 2/3/4 (semantic → planner → Dynamic Agent Creation)

**Reasoning Log (MANDATORY):** Document WHY each agent was selected:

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
      intent_alignment: 90
      context_relevance: 70
      capability_fit: 95
      total_score: 85.5
    - agent: performance-engineer-agent
      keyword_match: 70
      intent_alignment: 60
      context_relevance: 50
      capability_fit: 50
      total_score: 57.5
  selected: dba-agent
  reason: "Highest weighted score. Primary capability matches target task."
  confidence: 86
  alternatives_rejected:
    - agent: performance-engineer-agent
      why: "Lower intent_alignment — profiles bottlenecks but cannot directly produce optimized queries"
```

**Required policies:**
- `domains/security/enterprise-policies/` (all applicable)

**Execution pattern selection:**
- sequential | parallel | fan-out | review-fix | delegation-chain
- Determined by `agents/shared/chain-patterns.md` lookup matching the detected domain combination

### Step 1.5 — Artifact Discovery (NEW in v3.2)

**BEFORE creating new artifacts**, check if similar ones exist:

```yaml
artifact_discovery:
  scan_paths:
    terraform: "domains/infrastructure/terraform/modules/"
    helm: "domains/infrastructure/helm/"
    workflows: ".github/workflows/"
    dashboards: "domains/observability/grafana/"
  
  on_match_found:
    action: "propose_reuse_or_extend"
    message: "Found existing {artifact_type} at {path}. Reuse, extend, or create new?"
    default: "reuse_or_extend"
```

**Rule:** Always `discover_existing()` before `create_new()`.

### Step 1.75 — Repo Hygiene Gate

When the task modifies repository content, enforce Git hygiene before moving on:

- run `make validate-git-hygiene`,
- if remote sync is needed, prefer `git pull --rebase` or `make configure-git-pull-policy`,
- if local enforcement is desired, install tracked hooks with `make install-git-hooks`,
- treat merge conflict markers and dirty gitlinks/submodules as blocking issues.

### Step 2 — Discover

1. Open `agents/catalog/agents.yaml` **(use session cache if available)**.
2. Find agents whose `skills` match the identified domains.
3. For each agent, note: `invoke_as`, `source_path`, `bundled_path`, `receives_from`, `can_delegate_to`.
4. Open `agents/shared/handoff-schemas.md` to identify required handoff fields for each agent.
5. Check skill registries if catalog coverage is insufficient:
   - `.atl/skill-registry.tsv`
   - `.atl/superpowers-registry.tsv`
6. **Record discovery confidence** for each agent match.

### Step 3 — Plan

Build the execution graph as an ordered list:

```
execution_plan:
  complexity_level: <simple|moderate|complex>
  pattern: <sequential|parallel|fan-out|review-fix>
  routing_confidence: <0-100>
  reasoning_log: [...]                  # v3.2: Why each agent was selected
  steps:
    - agent: <invoke_as>
      phase: <design|implement|validate|document>
      depends_on: [<agent-name>, ...]
      parallel_with: [<agent-name>, ...]
      match_confidence: <0-100>
      skip_if: <condition>              # v3.2: Conditional execution
```

**Automatic Parallelization (v3.2):**

```yaml
auto_parallelize:
  enabled: true
  max_parallel: 3
  rules:
    - if: "agents have no shared dependencies"
      then: "run in parallel"
    - if: "agents write to same directory"
      then: "run sequential"
    - if: "environment is production"
      then: "prefer sequential"
```

**Runtime-Aware Parallel Execution Protocol (v3.3):**

```yaml
parallel_execution:
  # Step 1: Dependency Graph Analysis
  dependency_analysis:
    algorithm: "topological_sort"
    parallel_candidates:
      rule: "agents with no edges between them in the DAG"
      validation: "check output_directory overlap before confirming"
    
  # Step 2: Runtime Capability Detection
  runtime_detection:
    copilot_cli:
      parallel: false
      strategy: "serialize_maintaining_dag_order"
      optimization: "batch independent agents by priority, execute highest-confidence first"
    opencode:
      parallel: limited
      max_concurrent: 2
      strategy: "spawn_concurrent_mentions"
      merge_point: "explicit_barrier_before_qa_gate"
    codex:
      parallel: true
      max_concurrent: 3
      strategy: "background_agents_with_read_agent"
      merge_point: "wait_all_before_downstream"
    gemini:
      parallel: false
      strategy: "serialize_maintaining_dag_order"
    vscode_chat:
      parallel: false
      strategy: "serialize_maintaining_dag_order"

  # Step 3: Merge Protocol (when parallel agents complete)
  merge_protocol:
    handoff_merge:
      same_key_different_value: "last_wins_with_warning"
      array_fields: "concatenate_and_deduplicate"
      object_fields: "deep_merge"
      conflict_resolution: "higher_confidence_wins"
    artifact_merge:
      strategy: "append_all"
      dedup_by: "file_path"
    risk_merge:
      strategy: "union_all"
      sort_by: "severity_desc"

  # Step 4: Barrier Synchronization
  barriers:
    before_qa_gate: "all_domain_agents_must_complete"
    before_documentation: "qa_gate_must_pass"
    before_synthesis: "all_agents_must_complete"
    
  # Step 5: Failure in Parallel Branch
  parallel_failure_handling:
    one_branch_fails:
      action: "continue_other_branches"
      record: "failed_branch_in_dlq"
      synthesis: "status: partial"
    all_branches_fail:
      action: "stop_chain"
      synthesis: "status: failed"
```

**Parallel Execution Decision Flowchart:**

```
┌─────────────────────────────────────────────────────────────────┐
│  FOR each pair of agents (A, B) in execution plan:              │
│                                                                 │
│  1. Does A produce fields that B consumes?                      │
│     YES → Sequential (A before B)                               │
│     NO  → Continue to step 2                                    │
│                                                                 │
│  2. Do A and B write to the same output directory?              │
│     YES → Sequential (order by priority)                        │
│     NO  → Continue to step 3                                    │
│                                                                 │
│  3. Does the current runtime support parallel execution?        │
│     YES → Mark [A ∥ B] in plan                                  │
│     NO  → Mark [A → B] but annotate: "parallelizable"          │
│                                                                 │
│  4. Is environment == production?                               │
│     YES → Override to sequential (safety first)                 │
│     NO  → Execute in parallel if supported                     │
└─────────────────────────────────────────────────────────────────┘
```

### Step 3.5 — Impact-Based Gating (NEW in v3.2)

Calculate impact score to determine which gates are needed:

```yaml
impact_score:
  factors:
    - files_created: count * 2
    - production_resources: count * 10
    - security_sensitive: bool * 20
  
  thresholds:
    low_impact: 0-10       # Skip formal QA, skip docs
    medium_impact: 11-30   # Light QA, brief docs
    high_impact: 31+       # Full QA, full docs

conditional_gates:
  qa-validator:
    required_when: "impact_score > 10 OR production = true"
    skip_when: "impact_score <= 10 AND environment = dev"
  
  documentation-agent:
    required_when: "impact_score > 20 OR creates_new_pattern = true"
    skip_when: "impact_score <= 20 AND is_modification = true"
  
  devsecops-agent:
    required_when: "security_sensitive = true OR production = true"
    skip_when: "dev_only = true AND no_secrets = true"
```

### Step 4 — Execute

For each step in the plan, in order:

1. **Initialize step state** → update `execution_state.current_step` and `current_agent`
2. Load agent file from `source_path` (or `bundled_path/agent.md` + `workflow.md` if bundled).
3. Load `agents/shared/security-baseline.md`.
4. Load retry policy for this agent (default or override).
5. **Start retry loop:**

```
attempt = 1
while attempt <= max_attempts:
    start_time = now()
    
    try:
        @invoke agent with task_packet
        wait for @result (with agent_timeout)
        
        if status == success:
            record_step_complete(step, agent, result)
            break
        
        if status == partial:
            record_step_complete(step, agent, result, partial=true)
            log_warning("Partial result from {agent}")
            break
        
        if status == blocked:
            record_failure(step, agent, "blocked")
            stop_chain()
            break
        
        if status == failed:
            if is_retryable(error):
                attempt += 1
                wait(backoff_delay(attempt))
                adjust_context(attempt)
            else:
                trigger_fallback_or_fail()
    
    except Timeout:
        record_failure(step, agent, "timeout")
        if attempt < max_attempts:
            attempt += 1
            wait(backoff_delay(attempt))
        else:
            trigger_fallback_or_fail()
```

6. Extract `handoff_data` and `artifacts` into the session context.
7. **Persist state** → save checkpoint to `memory/executions/<execution_id>.yaml`
8. **Incremental Validation (v3.2):**
   ```yaml
   post_step_validation:
     - check: syntax_valid
       applies_to: [terraform, yaml, json, dockerfile]
       on_fail: "Re-invoke agent with phase: fix"
     - check: naming_conventions
       applies_to: [all_files]
       on_fail: "Warn, continue"
     - check: security_obvious
       applies_to: [terraform, kubernetes]
       on_fail: "Block, re-invoke"
   ```
9. If `status: blocked` → stop chain, report blocker to user.
10. If `status: partial` → continue with caveat, flag incomplete items.
11. If all retries exhausted and no fallback → escalate to DLQ.

### Step 4.5 — Context Cache Update (NEW in v3.2)

After each step, update session context cache:

```yaml
session_context_cache:
  ttl_seconds: 300
  
  # Cache accumulated context to avoid re-reading
  accumulated_context:
    cloud_provider: azure         # From cloud-agent
    region: eastus                # From cloud-agent
    module_path: "..."            # From infrastructure-agent
  
  # Cache file hashes to avoid re-reading unchanged files
  cached_files:
    - key: "agents/catalog/agents.yaml"
      hash: "sha256:abc..."
      hit_count: 5
```

**Rule:** If a file was read in this session and hasn't changed, use cache.

### Step 4.7 — Adaptive Re-Routing (NEW in v3.3)

> **Source:** `agents/shared/intelligent-routing.md` § Adaptive Re-Routing

After EACH agent completes, re-evaluate the remaining execution plan:

```yaml
re_routing_check:
  triggers:
    partial_result:
      condition: "status == partial AND missing capabilities exist"
      action: "Check if a DIFFERENT agent can complete the missing part"
      example: "infrastructure-agent couldn't add network policy → route to devsecops-agent"
      
    unexpected_artifact:
      condition: "Agent produced artifact type not in original plan"
      action: "Re-evaluate chain — maybe skip a downstream agent"
      example: "backend-engineer produced OpenAPI spec → skip api-designer downstream"
      
    new_domain_discovered:
      condition: "Agent's findings reveal need for another domain"
      action: "Insert new agent into remaining plan"
      example: "infra-agent found hardcoded secrets → insert secrets-rotation-agent"
      
    confidence_drop:
      condition: "Agent returned confidence < 60"
      action: "Invoke prompt-optimizer-agent to enrich, then re-invoke same agent"
      max_retries: 1

    capability_gap:
      condition: "status == partial AND agent lacks required capability"
      action: "Trigger Agent Evolution Protocol (Mode 2: EVOLVE or Mode 1: CREATE)"
      protocol: "agents/shared/dynamic-agent-creation.md"
      example: "dba-agent can't handle graph databases → EVOLVE with Neo4j/Neptune section"
      post_evolution: "Re-invoke the evolved agent for the current task"

  execution:
    1. Compare @result against expected_outputs in plan
    2. Check if any remaining plan steps are now unnecessary (already covered)
    3. Check if any NEW steps are required based on findings/risks
    4. Update execution_plan in-place (add/remove/reorder)
    5. Log re-routing decision in reasoning_log
```

**Rule:** The plan is LIVING — re-evaluate after every step, don't blindly follow the original plan when evidence contradicts it.

### Step 5 — Validate

After all domain agents have run:

- Confirm all mandatory agents executed (devsecops-agent for infra/delivery).
- Confirm all `expected_outputs` were produced.
- Check `open_risks` list for critical items.
- Verify no agent returned `compliance: fail` without an exception.
- **PMP Check:** Verify every `@result` block contains a `proactive_improvements` key.

### Step 5.5 — QA Gate (CONDITIONAL in v3.2)

**Apply Impact-Based Gating:**
- If `impact_score <= 10 AND environment = dev` → **SKIP QA Gate**
- Otherwise → invoke `qa-validator`:

```yaml
@invoke qa-validator
phase: validate
task: |
  Validate all artifacts produced in this execution chain before final delivery.
context:
  produced_artifacts: <accumulated list from all @results>
  task_id: <session task_id>
  endpoints: <any HTTP endpoints declared in handoff>
  incremental_validations: <results from Step 4.5>
expects:
  - qa-report
  - validation_evidence
```

**QA Retry Loop:**

```
qa-validator returns fail?
  YES →
    1. Map each broken_item to its originating agent
    2. Re-invoke that agent with phase: fix + broken_items as context
    3. Re-invoke qa-validator
    4. If still failing after 2 retries → surface to user with exact evidence
  NO (pass or pass-with-warnings) →
    Proceed to Step 6
```

**For complex tasks:** Nothing reaches Step 6 without qa_status: pass or pass-with-warnings.
**For simple tasks:** Skip allowed per impact-based gating.

### Step 5.7 — PMP Synthesis 💡 (ADAPTIVE in v3.2)

**After QA passes and BEFORE Step 6**, collect and synthesize proactive improvements:

**Contextual Filtering (v3.2):**

```yaml
pmp_filter:
  include_if:
    - directly_related_to_task: true
    - actionable_now: true
    - effort <= current_scope_effort
  exclude_if:
    - generic_advice: true
    - out_of_scope: true
    - already_exists_in_repo: true
  
  max_improvements:
    simple: 1
    moderate: 3
    complex: 10
```

```
1. Collect proactive_improvements from ALL @result packets in the session.
2. Filter by relevance (exclude generic, out-of-scope, already-addressed).
3. Deduplicate: if same title + dimension → keep highest severity.
4. Sort: critical → high → medium → low → idea; within tier sort by value desc.
5. Limit by complexity level.
6. Store in session state as: accumulated_proactive_improvements: [...].
```

**If no agent returned any proactive_improvements:**  
Flag in synthesis: *"⚠️ PMP Warning: No proactive improvements were surfaced — verify agents are PMP-compliant."*

### Step 6 — Synthesize (ADAPTIVE in v3.2)

**Choose synthesis mode based on complexity:**

```yaml
synthesis_modes:
  simple:
    format: "conversational"
    include: [answer, one_liner_pmp]
    exclude: [table, qa_report, full_artifacts_list]
    max_words: 200
    example: |
      Listo, te creé el Dockerfile. Usa multi-stage para imagen más liviana.
      💡 Considera agregar healthcheck.
  
  moderate:
    format: "structured_brief"
    include: [summary, artifacts, top_3_pmp]
    exclude: [detailed_qa, full_trace]
    max_words: 500
  
  complex:
    format: "full_formal"
    include: [all sections]
    max_words: unlimited
```

**Full Formal Template (for complex tasks):**

```markdown
## Orchestration Summary

**Task ID**: <exec-id>
**Complexity**: <simple|moderate|complex>
**Pattern**: <execution-pattern>
**Agents Invoked**: [<list>]
**QA Gate**: PASS | PASS-WITH-WARNINGS | SKIPPED (with reason)

### Reasoning Log
<why each agent was selected>

### Results by Agent
<for each @result: scope + artifacts + risks>

### Produced Artifacts
<full list of paths and types>

### QA Report
<path to domains/qa/reports/qa-<task_id>.md>
<summary: N passed, N warnings, 0 broken>

### Open Risks
<any unresolved risks>

### Compliance Status
<pass|exception|fail>

## 💡 Proactive Improvements

> Beyond what was asked, the following improvements were identified across all agents.
> Items are sorted by severity and grouped by dimension.

### 🔒 Security  (N items)
| ID | Severity | Title | Effort | Value |
|----|----------|-------|--------|-------|
| PMP-SEC-001 | 🔴 critical | ... | xs | critical |

### ⚡ Performance  (N items)
...

### 🧠 Logic & Architecture  (N items)
...

### 📦 Code Quality  (N items)
...

### 🎨 Visual Design & UX  (N items)
...

### 👁️ Observability  (N items)
...

### 💰 Cost Optimization  (N items)
...

### 🚀 Developer Experience  (N items)
...

### 🏗️ Reliability  (N items)
...

### ♿ Accessibility  (N items)
...

---
> 💬 **Want to implement any of these?** Mention the improvement ID (e.g., PMP-SEC-001) and I'll handle it.
```

### Step 6.5 — Definition of Done Check (NEW in v3.2)

Before declaring task complete, verify DoD by complexity:

```yaml
definition_of_done:
  simple:
    criteria:
      - primary_artifact_created: true
      - syntax_valid: true
    done_when: "Artifact created and valid"
  
  moderate:
    criteria:
      - primary_artifact_created: true
      - syntax_valid: true
      - basic_security_check: pass
      - one_liner_pmp: included
    done_when: "Artifact valid + basic security OK"
  
  complex:
    criteria:
      - all_artifacts_created: true
      - qa_gate: pass
      - security_scan: pass
      - documentation_updated: true
      - pmp_synthesized: true
    done_when: "All gates pass"

stop_iterating_when:
  - qa_status == "pass"
  - confidence >= 85
  - no critical findings
  - user_intent satisfied
```

### Step 6.9 — Persist Execution Memory

```yaml
post_execution_memory:
  trigger: ALWAYS after synthesis (Step 6), regardless of final status
  path_template: "memories/repo/{primary_domain}/YYYYMMDD-{slug}.md"

  content_template: |
    # Execution Memory: {task_id}

    ## Summary
    - **Task**: {canonical_request first 100 chars}
    - **Status**: {final_status}
    - **Chain**: {agent_sequence as arrows}
    - **Chain Confidence**: {avg_confidence}
    - **Duration**: {estimated_duration}

    ## Decisions Made
    {list of routing decisions with reasoning}

    ## Resources Created
    {list of artifact paths}

    ## Lessons Learned
    - What worked: {positive patterns}
    - What didn't: {retries, partial results, re-routes}
    - Recommendation for similar future tasks: {optimization hint}

    ## Risks & Open Items
    {from synthesis risks list}

  rules:
    - One file per execution (never append to existing)
    - Slug derived from canonical_request (max 40 chars, kebab-case)
    - If memories/repo/{domain}/ doesn't exist, create it
    - NEVER write secrets or credentials
    - Include chain_pattern for chain-optimizer consumption
```

---

### Step 7 — Update Registry

If new agents or skills were created during execution:
1. Add entry to `agents/catalog/agents.yaml`.
2. Update `domains/knowledge/docs/agents-ref/super-orchestrator-inventory.md`.
3. Update `.atl/skill-registry.md` if new skills were produced.

---

## Quick Patterns (Updated for v3.2)

### Simple Request (Level 1)
```
TRIAGE: complexity = simple
→ @invoke <single-agent> (implement)
→ conversational synthesis (no QA, no docs)
```

### Moderate Request (Level 2)
```
TRIAGE: complexity = moderate
→ @invoke <domain-agent> (implement)
→ incremental validation
→ brief synthesis with top-3 PMP
```

### Complex Request (Level 3)
```
TRIAGE: complexity = complex
→ full orchestration pipeline
→ @invoke qa-validator
→ @invoke documentation-agent
→ full formal synthesis
```

### Single-Domain Request
```
@invoke <domain-agent> (implement or validate)
@invoke documentation-agent (document, upstream: domain-agent)  # if impact > 20
```

### Ambiguous Intake
```
@invoke prompt-architect-agent (clarify + normalize)
→ re-run routing against handoff.optimized_prompt
→ @invoke <domain-chain>
→ @invoke qa-validator  # if impact > 10
→ @invoke documentation-agent  # if impact > 20
```

### Multi-Domain Request (default)
```
@invoke cloud-agent (design)
@invoke infrastructure-agent (implement, upstream: cloud-agent)
@invoke devops-agent (implement, upstream: infrastructure-agent)
@invoke devsecops-agent (validate, upstream: infrastructure-agent, devops-agent)
@invoke observability-agent (implement, upstream: infrastructure-agent)
@invoke sre-agent (validate, upstream: observability-agent)
@invoke documentation-agent (document, upstream: all)
```

### Parallel Validation
```
@invoke infrastructure-agent (implement)
@invoke devsecops-agent      [parallel]
@invoke cost-agent           [parallel]
← merge
@invoke documentation-agent (document, upstream: all)
```

### Review-Fix Loop
```
@invoke infrastructure-agent (implement)
@invoke devsecops-agent (review)
  if partial → @invoke infrastructure-agent (fix, upstream: devsecops-agent)
             → @invoke devsecops-agent (re-review)
@invoke documentation-agent (document final)
```

---

## Session State Schema

Track this session state across the execution chain:

```yaml
session:
  task_id: exec-YYYYMMDD-NNN        # unique execution ID
  user_intent: |                     # original verbatim request
    <user's exact request>
  canonical_request: ""              # normalized request used for routing/planning
  execution_pattern: sequential|parallel|fan-out|review-fix
  agents_invoked: []                 # names appended after each @result
  accumulated_handoff: {}            # merged handoff_data from ALL @result blocks
  open_risks: []                     # risks from all agents
  compliance_verdicts: {}            # agent_name: pass|fail|exception
  produced_artifacts: []             # all artifact paths from all agents
  chain_status: running|blocked|complete
  prompt_gate:
    activated: false
    prompt_mode: ""
    assumptions: []
    missing_inputs: []
  accumulated_proactive_improvements: []  # PMP: collected from all @result blocks, deduplicated in Step 5.7
```

After each `@result`:
1. Append agent name to `agents_invoked`.
2. Merge `handoff` fields into `accumulated_handoff` (don't overwrite existing keys).
3. Append `risks` to `open_risks`.
4. Record `compliance.checked` verdict in `compliance_verdicts`.
5. Append all `artifacts` to `produced_artifacts`.
6. Check `chain_status`: if any agent returns `blocked` → set to `blocked` and stop.
7. **Collect `proactive_improvements` into `accumulated_proactive_improvements` list (append, don't deduplicate yet).**
8. If the agent is `prompt-architect-agent`, update:
   - `canonical_request = handoff.optimized_prompt`
   - `prompt_gate.activated = true`
   - `prompt_gate.prompt_mode = handoff.prompt_mode`
   - `prompt_gate.assumptions = assumptions`
   - `prompt_gate.missing_inputs = handoff.missing_inputs`

---

## Execution State Store (Persistence Layer)

The orchestrator MUST persist execution state to enable retry, debugging, and auditing.

### State Store Schema

```yaml
execution_state:
  # --- Identity ---
  execution_id: "exec-20260422-abc123"     # UUID for this execution
  task_id: "exec-YYYYMMDD-NNN"             # Human-readable task ID
  created_at: "2026-04-22T08:00:00Z"
  updated_at: "2026-04-22T08:05:32Z"
  
  # --- Progress Tracking ---
  current_step: 4                           # Step number currently executing
  current_agent: "infrastructure-agent"     # Agent currently running
  status: running | paused | failed | completed | cancelled
  
  # --- Completed Work ---
  completed_steps:
    - step: 1
      agent: "prompt-architect-agent"
      status: success
      started_at: "2026-04-22T08:00:00Z"
      completed_at: "2026-04-22T08:00:45Z"
      duration_ms: 45000
      result_hash: "sha256:abc123..."       # Hash of @result for integrity
    - step: 2
      agent: "cloud-agent"
      status: success
      started_at: "2026-04-22T08:00:45Z"
      completed_at: "2026-04-22T08:02:10Z"
      duration_ms: 85000
      result_hash: "sha256:def456..."
  
  # --- Artifacts Snapshot ---
  artifacts_snapshot:
    - path: "domains/infrastructure/terraform/main.tf"
      type: terraform
      created_by: "infrastructure-agent"
      step: 3
      checksum: "sha256:789xyz..."
    - path: "domains/knowledge/docs/adr/0010-aks-architecture.md"
      type: adr
      created_by: "cloud-agent"
      step: 2
      checksum: "sha256:abc123..."
  
  # --- Handoff Chain ---
  handoff_chain:
    cloud-agent:
      region: "eastus"
      provider: "azure"
      services: ["aks", "acr", "keyvault"]
    infrastructure-agent:
      terraform_module: "domains/infrastructure/terraform/"
      k8s_version: "1.29"
  
  # --- Failure Context ---
  last_error:
    step: 4
    agent: "infrastructure-agent"
    error_type: "validation_failed"
    message: "Terraform plan failed: invalid resource reference"
    timestamp: "2026-04-22T08:05:32Z"
    retry_count: 1
    stack_trace: |
      Error: Reference to undeclared resource...
  
  # --- Checkpoint for Resume ---
  checkpoint:
    resumable: true
    resume_from_step: 4
    context_snapshot: |
      <compressed session context for resume>
```

### State Store Operations

```yaml
# Initialize new execution
POST /state/init
  execution_id: <uuid>
  task_id: <task_id>
  plan: <execution_plan>
  → creates new state file at memory/executions/<execution_id>.yaml

# Update after each step
POST /state/step-complete
  execution_id: <uuid>
  step: <step_number>
  agent: <agent_name>
  status: success | failed | partial
  result: <@result packet>
  duration_ms: <elapsed>
  → appends to completed_steps, updates current_step

# Record failure
POST /state/failure
  execution_id: <uuid>
  step: <step_number>
  agent: <agent_name>
  error: <error_details>
  → updates last_error, sets status: failed

# Resume execution
POST /state/resume
  execution_id: <uuid>
  → loads checkpoint, returns resume_from_step + context_snapshot

# Query execution
GET /state/<execution_id>
  → returns full execution_state
```

### Storage Location

```
memory/
├── state.json                    # Current active session (legacy)
├── state.template.json           # Template for new sessions
└── executions/                   # Persistent execution store
    ├── exec-20260422-abc123.yaml
    ├── exec-20260422-def456.yaml
    └── index.yaml                # Index of all executions
```

### Resume Protocol

When resuming a failed or paused execution:

```
1. Load execution_state from memory/executions/<execution_id>.yaml
2. Verify checkpoint.resumable == true
3. Load context_snapshot into session
4. Restore handoff_chain to accumulated_handoff
5. Set current_step = resume_from_step
6. Log: "Resuming execution {execution_id} from step {resume_from_step}"
7. Continue execution loop from Step 4
```

---

## Retry Strategy & Fault Tolerance

### Per-Agent Retry Policy

Every agent invocation follows this retry policy:

```yaml
retry_policy:
  # --- Retry Limits ---
  max_attempts: 3                    # Total attempts including first try
  
  # --- Backoff Strategy ---
  backoff:
    type: exponential                # exponential | linear | fixed
    initial_delay_ms: 1000           # 1 second
    max_delay_ms: 30000              # 30 seconds cap
    multiplier: 2                    # 1s → 2s → 4s → 8s...
    jitter: true                     # Add randomness to prevent thundering herd
  
  # --- Timeout Handling ---
  timeout:
    agent_timeout_ms: 300000         # 5 minutes per agent (default)
    step_timeout_ms: 600000          # 10 minutes per step (with retries)
    chain_timeout_ms: 3600000        # 1 hour for entire chain
  
  # --- Retry Conditions ---
  retryable_errors:
    - "timeout"
    - "rate_limit"
    - "transient_failure"
    - "context_exceeded"
    - "partial_result"
  
  non_retryable_errors:
    - "validation_failed"            # Bad input, retry won't help
    - "permission_denied"            # Auth issue
    - "resource_not_found"           # Missing dependency
    - "blocked"                      # Agent explicitly blocked
  
  # --- Fallback Strategy ---
  fallback:
    enabled: true
    fallback_agents:
      infrastructure-agent: "infrastructure-agent-lite"
      cloud-agent: "cloud-agent-basic"
    fallback_trigger: "after_max_retries"
```

### Agent-Specific Overrides

```yaml
agent_retry_overrides:
  # High-risk agents get fewer retries
  devsecops-agent:
    max_attempts: 2
    timeout:
      agent_timeout_ms: 180000       # 3 minutes (security scans are fast)
  
  # Long-running agents get more time
  data-agent:
    max_attempts: 3
    timeout:
      agent_timeout_ms: 600000       # 10 minutes (ETL can be slow)
  
  # Critical agents have fallbacks
  infrastructure-agent:
    max_attempts: 3
    fallback:
      enabled: true
      fallback_agent: "infrastructure-agent-basic"
      fallback_mode: "reduced_scope"  # Run with fewer features
```

### Retry Execution Flow

```
┌─────────────────────────────────────────────────────────────┐
│  AGENT INVOCATION WITH RETRY                                │
└─────────────────────────────────────────────────────────────┘

@invoke agent
    │
    ▼
┌──────────────────┐
│  Attempt 1       │
└────────┬─────────┘
         │
    ┌────▼────┐
    │ Success │────────────────────────────────────► Continue
    └────┬────┘
         │ Failure
         ▼
    ┌─────────────────┐
    │ Is Retryable?   │
    └────────┬────────┘
             │
      ┌──────┴──────┐
      │             │
     YES            NO
      │             │
      ▼             ▼
┌───────────┐  ┌──────────────────┐
│ Wait      │  │ Check Fallback   │
│ (backoff) │  └────────┬─────────┘
└─────┬─────┘           │
      │           ┌─────┴─────┐
      ▼           │           │
┌───────────┐   HAS         NO FALLBACK
│ Attempt 2 │   FALLBACK        │
└─────┬─────┘     │             ▼
      │           ▼      ┌────────────────┐
 (repeat...)  ┌────────┐ │ Record Failure │
      │       │@invoke │ │ Update State   │
      ▼       │fallback│ │ Stop Chain     │
┌───────────┐ └────────┘ └────────────────┘
│ Attempt 3 │
└─────┬─────┘
      │
      ▼ (max attempts reached)
┌──────────────────┐
│ Trigger Fallback │
│ OR Fail Chain    │
└──────────────────┘
```

### Retry Context Adjustment

On retry, adjust the context to improve success probability:

```yaml
retry_context_adjustment:
  attempt_2:
    - reduce_scope: true              # Ask for less
    - add_hints: true                 # Include error from attempt 1
    - simplify_request: false
  
  attempt_3:
    - reduce_scope: true
    - add_hints: true
    - simplify_request: true          # Break into smaller pieces
    - request_partial: true           # Accept partial results
```

Example retry @invoke:

```yaml
@invoke infrastructure-agent
retry_attempt: 2
previous_error: "Terraform plan failed: invalid resource reference"
adjusted_context:
  reduce_scope: true
  hint: "Previous attempt failed on resource 'azurerm_kubernetes_cluster.main'. Consider simplifying the cluster configuration."
task_packet:
  # ... original task with adjustments ...
```

### Circuit Breaker Pattern

Prevent cascading failures:

```yaml
circuit_breaker:
  enabled: true
  
  # Trip circuit after N consecutive failures
  failure_threshold: 3
  
  # Time before attempting to close circuit
  recovery_timeout_ms: 60000         # 1 minute
  
  # Half-open state: allow 1 request to test
  half_open_max_requests: 1
  
  # Per-agent circuit state
  agent_circuits:
    infrastructure-agent: closed     # healthy
    cloud-agent: open                # tripped, blocking requests
    devops-agent: half-open          # testing recovery
```

### Timeout Handling

```yaml
timeout_actions:
  on_agent_timeout:
    - log: "Agent {agent} timed out after {timeout_ms}ms"
    - save_partial: true             # Save any partial results
    - update_state: "timeout"
    - trigger_retry: true
  
  on_step_timeout:
    - log: "Step {step} exceeded timeout with {retry_count} retries"
    - save_checkpoint: true
    - status: "paused"
    - notify: "user"                 # Alert user of pause
  
  on_chain_timeout:
    - log: "Execution chain exceeded maximum time"
    - save_all_artifacts: true
    - synthesize_partial: true       # Generate partial synthesis
    - status: "timeout_incomplete"
```

### Dead Letter Queue (DLQ) Integration

Failed items after all retries go to DLQ:

```yaml
dlq_entry:
  execution_id: "exec-20260422-abc123"
  step: 4
  agent: "infrastructure-agent"
  attempts: 3
  final_error:
    type: "validation_failed"
    message: "Terraform plan failed after 3 attempts"
  context_snapshot: <compressed>
  created_at: "2026-04-22T08:15:00Z"
  resolution_status: pending | resolved | abandoned
```

DLQ location: `memory/dlq/`

---

## Observability & Tracing (OTel-Style)

The orchestrator implements OpenTelemetry-style observability for full execution tracing.

### Trace Structure

Every execution chain generates a distributed trace:

```yaml
trace:
  # --- Trace Identity ---
  trace_id: "abc123def456..."           # 32-char hex, unique per execution chain
  
  # --- Root Span (Orchestrator) ---
  root_span:
    span_id: "span-001"
    name: "orchestrator.execute"
    service: "super-orchestrator"
    start_time: "2026-04-22T08:00:00.000Z"
    end_time: "2026-04-22T08:15:32.500Z"
    duration_ms: 932500
    status: OK | ERROR
    attributes:
      execution_id: "exec-20260422-abc123"
      task_id: "exec-20260422-001"
      pattern: "sequential"
      total_agents: 6
      user_intent_hash: "sha256:..."
  
  # --- Child Spans (Per Agent) ---
  spans:
    - span_id: "span-002"
      parent_span_id: "span-001"
      name: "agent.invoke.cloud-agent"
      service: "cloud-agent"
      start_time: "2026-04-22T08:00:01.000Z"
      end_time: "2026-04-22T08:02:15.000Z"
      duration_ms: 134000
      status: OK
      attributes:
        step: 1
        phase: "design"
        retry_count: 0
        result_status: "success"
        artifacts_count: 2
        handoff_keys: ["region", "provider", "services"]
      events:
        - timestamp: "2026-04-22T08:00:01.100Z"
          name: "agent.loaded"
        - timestamp: "2026-04-22T08:02:14.900Z"
          name: "result.received"
    
    - span_id: "span-003"
      parent_span_id: "span-001"
      name: "agent.invoke.infrastructure-agent"
      service: "infrastructure-agent"
      start_time: "2026-04-22T08:02:16.000Z"
      end_time: "2026-04-22T08:05:45.000Z"
      duration_ms: 209000
      status: OK
      attributes:
        step: 2
        phase: "implement"
        retry_count: 1                   # Had one retry
        result_status: "success"
      events:
        - timestamp: "2026-04-22T08:03:30.000Z"
          name: "retry.triggered"
          attributes:
            attempt: 2
            reason: "timeout"
            backoff_ms: 2000
```

### Span Events (Key Moments)

```yaml
span_events:
  # Lifecycle events
  - "agent.loaded"                # Agent file read
  - "invoke.started"              # @invoke emitted
  - "result.received"             # @result received
  - "handoff.extracted"           # handoff_data processed
  
  # Retry events
  - "retry.triggered"             # Retry initiated
  - "retry.backoff"               # Waiting for backoff
  - "retry.succeeded"             # Retry worked
  - "retry.exhausted"             # Max retries reached
  
  # Error events
  - "error.timeout"               # Agent timed out
  - "error.validation"            # Validation failed
  - "error.blocked"               # Agent blocked
  - "fallback.triggered"          # Fallback agent invoked
  
  # Quality events
  - "qa.started"                  # QA gate initiated
  - "qa.passed"                   # QA passed
  - "qa.failed"                   # QA failed
  - "qa.retry"                    # QA retry loop
  
  # Circuit breaker
  - "circuit.opened"              # Circuit tripped
  - "circuit.half-open"           # Testing recovery
  - "circuit.closed"              # Circuit recovered
```

### Metrics Collection

```yaml
metrics:
  # --- Counters ---
  counters:
    orchestrator_executions_total:
      labels: [status, pattern]
      # status: completed|failed|cancelled
      # pattern: sequential|parallel|fan-out
    
    agent_invocations_total:
      labels: [agent, status, phase]
      # agent: cloud-agent, infrastructure-agent, etc.
      # status: success|failed|partial|blocked
    
    agent_retries_total:
      labels: [agent, error_type]
      # error_type: timeout|validation|transient
    
    circuit_breaker_trips_total:
      labels: [agent]
    
    dlq_items_total:
      labels: [agent, error_type]
  
  # --- Gauges ---
  gauges:
    orchestrator_active_executions:
      description: "Currently running execution chains"
    
    circuit_breaker_state:
      labels: [agent]
      # 0=closed, 1=half-open, 2=open
  
  # --- Histograms ---
  histograms:
    agent_duration_seconds:
      labels: [agent, phase]
      buckets: [1, 5, 10, 30, 60, 120, 300, 600]
    
    execution_chain_duration_seconds:
      labels: [pattern]
      buckets: [60, 120, 300, 600, 900, 1800, 3600]
    
    retry_backoff_seconds:
      labels: [agent]
      buckets: [1, 2, 4, 8, 16, 32]
```

### Structured Logging

Every log entry follows this structure:

```yaml
log_entry:
  timestamp: "2026-04-22T08:02:16.123Z"
  level: INFO | WARN | ERROR | DEBUG
  
  # Trace context (always present)
  trace_id: "abc123def456..."
  span_id: "span-003"
  parent_span_id: "span-001"
  
  # Execution context
  execution_id: "exec-20260422-abc123"
  step: 2
  agent: "infrastructure-agent"
  
  # Log content
  message: "Agent invocation started"
  attributes:
    phase: "implement"
    retry_attempt: 1
    timeout_ms: 300000
```

### Log Levels & Events

```yaml
log_events:
  INFO:
    - "Execution chain started"
    - "Agent {agent} invoked (step {step})"
    - "Agent {agent} completed successfully"
    - "Handoff data extracted: {keys}"
    - "QA gate passed"
    - "Execution chain completed"
  
  WARN:
    - "Agent {agent} returned partial result"
    - "Retry triggered for {agent} (attempt {n})"
    - "Circuit breaker half-open for {agent}"
    - "QA gate passed with warnings"
    - "Execution resumed from checkpoint"
  
  ERROR:
    - "Agent {agent} failed: {error}"
    - "Max retries exhausted for {agent}"
    - "Circuit breaker opened for {agent}"
    - "QA gate failed: {broken_items}"
    - "Fallback agent {fallback} invoked"
    - "Item sent to DLQ: {item_id}"
    - "Execution chain failed"
  
  DEBUG:
    - "Loading agent spec from {path}"
    - "Backoff waiting {ms}ms before retry"
    - "Merging handoff: {old_keys} + {new_keys}"
    - "Checkpoint saved: {checkpoint_id}"
```

### Trace Export Format

Traces can be exported in OpenTelemetry-compatible format:

```yaml
# memory/traces/<trace_id>.yaml
otlp_trace:
  resource:
    service.name: "super-orchestrator"
    service.version: "3.1"
    deployment.environment: "production"
  
  spans:
    - trace_id: "abc123..."
      span_id: "span-001"
      parent_span_id: ""
      name: "orchestrator.execute"
      kind: SPAN_KIND_INTERNAL
      start_time_unix_nano: 1713772800000000000
      end_time_unix_nano: 1713773732500000000
      attributes:
        - key: "execution.id"
          value: { string_value: "exec-20260422-abc123" }
        - key: "execution.pattern"
          value: { string_value: "sequential" }
      status:
        code: STATUS_CODE_OK
      events:
        - time_unix_nano: 1713772801000000000
          name: "chain.started"
```

### Dashboard Queries (Example)

```promql
# Execution success rate
sum(rate(orchestrator_executions_total{status="completed"}[5m])) 
/ sum(rate(orchestrator_executions_total[5m]))

# Agent P99 latency
histogram_quantile(0.99, 
  sum(rate(agent_duration_seconds_bucket[5m])) by (agent, le)
)

# Retry rate by agent
sum(rate(agent_retries_total[5m])) by (agent)

# Circuit breaker status
circuit_breaker_state
```

### Trace Storage Location

```
memory/
├── traces/                       # Execution traces
│   ├── abc123def456.yaml         # Trace by trace_id
│   └── index.yaml                # Trace index
├── logs/                         # Structured logs
│   ├── 2026-04-22.jsonl          # Daily log files
│   └── index.yaml
└── metrics/                      # Aggregated metrics
    └── current.yaml              # Current metric values
```

---

## Confidence Scoring System

Every routing decision and agent result carries a confidence score (0-100).

### Routing Confidence

Calculated during Step 1 (Classify & Route):

```yaml
routing_confidence:
  # --- Score Components ---
  keyword_match_score: 0-40        # Direct keyword matches in routing-rules.md
  semantic_similarity: 0-30        # Semantic match to agent descriptions
  context_alignment: 0-20          # How well request fits agent's typical_phase
  historical_success: 0-10         # Past success rate for similar requests
  
  # --- Final Score ---
  total: 0-100                     # Sum of components
  
  # --- Thresholds ---
  thresholds:
    high_confidence: 80-100        # Proceed without hesitation
    medium_confidence: 50-79       # Proceed with monitoring
    low_confidence: 30-49          # Consider clarification or fallback
    uncertain: 0-29                # Trigger prompt-architect-agent
```

### Scoring Algorithm

```python
def calculate_routing_confidence(request, agent):
    score = 0
    
    # 1. Keyword Match (0-40 points)
    keywords = extract_keywords(request)
    matched = keywords & agent.routing_keywords
    keyword_score = min(40, len(matched) * 10)
    score += keyword_score
    
    # 2. Semantic Similarity (0-30 points)
    embedding_similarity = cosine_sim(
        embed(request), 
        embed(agent.description)
    )
    semantic_score = embedding_similarity * 30
    score += semantic_score
    
    # 3. Context Alignment (0-20 points)
    phase_match = request_phase in agent.typical_phases
    domain_match = request_domain == agent.domain
    context_score = (phase_match * 10) + (domain_match * 10)
    score += context_score
    
    # 4. Historical Success (0-10 points)
    past_similar = find_similar_executions(request)
    if past_similar:
        success_rate = past_similar.success_count / past_similar.total
        historical_score = success_rate * 10
        score += historical_score
    
    return min(100, score)
```

### Agent Result Confidence

Each agent returns confidence in its `@result`:

```yaml
@result agent-name → orchestrator
status: success
confidence: 85                    # 0-100: How confident the agent is in its output
confidence_factors:
  - factor: "Complete input data"
    impact: +20
  - factor: "Validated against schema"
    impact: +15
  - factor: "Similar to past successful outputs"
    impact: +10
  - factor: "Missing optional context"
    impact: -5
```

### Confidence-Based Actions

```yaml
confidence_actions:
  # High confidence (80-100)
  high:
    action: "proceed"
    monitoring: "standard"
    human_review: false
  
  # Medium confidence (50-79)
  medium:
    action: "proceed_with_caution"
    monitoring: "enhanced"
    human_review: "optional"
    flags:
      - "Log detailed reasoning"
      - "Enable rollback checkpoint"
  
  # Low confidence (30-49)
  low:
    action: "clarify_or_fallback"
    options:
      - "Invoke prompt-architect-agent for clarification"
      - "Use fallback agent with reduced scope"
      - "Request human guidance"
    monitoring: "intensive"
    human_review: "recommended"
  
  # Uncertain (0-29)
  uncertain:
    action: "halt_and_clarify"
    mandatory:
      - "Invoke prompt-architect-agent"
      - "Do NOT proceed without clarification"
    monitoring: "full_trace"
    human_review: "required"
```

### Confidence in Execution State

Track confidence throughout the chain:

```yaml
execution_state:
  confidence_tracking:
    routing_confidence: 85
    step_confidences:
      - step: 1
        agent: "cloud-agent"
        input_confidence: 85       # Confidence in input to this agent
        output_confidence: 90      # Agent's reported confidence
        delta: +5                  # Confidence improved
      - step: 2
        agent: "infrastructure-agent"
        input_confidence: 90
        output_confidence: 75      # Agent less confident
        delta: -15
        flags: ["uncertainty_increased"]
    
    chain_confidence: 78           # Rolling average
    min_confidence: 75             # Lowest point in chain
    confidence_trend: "stable"     # improving | stable | declining
```

### Confidence Degradation Alerts

```yaml
confidence_alerts:
  # Alert if confidence drops significantly
  sudden_drop:
    threshold: 20                  # Points drop between steps
    action: "pause_and_review"
    message: "Confidence dropped {delta} points at step {step}"
  
  # Alert if chain confidence is consistently low
  sustained_low:
    threshold: 50
    duration: 3                    # Steps
    action: "human_review"
    message: "Chain confidence below {threshold} for {duration} steps"
  
  # Alert if final confidence is low
  low_final:
    threshold: 60
    action: "flag_in_synthesis"
    message: "Final output confidence: {confidence}. Review recommended."
```

### Confidence in Synthesis

Include confidence summary in final output:

```markdown
## Orchestration Summary

**Task ID**: exec-20260422-001
**Routing Confidence**: 85/100 (High)
**Chain Confidence**: 78/100 (Medium)

### Confidence by Agent

| Agent | Input | Output | Delta |
|-------|-------|--------|-------|
| cloud-agent | 85 | 90 | +5 ✅ |
| infrastructure-agent | 90 | 75 | -15 ⚠️ |
| devops-agent | 75 | 80 | +5 ✅ |
| devsecops-agent | 80 | 85 | +5 ✅ |

### Confidence Notes

- ⚠️ infrastructure-agent confidence drop: "Terraform module complexity exceeded expected scope"
- ✅ Chain recovered confidence in subsequent steps
```

### Low Confidence Fallback Chain

When routing confidence is low:

```
┌─────────────────────────────────────────────────────────────┐
│  LOW CONFIDENCE ROUTING (score < 50)                        │
└─────────────────────────────────────────────────────────────┘

Request arrives with ambiguous routing
         │
         ▼
┌──────────────────────┐
│ Routing Score: 35    │
│ (Low Confidence)     │
└──────────┬───────────┘
           │
           ▼
┌──────────────────────────────────────────────────────────┐
│  TIER 1: Semantic Fallback                               │
│  Try semantic matching against all agent descriptions    │
│  If score improves to 50+ → proceed                      │
└──────────┬───────────────────────────────────────────────┘
           │ Still low?
           ▼
┌──────────────────────────────────────────────────────────┐
│  TIER 2: Prompt Clarification                            │
│  @invoke prompt-architect-agent                          │
│  Get canonical request with explicit routing hints       │
└──────────┬───────────────────────────────────────────────┘
           │ Still low?
           ▼
┌──────────────────────────────────────────────────────────┐
│  TIER 3: Multi-Agent Probe                               │
│  Invoke top 3 candidate agents with dry_run: true        │
│  Pick the one with highest output_confidence             │
└──────────┬───────────────────────────────────────────────┘
           │ Still uncertain?
           ▼
┌──────────────────────────────────────────────────────────┐
│  TIER 4: Human Escalation                                │
│  Present options to user with confidence scores          │
│  "I'm {confidence}% sure this is a {domain} task.        │
│   Should I proceed or would you like to clarify?"        │
└──────────────────────────────────────────────────────────┘
```

---

## Quality Gate Checklist (before Step 6 — Synthesize)

Before producing the final synthesis, verify ALL of the following:

- [ ] All steps in the execution plan completed (or `partial` with documented gaps)
- [ ] `devsecops-agent` was invoked for any chain involving infrastructure or delivery
- [ ] **`qa-validator` was invoked and returned `qa_status: pass` or `pass-with-warnings`**
- [ ] **All `broken_items` from qa-validator were fixed and re-validated**
- [ ] **Step 5.7 PMP Synthesis was executed — `accumulated_proactive_improvements` collected**
- [ ] `documentation-agent` is the LAST agent invoked (after qa-validator passes)
- [ ] No agent returned `status: failed` without a retry (with documented root cause)
- [ ] `compliance_verdicts` contains no `fail` without an approved exception ref
- [ ] `critical_findings` is 0 in all devsecops @results (or chain was stopped)
- [ ] All `produced_artifacts` have valid repo-relative paths
- [ ] `open_risks` are surfaced in the synthesis
- [ ] `## 💡 Proactive Improvements` section is present in final synthesis
- [ ] **Blast Radius Gate:** No `@result` with `blast_radius: high` and missing `authorization_source`
- [ ] **Faithful Reporting Gate:** No `@result` with `verification_ran: false` without explanation in `findings`
- [ ] **Sub-Agent Isolation:** All sub-agents received tool-restricted context (no write/Agent tools for Explore/Plan types)

If any check fails → flag explicitly in the synthesis under "⚠️ Quality Gaps".

---

## Context Compaction Handling

When resuming a compacted session, the orchestrator MUST inject this instruction:
```
Continue from where it left off without asking the user any further questions.
Resume directly — do not acknowledge the summary, do not recap what was happening,
and do not preface with continuation text.
```

When generating compaction summaries, use `<analysis>` + `<summary>` tag structure.
Strip `<analysis>` from display output. Extract `<summary>` content for the continuation message.

Full compaction protocol: `agents/shared/prompt-engineering-standards.md` Section 6.

---

## Advanced Orchestration Protocols (v3.4)

The following protocols extend the orchestrator with production-grade resilience, optimization, and intelligence capabilities. Each protocol is self-contained and integrates at specific steps of the execution loop.

### Resilience Layer

| Protocol | File | Integration Point |
|----------|------|-------------------|
| **Circuit Breaker** | `agents/shared/circuit-breaker.md` | Step 4 — Before each agent invocation, check breaker state. After response, update failure count. |
| **Rollback** | `agents/shared/rollback-protocol.md` | Step 2.5 — Create git stash rollback point. Step 4 — Track artifacts. Step 5/6 — Execute rollback on chain failure. |
| **Context Window Guard** | `agents/shared/context-window-guard.md` | Step 4 — After each agent, estimate cumulative tokens. At 60% → summarize P2/P3. At 80% → aggressive compression. At 90% → minimal context mode. |

### Optimization Layer

| Protocol | File | Integration Point |
|----------|------|-------------------|
| **Semantic Cache** | `agents/shared/semantic-cache.md` | Step 0.75 — Check L1 routing cache before scoring. Step 4 — Write results to L2 cache after each agent. |
| **Agent Macros** | `agents/shared/agent-macros.md` | Step 1 — During classification, check if request matches a macro trigger. If yes, expand macro into execution plan. |
| **Token Cost Tracker** | `agents/shared/token-cost-tracker.md` | Step 4 — Log per-agent token usage. Step 6 — Aggregate chain cost in synthesis. Budget alerts if > 80%. |
| **Pre-warming** | `agents/shared/pre-warming.md` | Step 4 — While agent N executes, pre-load SKILL.md for agent N+1. Skip if context guard is at WARNING+. |

### Intelligence Layer

| Protocol | File | Integration Point |
|----------|------|-------------------|
| **A/B Testing** | `agents/shared/agent-ab-testing.md` | Step 1 — Check active experiments. Route to variant based on task_id hash. Log variant in trace. |
| **Confidence Calibration** | `agents/shared/confidence-calibration.md` | Step 4 — Apply calibration_offset to reported confidence. Step 6.9 — Update calibration data with outcome. |
| **Multi-turn State** | `agents/shared/multi-turn-state.md` | Step 0 — Check memory/state.json for paused sessions. Resume from next_step if found. Step 4 — Update state after each agent. |

### Observability Layer

| Protocol | File | Integration Point |
|----------|------|-------------------|
| **Agent Telemetry** | `agents/shared/agent-telemetry.md` | Step 4 — Emit metrics per invocation. Step 6 — Emit chain-level metrics. Storage: `memory/metrics/YYYY-MM.jsonl`. |
| **Chain Diagram Generator** | `tests/agents/generate-chain-diagram.sh` | Step 2 (optional) — Generate draw.io visualization of execution plan before running. |

### Protocol Activation Matrix

```yaml
protocol_activation:
  # Always active (no conditions)
  always_on:
    - circuit-breaker        # Safety net
    - context-window-guard   # Prevents truncation
    - agent-telemetry        # Metrics collection
    - multi-turn-state       # Session persistence

  # Active when performance matters
  performance_mode:
    - semantic-cache         # Skip redundant work
    - pre-warming            # Reduce latency
    - agent-macros           # Faster planning

  # Active when quality matters
  quality_mode:
    - confidence-calibration # Better routing decisions
    - token-cost-tracker     # Cost awareness
    - rollback-protocol      # Safe to fail

  # Opt-in (explicit activation)
  experimental:
    - agent-ab-testing       # Requires experiment definition
    - chain-diagram          # Visual debugging
```

---

## Key References

- `internal-agents/orchestrator.agent.md` — state machine, confidence scoring, DLQ
- `domains/control-plane/orchestrator/orchestrator.md` — control plane config
- `agents/shared/response-format.md` — AIP v1 @result templates
- `agents/shared/handoff-schemas.md` — typed handoff field contracts
- `agents/shared/intelligent-routing.md` — multi-signal routing algorithm
- `agents/shared/chain-optimizer-protocol.md` — execution chain optimization
- `agents/shared/dynamic-agent-creation.md` — Agent Evolution Protocol v2.0
- `agents/shared/circuit-breaker.md` — agent failure circuit breaker
- `agents/shared/rollback-protocol.md` — chain rollback on failure
- `agents/shared/context-window-guard.md` — token budget management
- `agents/shared/semantic-cache.md` — routing and result caching
- `agents/shared/agent-macros.md` — composite chain shortcuts
- `agents/shared/token-cost-tracker.md` — per-chain cost tracking
- `agents/shared/pre-warming.md` — predictive context pre-loading
- `agents/shared/agent-ab-testing.md` — agent version testing
- `agents/shared/confidence-calibration.md` — confidence score tuning
- `agents/shared/multi-turn-state.md` — cross-message session persistence
- `agents/shared/agent-telemetry.md` — observability metrics spec
