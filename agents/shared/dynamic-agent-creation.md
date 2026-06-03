# Dynamic Agent Evolution Protocol

**Version:** 2.0 | **Applies to:** Super Orchestrator v3.3 | **Path:** `agents/shared/dynamic-agent-creation.md`

---

## Principle

> The orchestrator is SELF-IMPROVING. When it encounters a task that no agent handles well,
> it doesn't just fail — it creates or improves agents to handle it, then continues.
>
> Canonical repo (ALWAYS): platform-core (this repo)

This protocol has 3 modes:

| Mode | Trigger | Action |
|---|---|---|
| **CREATE** | No agent in catalog matches the task | Create new agent + register |
| **EVOLVE** | An agent partially matches but lacks specific capabilities | Enhance existing agent spec + SKILL |
| **AUTO-DETECT** | Agent returned confidence < 50 or status:partial with capability gap | Trigger EVOLVE for that agent |

---

## Mode 1: CREATE — New Agent

### Trigger Conditions

1. Routing Tier 1-3 all fail (no keyword, semantic, or planner match)
2. User explicitly requests an agent by name that doesn't exist
3. Planner identifies a role that has no registered agent

### Decision: CREATE vs use Fallback

```yaml
create_decision:
  IF task is:
    - Technical with clear domain: CREATE agent
    - Conversational/meta/opinion: USE generic-fallback-agent
    - One-off / never-repeat: USE generic-fallback-agent
    - Recurring pattern (likely to be needed again): CREATE agent
```

### Creation Workflow

```
DETECT need → CLASSIFY → DESIGN spec → GENERATE 3 files → REGISTER 4 points → REFRESH inventory → CONTINUE task
```

### Files to Create (always in platform-core)

1. `internal-agents/<name>.agent.md` — Full agent spec (150-400 lines)
   - MUST include: Identity table, ⚡ Autonomy Rule, Mandatory Pre-Execution, Process steps, @result Template, Anti-Patterns
   - MUST follow `agents/shared/prompt-engineering-standards.md`

2. `.github/skills/<name>/SKILL.md` — Copilot CLI entry (SKILL.md v2.0 format)
   - MUST include: frontmatter, Identity, Mandatory Pre-Execution (reads), When to Use, Execution Steps, Handoff Output Schema, @result Template

3. `.github/agents/<name>.agent.md` — Codex/OpenCode/Gemini entry (80-150 lines)
   - MUST include: ⚡ Autonomy Rule, Role, Mandatory Pre-Execution, @result Template

### Registration Points (ALL 4 mandatory)

1. `agents/catalog/agents.yaml` — add entry with `auto_generated: true`
2. `domains/control-plane/orchestrator/routing-rules.md` — add keywords
3. `.atl/skill-registry.md` + `.atl/skill-registry.tsv` — add row
4. `domains/knowledge/docs/agents-ref/super-orchestrator-inventory.md` — add row

### Post-Creation

```bash
make refresh-super-orchestrator-inventory
```

Then invoke the newly created agent to handle the original task.

---

## Mode 2: EVOLVE — Enhance Existing Agent

### Trigger Conditions

1. Routing found a matching agent but its `capability-matrix.md` entry shows the specific capability as "Cannot do"
2. The task requires a technology/framework/tool the agent's spec doesn't cover
3. User explicitly says "the agent should also know about X"
4. AUTO-DETECT mode triggers (see Mode 3)

### Evolution Decision Tree

```yaml
evolution_decision:
  # What to check before evolving:
  1. Does the capability BELONG to this agent's domain?
     - YES → EVOLVE this agent
     - NO → Maybe a DIFFERENT agent should handle it, or CREATE new

  2. Would adding this capability make the spec exceed 400 lines?
     - YES → Split into core + sub-agent pattern (doc-writer-core model)
     - NO → Add capability inline

  3. Is the capability a NEW technology version or a NEW paradigm?
     - New version (e.g., React 18→19): Update existing sections
     - New paradigm (e.g., add AI capabilities to frontend agent): Add new section
```

### Evolution Workflow

```
DETECT gap → VERIFY ownership → READ current spec → DESIGN enhancement → APPLY changes → UPDATE registries → VALIDATE size → CONTINUE task
```

### What to Modify

| File | Action |
|---|---|
| `internal-agents/<name>.agent.md` or `.github/agents/<name>.agent.md` | Add capability section, update process steps |
| `.github/skills/<name>/SKILL.md` | Add When-to-Use triggers, update Execution Steps |
| `agents/shared/capability-matrix.md` | Move capability from "Cannot do" to "Secondary" or "Primary" |
| `agents/shared/handoff-schemas.md` | Add new handoff fields if the capability produces new output |
| `domains/control-plane/orchestrator/routing-rules.md` | Add new keywords that trigger this agent |

### Evolution Template (what to add to agent spec)

```markdown
## <New Capability Name> (Added: YYYY-MM-DD)

**Trigger:** <when this capability activates>
**Technologies:** <specific tools/frameworks>

### Process
1. <step>
2. <step>

### Output
- <what this capability produces>

### Anti-Patterns
- ❌ <what NOT to do>
```

### Size Guard

After evolution, check spec size:
```bash
wc -l <spec-file>
# If > 400 lines → decompose using core + sub-agent pattern
# See: internal-agents/doc-writer-core.agent.md as reference
```

---

## Mode 3: AUTO-DETECT — Self-Improving Feedback

### Trigger Conditions (checked after EVERY @result)

```yaml
auto_detect_triggers:
  confidence_gap:
    condition: "confidence < 50 AND confidence_factors show one dimension < 15"
    action: "Identify which capability is weak → trigger EVOLVE"

  partial_with_gap:
    condition: "status == partial AND missing_capabilities in findings"
    action: "Check if missing capability should belong to this agent → trigger EVOLVE"

  repeated_low_confidence:
    condition: "Same agent returned confidence < 60 for 3+ similar tasks in metrics"
    action: "Analyze pattern → trigger EVOLVE with specific improvement targets"

  user_feedback:
    condition: "User says 'the agent should know about X' or 'this agent is missing Y'"
    action: "Immediately trigger EVOLVE for that agent"
```

### Auto-Detect Workflow

```
@result received → CHECK triggers → IF triggered:
  1. Identify capability gap from confidence_factors or findings
  2. Determine if gap belongs to this agent's domain
  3. IF yes → EVOLVE this agent (Mode 2)
  4. IF no → Check if ANOTHER agent handles it → re-route
  5. IF no agent handles it → CREATE new agent (Mode 1)
  6. After evolution → RE-INVOKE the improved agent for the current task
  7. Log evolution decision in memory/metrics/
```

### Feedback Loop Integration

```yaml
feedback_loop:
  source: memory/metrics/YYYY-MM.jsonl
  analysis_trigger: "Every 10 executions OR weekly"

  patterns_to_detect:
    - agent_always_partial: "Agent X returns partial for task type Y → EVOLVE"
    - agent_never_used: "Agent X not invoked in 30 days → candidate for deprecation"
    - two_agents_always_together: "A then B always → consider merging capabilities"
    - retry_hotspot: "Agent X always needs retry for technology Z → EVOLVE with Z knowledge"
```

---

## Guardrails (All Modes)

- ❌ Never create a duplicate agent (check `invoke_as` in catalog first)
- ❌ Never evolve an agent to exceed 400 lines without decomposition
- ❌ Never add a capability that contradicts the agent's domain
- ❌ Never skip ANY of the 4 registration points
- ❌ Never continue the original task before evolution is complete and validated
- ✅ Mark `auto_generated: true` or `auto_evolved: true` with date
- ✅ Every evolution MUST include `## ⚡ Autonomy Rule` and `## @result Template`
- ✅ Log every creation/evolution in `memories/repo/control-plane/`
- ✅ Run `make refresh-super-orchestrator-inventory` after any change

---

## Examples

### Example 1: CREATE — User asks for "game development"
```
Routing: No agent matches "game development"
Decision: Technical + likely recurring → CREATE
Action: Create game-dev-agent with Unity/Unreal/Godot capabilities
Register: catalog + routing + skill-registry + inventory
Continue: Invoke game-dev-agent for the task
```

### Example 2: EVOLVE — User asks frontend-agent for "Three.js 3D visualization"
```
Routing: frontend-ai-saas-architect matches
Check: capability-matrix shows Three.js in capabilities ✓
But: Agent returned confidence 45 because task needs advanced WebGL shaders
Decision: EVOLVE frontend-ai-saas-architect with WebGL shader section
Action: Add "## Advanced WebGL & Shaders" section to agent spec
Continue: Re-invoke improved agent
```

### Example 3: AUTO-DETECT — dba-agent partial on "vector database"
```
@result: status=partial, confidence=55, findings=["pgvector basics only, lacks Pinecone/Weaviate"]
Auto-detect: partial_with_gap triggered
Decision: Vector DBs are in DBA domain → EVOLVE dba-agent
Action: Add "## Vector Database Operations" section (Pinecone, Weaviate, Milvus, pgvector advanced)
Continue: Re-invoke improved dba-agent
```

---

## Integration with Workflow

This protocol is referenced at:
- `workflow.md` Step 4.7 (Adaptive Re-Routing) — when re-routing discovers no agent handles the gap
- `workflow.md` Step 1 (Routing) — when all tiers fail (Tier 4)
- `intelligent-routing.md` — as fallback when scoring produces no viable candidate
- `orchestrator.agent.md` — State Machine RECOVER state

---

## Memory Integration

After any CREATE or EVOLVE action, write to:
```
memories/repo/control-plane/YYYYMMDD-agent-evolution-<name>.md
```

Content:
- What was created/evolved
- Why (trigger condition)
- What capabilities were added
- What registration points were updated
