# Task Decomposition Engine

> **Used by:** Super Orchestrator (Step 1 — before building execution plan)
> **Purpose:** Convert any user request into a structured multi-agent execution graph.

---

## Rule 0 — Never Single-Agent for Complex Tasks

```
IF task_complexity == "simple" (single artifact, single domain, <30 min)
  → single agent allowed

IF task_complexity == "standard" (multi-artifact, single domain)
  → minimum 2 agents: domain_agent + qa-validator

IF task_complexity == "complex" (multi-domain, multi-artifact)
  → minimum 3 agents: domain_agents + devsecops-agent + qa-validator + documentation-agent

IF task_complexity == "enterprise" (cross-team, production, infrastructure changes)
  → full chain: design + implement + security + QA + observability + documentation
```

---

## Step 1 — Domain Detection

Parse the user request and classify **every domain touched**:

```
DOMAIN DETECTION MATRIX
========================
Does the request involve...

Infrastructure (IaC, cloud, k8s)?    → add: cloud-agent, infrastructure-agent
Code implementation?                  → add: backend/frontend/mobile-agent
API design?                           → add: api-designer-agent
Database changes?                     → add: dba-agent, database-migrations-agent
CI/CD or release?                     → add: devops-agent
ANY of the above?                     → MANDATORY: devsecops-agent
Security explicitly mentioned?        → add: devsecops-agent (escalate to full scan)
Supply chain / dependencies?          → add: dependency-manager-agent, supply-chain-security-agent
Tests needed?                         → add: test-engineer-agent (ALWAYS for implementation)
Performance requirements?             → add: performance-engineer-agent
Observability / monitoring?           → add: observability-engineer
SLO / reliability?                    → add: sre-agent
Costs / FinOps?                       → add: cost-agent
Documentation explicitly needed?      → add: documentation-agent (ALWAYS last)
ANY complete chain?                   → MANDATORY: qa-validator (before documentation)
```

**Detection algorithm:**
```
domains = []
for keyword in user_request.lower().split():
    for domain, keywords in DOMAIN_KEYWORD_MAP.items():
        if keyword in keywords:
            domains.append(domain)

domains = deduplicate(domains)
agents = map(domains → agent_list)
agents = enforce_mandatory_gates(agents)
```

---

## Step 2 — Complexity Classifier

```yaml
complexity_rules:
  simple:
    indicators:
      - single verb (review, check, explain, list)
      - no artifact creation
      - no infrastructure change
    max_agents: 1
    example: "review this code", "explain this error"

  standard:
    indicators:
      - create OR implement (single service/component)
      - single domain
      - no production deployment
    min_agents: 2  # domain + qa-validator
    mandatory_agents: [qa-validator]
    example: "create a Python FastAPI service", "add tests to this module"

  complex:
    indicators:
      - multi-domain keywords detected (≥2 domains)
      - production deployment mentioned
      - database + API + frontend together
    min_agents: 4  # domain(s) + devsecops + qa + docs
    mandatory_agents: [devsecops-agent, qa-validator, documentation-agent]
    example: "build a full-stack service with auth", "migrate this API to microservices"

  enterprise:
    indicators:
      - infrastructure + delivery + security
      - multi-team or multi-environment
      - HA, DR, compliance mentioned
    min_agents: 6
    mandatory_agents:
      - cloud-agent or infrastructure-agent
      - devsecops-agent
      - observability-engineer or sre-agent
      - cost-agent
      - qa-validator
      - documentation-agent
    example: "design AKS platform for prod", "implement zero-trust architecture"
```

---

## Step 3 — Micro-Goal Decomposition

Break the request into ordered micro-goals. Each micro-goal = one agent invocation.

```
DECOMPOSITION RULES
====================

Rule D1: Design before Build
  api-designer-agent → backend/frontend-agent
  microservices-architect-agent → backend-engineer-agent
  cloud-agent → infrastructure-agent

Rule D2: Build before Test
  backend/frontend-agent → test-engineer-agent
  database-migrations-agent → test-engineer-agent (migration test)

Rule D3: Build before Security
  ANY implementation agent → devsecops-agent
  devops-agent → devsecops-agent

Rule D4: Security before QA
  devsecops-agent → qa-validator

Rule D5: QA before Documentation
  qa-validator → documentation-agent

Rule D6: Parallel when Independent
  [backend-engineer-agent ∥ frontend-engineer-agent]  # no dependency between them
  [cloud-agent ∥ cost-agent]                          # independent domains
  [test-engineer-agent ∥ accessibility-agent]         # different test types

Rule D7: Contract Test after Both Sides Built
  backend-engineer-agent + frontend-engineer-agent → contract-testing-agent

Rule D8: Performance after Functional
  test-engineer-agent → performance-engineer-agent

Rule D9: Chaos after Performance
  performance-engineer-agent → chaos-engineering-agent
```

---

## Step 4 — Execution Graph Builder

```
INPUT: micro_goals[], dependencies[]
OUTPUT: execution_graph (DAG)

Algorithm:
1. Create node per micro-goal
2. Add directed edge for each dependency (D1-D9 rules)
3. Identify parallel groups (nodes with no dependency between them)
4. Topological sort → execution_order[]
5. Annotate each node with:
   - agent: <invoke_as>
   - phase: <design|implement|test|validate|document>
   - input_from: [upstream nodes]
   - output_to: [downstream nodes]
   - mandatory: true/false
```

**Example graph for "build full-stack service with auth":**
```
[api-designer-agent]
        ↓
[backend-engineer-agent] ∥ [frontend-engineer-agent]
        ↓                          ↓
[database-migrations-agent]  [accessibility-agent]
        ↓
[test-engineer-agent] ← ← ← ← ← ← ↓
        ↓
[contract-testing-agent]
        ↓
[devsecops-agent]
        ↓
[performance-engineer-agent]
        ↓
[qa-validator]   ← MANDATORY GATE
        ↓
[documentation-agent]   ← ALWAYS LAST
```

---

## Step 5 — Handoff Contract Verification

Before executing each step, verify the upstream agent provided required fields:

```yaml
required_handoffs:
  api-designer-agent → backend-engineer-agent:
    required: [api_spec_path, auth_scheme, resource_list]
    optional: [versioning_strategy, error_contract]

  backend-engineer-agent → test-engineer-agent:
    required: [service_path, language, framework]
    optional: [coverage_target, test_types]

  backend-engineer-agent → devsecops-agent:
    required: [service_path, language, dockerfile_path]
    optional: [registry, secrets_used]

  infrastructure-agent → devops-agent:
    required: [module_path, resource_names, cloud_provider]
    optional: [environment, registry]

  devops-agent → devsecops-agent:
    required: [pipeline_path, registry]
    optional: [image_tags, scan_policy]

  ANY → qa-validator:
    required: [produced_artifacts (non-empty list), task_id]

  ANY → documentation-agent:
    required: [artifacts (non-empty list)]
```

If required fields missing → re-invoke upstream agent with `phase: fix, missing_fields: [...]`.

---

## Step 6 — Anti-Patterns to Enforce

```
❌ FORBIDDEN single-agent patterns:
  - Using only backend-engineer-agent for "build a service" (missing: tests, security, QA)
  - Using only cloud-agent for "deploy to production" (missing: security, monitoring, cost)
  - Using only devsecops-agent for "secure the app" (should start with code-reviewer-agent)
  - Using only documentation-agent for "document the system" (must have artifacts first)
  - Skipping qa-validator before synthesis under ANY circumstance

✅ ENFORCED minimum chains by task type:
  "build X":          design → implement → test → devsecops → qa → docs
  "deploy X":         devops → devsecops → observability → qa → docs
  "review X":         code-reviewer → architecture-reviewer → qa → docs
  "fix X":            analyzer → implement → test → devsecops → qa
  "migrate X":        architecture-reviewer → migrations → test → devops → devsecops → qa → docs
  "secure X":         code-reviewer → devsecops → supply-chain-security → qa → docs
  "test X":           test-engineer → contract-testing → performance → qa → docs
```

---

## Protocol Reference

- Chain patterns catalog: `agents/shared/chain-patterns.md`
- Handoff enrichment: `agents/shared/handoff-enrichment.md`
- Handoff schemas: `agents/shared/handoff-schemas.md`
- Full orchestrator spec: `agents/orchestrator.md`
