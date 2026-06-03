# Chain Patterns Catalog

> **Used by:** Super Orchestrator (Step 2 — Build Execution Plan)
> **Purpose:** Pre-validated multi-agent execution chains for the most common task types.
> Each pattern includes: trigger conditions, agent sequence, handoff contracts, and success criteria.

---

## How to Use

1. Match user request to the closest pattern using trigger keywords.
2. Copy the agent sequence as-is.
3. Enrich each agent invocation with upstream `handoff_data`.
4. Never skip mandatory gates (marked with 🔒).

---

## Pattern Index

| # | Pattern Name | Complexity | Agents | Trigger |
|---|---|---|---|---|
| C01 | New Backend Service | complex | 6 | "build service", "create API", "implement backend" |
| C02 | New Full-Stack App | enterprise | 9 | "full-stack", "web app with frontend and backend" |
| C03 | New Mobile App | complex | 5 | "mobile app", "React Native", "Flutter" |
| C04 | Cloud Infrastructure | enterprise | 7 | "deploy to cloud", "provision infra", "landing zone" |
| C05 | CI/CD Pipeline | complex | 5 | "CI/CD", "pipeline", "GitHub Actions", "release" |
| C06 | Database Migration | standard | 4 | "migration", "schema change", "add column" |
| C07 | Security Review | complex | 5 | "security review", "pen test", "SAST", "compliance" |
| C08 | Code Review | standard | 3 | "review code", "PR review", "code quality" |
| C09 | Test Suite | standard | 3 | "write tests", "test coverage", "test suite" |
| C10 | Architecture Review | complex | 4 | "architecture review", "ADR", "tech debt" |
| C11 | Performance Audit | complex | 5 | "load test", "performance", "SLO", "latency" |
| C12 | Observability Setup | complex | 5 | "dashboards", "alerts", "logs", "monitoring" |
| C13 | API Design | standard | 3 | "design API", "OpenAPI", "REST design" |
| C14 | Microservices Migration | enterprise | 8 | "microservices", "decompose monolith", "bounded context" |
| C15 | Data Pipeline | complex | 5 | "ETL", "data pipeline", "streaming", "Kafka" |
| C16 | ML Model Deployment | enterprise | 7 | "deploy model", "MLOps", "model serving" |
| C17 | Supply Chain Security | complex | 4 | "SBOM", "SLSA", "artifact signing", "supply chain" |
| C18 | Accessibility Audit | standard | 3 | "accessibility", "WCAG", "a11y", "screen reader" |
| C19 | i18n Implementation | standard | 3 | "internationalization", "i18n", "multi-language" |
| C20 | Chaos + Resilience | complex | 5 | "chaos engineering", "resilience", "fault injection" |
| C21 | Feature Flag Rollout | standard | 4 | "feature flag", "progressive rollout", "A/B test" |
| C22 | Event-Driven System | enterprise | 7 | "event-driven", "Kafka", "event bus", "async" |
| C23 | GraphQL API | complex | 5 | "GraphQL", "Apollo", "federation", "schema design" |
| C24 | Cost Optimization | standard | 3 | "cost", "FinOps", "rightsizing", "spend" |
| C25 | Dependency Audit | standard | 3 | "CVE", "dependency", "SBOM", "license" |

---

## Detailed Patterns

### C01 — New Backend Service

**Trigger:** "build service", "implement API", "create backend", "FastAPI", "NestJS", "Spring Boot"

```
CHAIN:
api-designer-agent
  ↓ handoff: api_spec_path, auth_scheme, resource_list
backend-engineer-agent
  ↓ handoff: service_path, language, framework, dockerfile_path
[test-engineer-agent ∥ database-migrations-agent]   # parallel if DB needed
  ↓ handoff: test_results, coverage, migration_path
devsecops-agent   🔒 MANDATORY
  ↓ handoff: security_findings, compliance_status
qa-validator   🔒 MANDATORY
  ↓ handoff: qa_status, broken_items
documentation-agent   🔒 ALWAYS LAST
```

**Minimum confidence to proceed:** api-designer ≥ 80, backend ≥ 75
**Skip conditions:** if api_spec_path already exists → skip api-designer-agent

---

### C02 — New Full-Stack Application

**Trigger:** "full-stack", "web app", "frontend and backend", "SaaS", "portal"

```
CHAIN:
api-designer-agent
  ↓ handoff: api_spec_path, auth_scheme
[backend-engineer-agent ∥ frontend-engineer-agent]   # parallel
  ↓ handoff: service_path, app_path, language, framework
[database-migrations-agent ∥ accessibility-agent]    # parallel
  ↓ handoff: migration_path, a11y_report
[test-engineer-agent ∥ contract-testing-agent]       # parallel
  ↓ handoff: test_results, contract_path
devsecops-agent   🔒
  ↓ handoff: security_findings
performance-engineer-agent
  ↓ handoff: perf_report, slo_baseline
qa-validator   🔒
  ↓ handoff: qa_status
documentation-agent   🔒
```

---

### C03 — New Mobile Application

**Trigger:** "mobile app", "React Native", "Flutter", "iOS", "Android"

```
CHAIN:
api-designer-agent        # backend contract first
  ↓ handoff: api_spec_path
mobile-agent
  ↓ handoff: app_path, platform, build_config
test-engineer-agent
  ↓ handoff: test_results
devsecops-agent   🔒
  ↓ handoff: security_findings
qa-validator   🔒
  ↓ handoff: qa_status
documentation-agent   🔒
```

---

### C04 — Cloud Infrastructure

**Trigger:** "provision infra", "landing zone", "AKS", "EKS", "cloud architecture", "deploy to Azure/AWS/GCP"

```
CHAIN:
[cloud-agent ∥ cost-agent]   # parallel: design + cost estimate
  ↓ handoff: region, provider, services, estimated_cost
infrastructure-agent
  ↓ handoff: module_path, resource_names, tf_plan
devops-agent              # CI/CD for IaC
  ↓ handoff: pipeline_path, registry
devsecops-agent   🔒
  ↓ handoff: security_findings, policy_violations
observability-engineer
  ↓ handoff: dashboard_path, alert_path
sre-agent
  ↓ handoff: slo_path, runbook_path
qa-validator   🔒
  ↓ handoff: qa_status
documentation-agent   🔒
```

---

### C05 — CI/CD Pipeline

**Trigger:** "CI/CD", "pipeline", "GitHub Actions", "Azure DevOps pipeline", "release automation"

```
CHAIN:
devops-agent
  ↓ handoff: pipeline_path, registry, stages
devsecops-agent   🔒     # security gates in pipeline
  ↓ handoff: security_gate_config, policy_checks
supply-chain-security-agent   # artifact signing
  ↓ handoff: signing_config, sbom_path
qa-validator   🔒
  ↓ handoff: qa_status
documentation-agent   🔒
```

---

### C06 — Database Migration

**Trigger:** "schema change", "migration", "add column", "rename table", "zero-downtime"

```
CHAIN:
dba-agent              # review current schema + plan
  ↓ handoff: schema_path, current_version
database-migrations-agent
  ↓ handoff: migration_path, rollback_path, destructive
test-engineer-agent    # migration tests
  ↓ handoff: test_results
qa-validator   🔒
  ↓ handoff: qa_status
documentation-agent   🔒
```

---

### C07 — Security Review

**Trigger:** "security review", "SAST", "DAST", "pen test", "vulnerability scan", "compliance audit"

```
CHAIN:
code-reviewer-agent    # find obvious issues first
  ↓ handoff: findings_path, severity_counts
devsecops-agent   🔒   # full scan: SAST, DAST, secrets, IaC
  ↓ handoff: security_report, critical_findings
supply-chain-security-agent
  ↓ handoff: sbom_path, slsa_level, signing_status
dependency-manager-agent
  ↓ handoff: cve_report, critical_cves
qa-validator   🔒
  ↓ handoff: qa_status
documentation-agent   🔒
```

---

### C08 — Code Review

**Trigger:** "review code", "PR review", "code quality", "refactor advice"

```
CHAIN:
code-reviewer-agent
  ↓ handoff: review_report_path, critical_count, major_count
architecture-reviewer-agent   # if structural issues detected
  ↓ handoff: arch_findings
qa-validator   🔒
  ↓ handoff: qa_status
```
*(documentation-agent optional for code reviews)*

---

### C09 — Test Suite Generation

**Trigger:** "write tests", "test coverage", "add unit tests", "integration tests"

```
CHAIN:
test-engineer-agent
  ↓ handoff: test_paths, coverage_report, framework
contract-testing-agent    # if services interact
  ↓ handoff: pact_path, provider_verified
qa-validator   🔒
  ↓ handoff: qa_status
```

---

### C10 — Architecture Review

**Trigger:** "architecture review", "ADR review", "tech debt", "coupling analysis", "fitness functions"

```
CHAIN:
architecture-reviewer-agent
  ↓ handoff: review_report, tech_debt_score, coupling_metrics
code-reviewer-agent     # implementation level check
  ↓ handoff: code_findings
qa-validator   🔒
  ↓ handoff: qa_status
documentation-agent   🔒    # produce ADR if needed
```

---

### C11 — Performance Audit

**Trigger:** "performance test", "load test", "latency", "throughput", "SLO baseline"

```
CHAIN:
performance-engineer-agent
  ↓ handoff: perf_report, p95_ms, p99_ms, max_rps
sre-agent               # define SLOs from data
  ↓ handoff: slo_path, error_budget
observability-engineer  # dashboards for perf metrics
  ↓ handoff: dashboard_path
qa-validator   🔒
  ↓ handoff: qa_status
documentation-agent   🔒
```

---

### C12 — Observability Setup

**Trigger:** "dashboards", "alerts", "logs", "metrics", "Grafana", "monitoring", "traces"

```
CHAIN:
observability-engineer
  ↓ handoff: dashboard_path, alert_path, datasource_config
sre-agent
  ↓ handoff: slo_path, runbook_path
qa-validator   🔒
  ↓ handoff: qa_status
documentation-agent   🔒
```

---

### C14 — Microservices Migration

**Trigger:** "microservices", "decompose monolith", "bounded context", "service mesh"

```
CHAIN:
architecture-reviewer-agent    # review current monolith
  ↓ handoff: domain_map, coupling_analysis
microservices-architect-agent  # design decomposition
  ↓ handoff: service_list, bounded_contexts, communication_pattern
event-driven-agent             # if async needed
  ↓ handoff: event_schema, broker_config
backend-engineer-agent         # implement services
  ↓ handoff: service_paths, language
[test-engineer-agent ∥ contract-testing-agent]
  ↓ handoff: test_results, contract_paths
devsecops-agent   🔒
  ↓ handoff: security_findings
infrastructure-agent           # service mesh, k8s
  ↓ handoff: k8s_manifests, service_mesh_config
qa-validator   🔒
  ↓ handoff: qa_status
documentation-agent   🔒
```

---

### C16 — ML Model Deployment

**Trigger:** "deploy model", "MLOps", "model serving", "LLMOps", "inference endpoint"

```
CHAIN:
mlops-llmops-agent
  ↓ handoff: model_path, serving_config, registry
infrastructure-agent     # GPU instances, k8s config
  ↓ handoff: infra_config, namespace
devops-agent             # model deployment pipeline
  ↓ handoff: pipeline_path
observability-engineer   # model metrics, drift alerts
  ↓ handoff: dashboard_path
devsecops-agent   🔒
  ↓ handoff: security_findings
qa-validator   🔒
  ↓ handoff: qa_status
documentation-agent   🔒
```

---

### C22 — Event-Driven System

**Trigger:** "event-driven", "Kafka", "event bus", "async communication", "pub-sub"

```
CHAIN:
microservices-architect-agent   # system design
  ↓ handoff: service_list, communication_pattern
event-driven-agent              # event schema + topology
  ↓ handoff: event_schema, broker_config, topic_list
backend-engineer-agent          # producers + consumers
  ↓ handoff: service_paths
contract-testing-agent          # async contract tests
  ↓ handoff: pact_async_path
infrastructure-agent            # broker provisioning
  ↓ handoff: broker_tf_path
devsecops-agent   🔒
  ↓ handoff: security_findings
qa-validator   🔒
  ↓ handoff: qa_status
documentation-agent   🔒
```

---

## Chain Confidence Aggregation

```
chain_confidence = weighted_average(agent_confidences)
weights:
  design agents:      0.20
  implementation:     0.35
  security (devsec):  0.25
  qa-validator:       0.20

IF any agent confidence < 70:
  → re-invoke with enriched context before proceeding
  → max 1 retry per agent

IF chain_confidence < 75:
  → synthesis status = partial
  → surface low-confidence agents in risks section
```

---

## Anti-Pattern Chains (FORBIDDEN)

```
❌ user-request → single agent → synthesis
❌ build X → skip devsecops-agent → qa-validator
❌ any chain → skip qa-validator → documentation-agent
❌ implement → qa-validator (without tests running)
❌ circular: A → B → A
❌ documentation-agent as first agent (nothing to document yet)
```
