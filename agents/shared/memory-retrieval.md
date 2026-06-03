# Memory Retrieval Protocol

> **Purpose:** Define HOW the orchestrator searches, loads, and uses past execution memories
> before building a new execution plan. Prevents repeating past mistakes and enables
> progressive improvement across sessions.
> **Who uses this:** `agents/orchestrator.md` Step -1.5 (after request normalization, before planning).
> **Problem solved:** The `memories/` folder exists but there's no protocol for using it effectively.

---

## Memory Sources

| Source | Path pattern | Content |
|---|---|---|
| Per-repo execution memories | `memories/repo/<domain>/YYYYMMDD-<slug>.md` | Past decisions, resources created, risks |
| Agent-level memories | `memories/agents/<agent-name>/` | Agent-specific lessons learned |
| Global patterns | `memories/global/patterns.md` | Successful chain patterns across all tasks |
| Error registry | `memories/global/errors.md` | Past failures and their resolutions |

---

## Step -1.5: Memory Retrieval Algorithm

Execute this AFTER request normalization (Step -1) and BEFORE building the plan (Step 2):

```
1. EXTRACT memory_keys from task_brief:
   - domain keywords (e.g., "aks", "terraform", "azure")
   - action_verb (e.g., "create", "migrate")
   - target_entity (e.g., "api", "cluster", "pipeline")
   - cloud_provider
   - environment

2. SEARCH memory sources:
   a. List files in memories/repo/<domain>/ matching keywords
   b. Check memories/global/errors.md for past failures on similar tasks
   c. Check memories/global/patterns.md for successful chain patterns

3. SCORE relevance:
   memories_score = keyword_overlap(task_brief, memory_file)
   KEEP memories with score >= 3 (at least 3 keyword matches)

4. LOAD top 3 relevant memories (most recent first, highest score first)

5. EXTRACT from loaded memories:
   - prior_resources: resources already created (don't recreate)
   - past_decisions: architectural choices already made
   - known_issues: problems encountered and their resolutions
   - successful_patterns: chains that worked for similar tasks
   - risky_operations: operations that failed or required rollback

6. INJECT into planning context:
   memory_context = {
     prior_resources: [...],
     past_decisions: [...],
     known_issues: [...],
     recommended_chain: <from successful_patterns if match found>
   }
```

---

## Memory File Format (What to Write at End of Session)

Every session MUST write a memory file at completion:

```markdown
# Memory: <one-line task summary>
date: <YYYY-MM-DD>
task_id: <exec-id>
agent: super-orchestrator
domain: <primary domain>
keywords: [<list of searchable terms>]
task_brief_summary: <action_verb> <target_entity> on <cloud_provider> in <environment>

## Resources Created
- type: <resource type>
  name: <resource name>
  path: <repo path or cloud ID>
  environment: <dev|staging|prod>

## Key Decisions
- decision: <what was decided>
  rationale: <why>
  applies_to: <future tasks that should reuse this>

## Chain Used
agents: [cloud-agent, infrastructure-agent, devops-agent, devsecops-agent, qa-validator, documentation-agent]
total_steps: 6
chain_confidence: 87
execution_time: medium

## Known Issues
- issue: <what went wrong>
  resolution: <how it was fixed>
  avoid_next_time: <what to do differently>

## Open Risks
- <risk with severity: low|medium|high>
```

---

## Using Retrieved Memories in Planning

When building the execution plan (Step 2), apply memory context:

### Reuse Prior Decisions (Skip Analysis)
```
IF memory_context.past_decisions contains architecture decisions relevant to current task:
  → Skip re-analysis by cloud-agent for already-decided aspects
  → Inject past decisions into cloud-agent's chain_context.prior_decisions
  → Mark as "from_memory: true" in the chain_context
```

### Avoid Known Issues
```
IF memory_context.known_issues contains issues relevant to current agents:
  → Add mitigation instructions to the relevant agent's chain_context.active_constraints
  → Log "avoiding known issue: <issue>" in execution.branches
```

### Reuse Successful Patterns
```
IF memory_context.recommended_chain matches task complexity AND action_verb:
  → Use that chain as the execution plan (instead of computing from scratch)
  → Still validate all handoff contracts via handoff-validation.md
  → Log "using memory pattern from: <date>" in execution.decisions
```

### Skip Recreating Existing Resources
```
IF memory_context.prior_resources contains resources needed for current task:
  → Pass resource IDs/names to relevant agents via chain_context
  → Agents should REUSE not RECREATE these resources
  → Log "reusing resource: <name>" in memory/state.json decisions[]
```

---

## Memory Search: Keyword Scoring

```python
def score_memory(task_brief, memory_file_content):
    keywords = (
        task_brief.get('target_entity', '').split() +
        task_brief.get('action_verb', '').split() +
        [task_brief.get('cloud_provider', '')] +
        [task_brief.get('environment', '')]
    )
    score = sum(1 for kw in keywords if kw.lower() in memory_file_content.lower())
    return score

# Load memories with score >= 3
relevant = [f for f in memory_files if score_memory(task_brief, f.read()) >= 3]
relevant.sort(key=lambda f: (score_memory(task_brief, f.read()), f.stat().st_mtime), reverse=True)
return relevant[:3]
```

---

## Memory Writing Rules

| Rule | Detail |
|---|---|
| ALWAYS write at session end | Even for partial executions — partial progress is valuable |
| NEVER overwrite — append only | Name files `YYYYMMDD-<slug>.md` — no file is ever modified |
| Keep files < 100 lines | Long memories are hard to scan; split by topic if needed |
| Include searchable keywords | The `keywords:` field is what makes retrieval work |
| Flag environment | Never contaminate prod memories with dev assumptions |

---

## Anti-Patterns

- ❌ Starting a new task without checking memories first — you may repeat past mistakes
- ❌ Loading memories from different environments (don't use prod memory for dev tasks)
- ❌ Trusting old memories blindly — check date; memories > 90 days old need verification
- ❌ Writing memories only on success — failures are MORE valuable to record
- ❌ Skipping `keywords:` field in memory files — makes them unsearchable

---

## Protocol Reference

- Memory write path: `memories/repo/<domain>/YYYYMMDD-<slug>.md`
- Memory schema: see Memory File Format above
- Past execution state: `memory/state.json` § completed_steps
- Request normalization: `agents/shared/request-intent.md`
