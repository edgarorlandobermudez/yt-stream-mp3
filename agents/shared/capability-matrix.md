# Agent Capability Matrix

> **Purpose:** Define what each agent can produce. Enables the orchestrator to pick the right
> specialization within a domain when multiple agents could handle a request.
> **Who uses this:** `agents/orchestrator.md` Step 1 (Classify) and Step 2 (Build Execution Plan).
> **Related:** `agents/catalog/agents.yaml` for routing metadata.

---

## Why This Exists

Routing rules map keywords to agent names. But within a domain, multiple agents overlap:
- "build a Python API" could go to: `backend-engineer`, `api-designer`, or `python-principal-engineer`
- "review my code" could go to: `code-reviewer`, `devsecops-agent`, or `architecture-reviewer`

This matrix defines each agent's **primary** and **secondary** capabilities so the orchestrator
picks the right one based on `task_brief.action_verb` + `task_brief.target_entity`.

---

## Core Domain Agents

| Agent | Primary Capability | Secondary Capabilities | Cannot do |
|---|---|---|---|
| `cloud-agent` | Cloud architecture decisions, provider selection, landing zones | Cost estimates, service selection, region guidance | Write IaC files |
| `infrastructure-agent` | Terraform modules, K8s manifests, Helm charts, networking | Bicep, Pulumi, CDK | CI/CD pipelines, application code |
| `devops-agent` | GitHub Actions, GitLab CI, Docker, release pipelines | ArgoCD workflows, Helm release strategy | Security scanning, IaC modules |
| `devsecops-agent` | SAST, DAST, secret scanning, IaC security, policy gates | Compliance reports, SBOM generation | Build pipelines, application logic |
| `observability-engineer` | Grafana dashboards, Prometheus, Loki, Tempo, alerting | OTel config, Pyroscope profiling | Application instrumentation code |
| `sre-agent` | SLIs, SLOs, error budgets, runbooks, incident response | Capacity planning, chaos game days | Observability tooling setup |
| `data-agent` | ETL/ELT pipelines, dbt models, Kafka producers/consumers | Airflow DAGs, Spark jobs, Flink | ML model training, analytics reports |
| `ai-agent` | MLOps pipelines, LLM integration, model serving, RAG | LangChain/Semantic Kernel, fine-tuning | Data engineering pipelines |
| `sysadmin-agent` | Linux hardening, shell automation, package management | CIS benchmarks, systemd services | Cloud IaC, CI/CD pipelines |
| `dba-agent` | Schema design, migrations, query tuning, HA/DR | Backup strategies, replication setup | ETL pipelines, ORM code |
| `cost-agent` | Cost analysis reports, rightsizing, reserved instance recommendations | Orphaned resource detection, tagging audit | Architecture design, IaC generation |
| `documentation-agent` | ADRs, runbooks, onboarding guides, architecture diagrams | README generation, API docs | Code generation, infrastructure |

---

## SDLC Specialist Agents

| Agent | Primary Capability | Best used when |
|---|---|---|
| `backend-engineer` | REST APIs, microservices code, server-side logic | `action_verb: create`, `target_entity: api\|service` |
| `frontend-engineer` | React, Next.js, Angular SPA/SSR | `action_verb: create\|fix`, `target_entity: frontend\|ui` |
| `api-designer` | OpenAPI/AsyncAPI specs, API contracts, GraphQL schema | `action_verb: design\|create`, before backend-engineer |
| `test-engineer` | Unit tests, integration tests, e2e tests, test plans | `action_verb: test`, ALWAYS after backend/frontend engineer |
| `code-reviewer` | Code quality, patterns, bugs, security issues in PRs | `action_verb: review`, `target_entity: code\|pr` |
| `database-migrations` | Schema migrations, Alembic/Flyway/Liquibase scripts | `action_verb: migrate`, `target_entity: database` |
| `mobile-agent` | React Native, Flutter, Swift, Kotlin apps | `target_entity: mobile\|app` on iOS/Android |
| `microservices-architect` | Service decomposition, domain boundaries, event contracts | `action_verb: design\|migrate`, `scope: system` |
| `event-driven` | Kafka, EventBridge, Pub/Sub, CQRS, event sourcing | `target_entity: event system\|queue\|topic` |
| `performance-engineer` | Profiling, benchmarking, load testing, optimization | `action_verb: optimize\|analyze`, `constraint_hint: performance` |
| `architecture-reviewer` | System design review, ADR critique, pattern validation | `action_verb: review\|audit`, `target_entity: architecture` |
| `graphql-agent` | GraphQL schema, resolvers, federation, subscriptions | `target_entity: graphql\|api`, explicit GraphQL mention |
| `chaos-engineering` | Chaos experiments, fault injection, resilience testing | `action_verb: test`, `constraint_hint: reliability` |
| `supply-chain-security` | SBOM, dependency audit, CVE scanning, license compliance | `constraint_hint: security`, `action_verb: audit` |
| `frontend-ai-saas-architect` | React 19, Next.js 15, SaaS UI/UX, design systems, Web Vitals | `action_verb: create\|design\|optimize`, `target_entity: frontend\|ui\|saas` |
| `prompt-architect-agent` | Prompt design, request normalization, orchestrator intake | `action_verb: create\|improve\|normalize`, `target_entity: prompt\|request` |
| `python-principal-engineer` | Python architecture, async, performance, packaging, security | `action_verb: create\|optimize\|review`, `target_entity: python\|script\|service` |
| `generic-fallback-agent` | Unroutable request analysis, agent suggestions | Terminal route when all tiers fail |

---

## Routing Decision: Which Agent for Which Task?

Use this lookup table when multiple agents could handle a request:

### "Create an API"
```
api_style == REST AND no existing spec    → api-designer → backend-engineer → test-engineer
api_style == GraphQL                      → graphql-agent → backend-engineer → test-engineer
api_style == gRPC                         → api-designer → backend-engineer → test-engineer
existing OpenAPI spec provided            → backend-engineer (skip api-designer)
```

### "Review my code"
```
PR / diff provided                        → code-reviewer
security focus                            → devsecops-agent
architecture / design focus              → architecture-reviewer
performance focus                         → performance-engineer
testing coverage                          → test-engineer
```

### "Deploy to production"
```
IaC exists                               → devops-agent → devsecops-agent → qa-validator
IaC missing                              → infrastructure-agent → devops-agent → devsecops-agent → qa-validator
existing pipeline needs update           → devops-agent (phase: fix)
```

### "Improve performance"
```
backend service                          → performance-engineer → backend-engineer (fix) → test-engineer
frontend                                 → performance-engineer → frontend-engineer (fix) → test-engineer
database                                 → performance-engineer → dba-agent (fix)
infra/cloud                              → performance-engineer → infrastructure-agent (fix) → cost-agent
```

### "Secure my system"
```
code scan                                → devsecops-agent (SAST) → supply-chain-security
infra scan                               → devsecops-agent (IaC scan)
dependency audit                         → supply-chain-security
full audit                               → devsecops-agent → supply-chain-security → architecture-reviewer → documentation-agent
```

---

## Agent Exclusivity Rules

Agents that MUST NOT be combined in the same step (different phases required):

| Conflict pair | Reason | Resolution |
|---|---|---|
| `api-designer` + `backend-engineer` in same step | Designer produces spec; engineer consumes it — sequential only | api-designer first → backend-engineer second |
| `test-engineer` + `qa-validator` in same step | Test engineer writes tests; qa-validator validates artifacts | test-engineer first → qa-validator last |
| `code-reviewer` + `backend-engineer` (review of own code) | Same agent cannot review its own output | backend-engineer → code-reviewer (separate step) |
| `cost-agent` + `infrastructure-agent` simultaneously | Cost depends on infrastructure plan being finalized | infrastructure-agent → cost-agent |

---

## Anti-Patterns

- ❌ Routing "create API" directly to `backend-engineer` without `api-designer` first (for new APIs)
- ❌ Routing "review code" to `devsecops-agent` when it's a logic/design review (use `code-reviewer`)
- ❌ Invoking `performance-engineer` without a target artifact — it needs code or infra to profile
- ❌ Using `documentation-agent` for code generation — it only documents existing artifacts
- ❌ Skipping `api-designer` for GraphQL APIs — GraphQL needs schema-first design

---

## Protocol Reference

- Routing keywords: `domains/control-plane/orchestrator/routing-rules.md`
- Chain patterns by task type: `agents/shared/chain-patterns.md`
- Task brief construction: `agents/shared/request-intent.md`
- Catalog: `agents/catalog/agents.yaml`
