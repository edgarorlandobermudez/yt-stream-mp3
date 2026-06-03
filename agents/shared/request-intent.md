# Request Intent Protocol

> **Purpose:** Normalize every user request into a `task_brief` before ANY routing decision.
> **Who uses this:** `agents/orchestrator.md` Step -1. Required before Step 1 (Classify).

---

## Why This Exists

Raw user text is ambiguous. Routing on raw text causes:
- Misrouting ("improve my system" → wrong agent selected)
- Over-broad chains (all agents invoked when 2 suffice)
- Conflicting agent selection (multiple keywords match different agents)

Solution: extract a structured `task_brief` first, then route on the structured object.

---

## Step -1: Intent Extraction Algorithm

Parse the user request and produce `task_brief`:

```yaml
task_brief:
  action_verb:     <create|fix|migrate|audit|optimize|review|deploy|analyze|document|test>
  target_entity:   <service|pipeline|database|infra|frontend|api|cluster|model|report|workflow>
  target_name:     <specific name if given, else null>
  scope:           <component|service|system|platform|organization>
  urgency:         <exploratory|standard|urgent>
  environment:     <dev|staging|prod|all>      # default: dev if not specified
  cloud_provider:  <azure|aws|gcp|multi|none>  # infer from keywords
  constraint_hint: <security|cost|performance|compliance|null>
  estimated_complexity: <simple|standard|complex|enterprise>  # from task-decomposition.md
  raw_request:     "<original user text verbatim>"
```

---

## Action Verb Taxonomy

| Verb | Maps to | Primary agent family |
|---|---|---|
| `create` | Produce new artifact from scratch | planner → builder → devsecops → qa |
| `fix` | Repair broken or failing artifact | analyzer → builder → qa |
| `migrate` | Move from A to B | planner → infrastructure/dba → devops → devsecops → qa |
| `audit` | Assess without changing | devsecops / cost / architecture-reviewer → documentation |
| `optimize` | Improve existing artifact | analyzer → optimizer → qa |
| `review` | Evaluate and give feedback | code-reviewer / architecture-reviewer → documentation |
| `deploy` | Release artifact to environment | devops → devsecops → qa |
| `analyze` | Produce analysis report | data-science / analyzer → documentation |
| `document` | Produce documentation | documentation-agent |
| `test` | Produce tests for artifact | test-engineer → qa |
| `monitor` | Set up observability | observability-engineer → sre-agent |
| `design` | Produce architecture decision | cloud-agent / architect → documentation |

---

## Scope Normalization Rules

| Scope signal | Inferred scope | Complexity hint |
|---|---|---|
| "a file", "this function", "the endpoint" | component | simple |
| "the service", "the API", "the app" | service | standard |
| "the platform", "all services", "the system" | system | complex |
| "across the org", "all teams", "enterprise-wide" | organization | enterprise |

---

## Entity Extraction Rules

Scan request for:
1. **Technology nouns** → maps to cloud_provider / target_entity
   - "AKS", "EKS", "GKE" → cloud_provider + cluster
   - "Lambda", "Functions" → serverless + service
   - "PostgreSQL", "RDS", "Cosmos" → database
   - "React", "Angular", "Next.js" → frontend
2. **Environment markers** → environment field
   - "prod", "production", "live" → prod (set urgency: urgent)
   - "dev", "local", "sandbox" → dev
   - "staging", "pre-prod" → staging
3. **Constraint markers** → constraint_hint
   - "secure", "compliance", "GDPR", "SOC2" → security
   - "cheaper", "cost", "budget", "FinOps" → cost
   - "faster", "latency", "performance" → performance

---

## Complexity Pre-classification

Before routing, apply complexity classifier from `agents/shared/task-decomposition.md`:

| Score | Complexity | Default chain length |
|---|---|---|
| 0-1 signals | simple | 2 agents (specialist + qa-validator) |
| 2-3 signals | standard | 3-4 agents |
| 4-5 signals | complex | 5-6 agents |
| 6+ signals | enterprise | Full chain + documentation |

Complexity signals: multi-cloud, multi-service, prod environment, security constraint,
compliance requirement, migration from existing system, >1 team affected.

---

## task_brief Output Contract

The `task_brief` is passed as the first field in every `@invoke` task_packet:

```yaml
@invoke <first-agent>
task_packet:
  task_brief:
    action_verb: create
    target_entity: api
    target_name: user-management-service
    scope: service
    urgency: standard
    environment: dev
    cloud_provider: azure
    constraint_hint: security
    estimated_complexity: standard
    raw_request: "create a user management REST API on Azure"
  task_id: exec-20260414-002
  phase: design
  context:
    constraints: [domains/security/enterprise-policies/security-policy.md]
```

---

## Anti-Patterns

- ❌ Routing on raw user text without extracting task_brief first
- ❌ Using raw_request as the task description passed to agents (agents get structured task_brief)
- ❌ Skipping scope extraction — leads to over-broad or under-scoped chains
- ❌ Defaulting environment to `prod` — always default to `dev` unless explicitly stated
- ❌ Ignoring constraint_hint — this directly affects which mandatory agents to include

---

## Protocol Reference

- Complexity classifier: `agents/shared/task-decomposition.md` Step 2
- Chain selection: `agents/shared/chain-patterns.md` (match on action_verb + target_entity)
- Confidence thresholds by complexity: `agents/shared/confidence-thresholds.md`
