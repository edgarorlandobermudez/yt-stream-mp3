# Handoff Enrichment Protocol

> **Used by:** Super Orchestrator between every agent invocation.
> **Purpose:** Ensure each agent gets maximum context to produce a high-confidence result.
> Without enrichment, agents start from zero and produce generic outputs.

---

## Rule: Always Enrich, Never Just Forward

```
BAD  → forward raw handoff from agent A to agent B
GOOD → enrich handoff with: repo_context + policy_refs + prior_decisions + risk_flags
```

---

## Enrichment Layers

### Layer 1 — Repo Context (add to every invocation)

```yaml
repo_context:
  repo_root: /DEVSECOPS/DOCUMENTOS/REPO-PERSONAL/platform-core
  naming_conventions: domains/security/enterprise-policies/naming-conventions.md
  tagging_policy: domains/security/enterprise-policies/tagging-policy.md
  security_policy: domains/security/enterprise-policies/security-policy.md
  cost_policy: domains/security/enterprise-policies/cost-policy.md
  delivery_controls: domains/security/enterprise-policies/delivery-controls-policy.md
```

### Layer 2 — Session State

```yaml
session_state:
  task_id: <exec-id>               # same across all agents in chain
  trace_id: <hex>                  # for OTel span correlation
  environment: dev|staging|prod    # inferred or defaulted to dev
  cloud_provider: azure|aws|gcp    # propagated from first design agent
  idempotency_key: <uuid>          # prevent duplicate execution
```

### Layer 3 — Prior Agent Decisions

```yaml
prior_decisions:
  - agent: api-designer-agent
    decision: "REST API with OAuth2, URL path versioning /v1"
    artifacts: [domains/api/my-service/openapi.yaml]
  - agent: cloud-agent
    decision: "Azure AKS in eastus, standard_d4s_v3 nodes"
    artifacts: [domains/cloud/my-service/architecture.md]
```
*(append each agent's key decisions to this list)*

### Layer 4 — Risk Accumulation

```yaml
accumulated_risks:
  - severity: high
    source: devsecops-agent
    finding: "Hardcoded DB password in config.py line 42"
    status: open
  - severity: medium
    source: dependency-manager-agent
    finding: "CVE-2024-1234 in requests==2.28.0"
    status: open
```
*(risks carry forward until resolved — never drop them)*

### Layer 5 — Artifact Registry

```yaml
produced_artifacts:
  - agent: api-designer-agent
    type: openapi-spec
    path: domains/api/my-service/openapi.yaml
    checksum: sha256:abc123
  - agent: backend-engineer-agent
    type: source-code
    path: domains/backend/my-service/src/
    checksum: sha256:def456
```
*(qa-validator uses this list to validate every artifact)*

---

## Per-Transition Enrichment Rules

### api-designer-agent → backend-engineer-agent

```yaml
enrich_with:
  from_upstream:
    - api_spec_path           # required
    - auth_scheme             # required
    - resource_list           # required
    - versioning_strategy     # carry forward
    - error_contract          # carry forward
  add:
    - repo_context            # Layer 1
    - session_state           # Layer 2
    - prior_decisions         # Layer 3
  context_hint: >
    The api-designer-agent already defined the contract.
    Do NOT re-design the API. Implement exactly what is in api_spec_path.
    Focus on: hexagonal architecture, dependency injection, structured logging,
    health endpoints, and graceful shutdown.
```

### backend-engineer-agent → test-engineer-agent

```yaml
enrich_with:
  from_upstream:
    - service_path            # required
    - language                # required
    - framework               # required
    - coverage_target         # optional, default 80
  add:
    - session_state
    - prior_decisions
  context_hint: >
    Tests must cover: happy path, validation errors, auth failures, DB errors.
    Use the same language/framework as the service.
    Target coverage: {coverage_target}%.
    Place tests in tests/ adjacent to src/.
```

### backend-engineer-agent → devsecops-agent

```yaml
enrich_with:
  from_upstream:
    - service_path            # required
    - language                # required
    - dockerfile_path         # required
    - dependencies_file       # optional (requirements.txt, package.json)
  add:
    - session_state
    - accumulated_risks
    - security_policy reference
  context_hint: >
    Run: SAST scan, secrets scan, Dockerfile hardening, dependency CVE scan.
    Flag any: hardcoded secrets, SQL injection, unvalidated inputs, OWASP Top 10.
    Severity threshold for blocking: CRITICAL or HIGH CVSS ≥ 8.0.
```

### infrastructure-agent → devops-agent

```yaml
enrich_with:
  from_upstream:
    - module_path             # required
    - resource_names          # required
    - cloud_provider          # required
    - environment             # required
  add:
    - session_state
    - prior_decisions
  context_hint: >
    Create CI/CD pipeline that: runs terraform plan on PR, applies on merge to main.
    Include: lint (tflint), validate (terraform validate), security scan (tfsec/checkov).
    Use the existing pipeline patterns in domains/automation/cicd/.
```

### devops-agent → devsecops-agent

```yaml
enrich_with:
  from_upstream:
    - pipeline_path           # required
    - registry                # required
    - image_tags              # optional
  add:
    - session_state
    - accumulated_risks
    - delivery_controls_policy reference
  context_hint: >
    Add security gates to the pipeline: SAST, container scan, secret scan.
    Ensure no image is pushed without passing security scan.
    Add SLSA provenance step if supply-chain-security-agent was in chain.
```

### ANY agent → qa-validator

```yaml
enrich_with:
  from_upstream: []           # qa-validator gets full artifact registry
  required:
    - produced_artifacts      # full list from artifact registry
    - task_id                 # session task_id
  add:
    - accumulated_risks       # qa-validator must surface all open risks
    - session_state
  context_hint: >
    Validate: file existence, syntax correctness, schema validity, HTTP endpoints.
    For each artifact in produced_artifacts: check exists + is valid.
    Produce qa-report at domains/qa/reports/qa-{task_id}.md.
    Status MUST be: pass | pass-with-warnings | fail.
    If fail: list broken_items with exact artifact path + error.
```

### qa-validator → documentation-agent

```yaml
enrich_with:
  from_upstream:
    - qa_status               # required: must be pass or pass-with-warnings
    - qa_report_path          # required
  required:
    - produced_artifacts      # full artifact registry
  add:
    - prior_decisions         # document all decisions
    - accumulated_risks       # document open risks
    - session_state
  context_hint: >
    Document: architecture decisions (as ADR), runbook, API reference.
    Include Mermaid diagram showing component interactions.
    Store under domains/knowledge/docs/{service-name}/.
    Reference all artifacts from produced_artifacts list.
    DO NOT generate documentation for artifacts with qa_status: fail.
```

---

## Context Compression (for chains ≥ 5 agents)

When the accumulated `prior_decisions` + `produced_artifacts` exceeds 2000 tokens:

```
COMPRESSION RULES:
1. Keep: task_id, trace_id, environment, cloud_provider (always)
2. Keep: last 3 agent decisions (drop older ones, they're in artifacts)
3. Keep: ALL risks with severity ≥ high
4. Keep: artifact paths only (drop checksums and metadata)
5. Keep: required handoff fields for NEXT agent only
6. Drop: intermediate calculations, verbose step descriptions
7. Summarize: prior_decisions into 1-line per agent
```

Compressed handoff format:
```yaml
compressed_context:
  task_id: exec-20260414-001
  trace_id: abc123
  environment: prod
  cloud_provider: azure
  summary: "AKS platform built. API: /v1. Service: my-svc (FastAPI/Python). Tests: 87% coverage."
  open_risks_high: ["CVE-2024-1234 in requests"]
  artifacts:
    - type: openapi-spec
      path: domains/api/my-service/openapi.yaml
    - type: source-code
      path: domains/backend/my-service/src/
  next_agent_required_fields:
    pipeline_path: null      # devops-agent must produce this
    registry: ghcr.io/org/my-svc
```

---

## Enrichment Checklist (run before every agent invocation)

```
□ Layer 1: repo_context added?
□ Layer 2: session_state propagated (same task_id)?
□ Layer 3: prior_decisions updated with last agent's decision?
□ Layer 4: accumulated_risks updated (new risks appended, resolved risks marked)?
□ Layer 5: produced_artifacts updated (new artifacts appended)?
□ Per-transition: required fields present from upstream?
□ Per-transition: context_hint included?
□ Compression: triggered if context > 2000 tokens?
□ Confidence check: upstream agent confidence ≥ 70 before proceeding?
```

---

## Confidence Gate

```
IF upstream_agent.confidence < 70:
  → DO NOT proceed to next agent
  → Re-invoke upstream with phase: fix + enriched context
  → Max 1 retry
  → If still < 70: mark as DLQ, continue chain with partial flag

IF upstream_agent.confidence < 50:
  → STOP chain
  → Report to user: "Agent X returned confidence {n} — chain paused"
```

---

## Protocol Reference

- Task decomposition: `agents/shared/task-decomposition.md`
- Chain patterns: `agents/shared/chain-patterns.md`
- Handoff schemas: `agents/shared/handoff-schemas.md`
- Full orchestrator: `agents/orchestrator.md`
