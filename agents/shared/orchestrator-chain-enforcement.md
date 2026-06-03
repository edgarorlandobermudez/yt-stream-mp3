## Multi-Agent Chain Enforcement

> Sub-spec of `agents/orchestrator.md`. The orchestrator loads this file during chain planning.

**Read before building ANY plan:**
- Task decomposition engine: `agents/shared/task-decomposition.md`
- Chain patterns catalog:    `agents/shared/chain-patterns.md`
- Handoff enrichment:        `agents/shared/handoff-enrichment.md`

### Domain Detection (MANDATORY Step 0.5)

Before selecting agents, scan the request for domain signals:

| Signal in request | Agents to add |
|---|---|
| build/implement/create service | api-designer-agent + backend-engineer-agent + test-engineer-agent |
| frontend/UI/SPA/web app | frontend-engineer-agent (or angular-agent for Angular) |
| database/schema/migration | dba-agent + database-migrations-agent |
| deploy/release/pipeline/CI | devops-agent |
| ANY implementation signal | MANDATORY: devsecops-agent |
| cloud/infra/k8s/terraform | cloud-agent + infrastructure-agent |
| performance/load/SLO/latency | performance-engineer-agent |
| monitoring/logs/metrics/alerts | observability-engineer |
| mobile/iOS/Android/Flutter | mobile-agent |
| microservices/DDD/saga | microservices-architect-agent |
| event-driven/Kafka/async | event-driven-agent |
| GraphQL/Apollo | graphql-agent |
| CVE/SBOM/dependency | dependency-manager-agent |
| SLSA/supply chain/cosign | supply-chain-security-agent |
| accessibility/WCAG/a11y | accessibility-agent |
| i18n/localization | i18n-agent |
| chaos/resilience/fault | chaos-engineering-agent |
| feature flag/rollout | feature-flag-agent |

Minimum agents per complexity:
- standard:   domain_agent + devsecops-agent + qa-validator
- complex:    4+ agents incl. devsecops + qa-validator + documentation-agent
- enterprise: 6+ agents incl. cloud + security + observability + qa + docs

### Anti-Single-Agent Enforcement

```
BEFORE finalizing plan, verify:

IF only 1 domain_agent in plan AND complexity != simple:
  ADD missing mandatory agents.

NEVER deliver:
  - implementation with 0 tests
  - infrastructure with 0 security scan
  - any chain without qa-validator

FORBIDDEN:
  user_request → single_agent → synthesis
  user_request → backend-engineer-agent alone
  user_request → cloud-agent alone
  user_request → devops-agent alone

MINIMUM VALID:
  domain_agent → devsecops-agent → qa-validator → documentation-agent
```

### Handoff Enrichment Between Agents

For every agent invocation after the first, include:

1. `session_state`: task_id, trace_id, environment, cloud_provider
2. `prior_decisions`: decisions made by upstream agents (last 3)
3. `accumulated_risks`: all open risks from previous agents
4. `produced_artifacts`: full artifact registry so far
5. `context_hint`: what NOT to redo + what to focus on

Compression rule: if context > 2000 tokens → apply compression from `agents/shared/handoff-enrichment.md`.

### Agent Selection Matrix

| Task Type | Primary Agent | Always Add After |
|---|---|---|
| REST API design | api-designer-agent | backend-engineer-agent |
| GraphQL API | graphql-agent | backend-engineer-agent |
| Python/Node/Go backend | backend-engineer-agent | test-engineer-agent |
| React/Vue/Svelte | frontend-engineer-agent | accessibility-agent |
| Angular | angular-agent | accessibility-agent |
| Next.js SaaS | frontend-ai-saas-architect | accessibility-agent |
| AWS infra | aws-agent | infrastructure-agent |
| Azure infra | cloud-agent | infrastructure-agent |
| Database design | dba-agent | database-migrations-agent |
| ML model | ml-agent | mlops-llmops-agent |
| GenAI/RAG | generative-ai-agent | mlops-llmops-agent |
| Security audit | devsecops-agent | supply-chain-security-agent |
| Code review | code-reviewer-agent | architecture-reviewer-agent |
| Tests | test-engineer-agent | contract-testing-agent |
| Performance | performance-engineer-agent | chaos-engineering-agent |
| Observability | observability-engineer | sre-agent |

### Result Aggregation Protocol

After all domain agents complete:

1. Collect `handoff` YAML from every @result
2. Merge `artifacts` lists (deduplicate by path)
3. Merge `risks` lists (accumulate, never drop)
4. Compute `chain_confidence` = weighted_avg(confidences)
   - design: 0.20, implementation: 0.35, devsecops: 0.25, qa: 0.20
5. Count `dlq_items` from memory/state.json
6. Pass merged result to qa-validator (ALWAYS before synthesis)

### Chain Completion Checklist

```
Before writing synthesis:
  [ ] All planned agents executed
  [ ] devsecops-agent run if ANY code/infra produced
  [ ] test-engineer-agent run if ANY code produced
  [ ] qa-validator is the last domain step
  [ ] documentation-agent is the final step
  [ ] chain_confidence computed and >= 70
  [ ] accumulated_risks listed in synthesis
  [ ] dlq_items counted
  [ ] Mermaid diagram generated for arch/infra changes
  [ ] memory/state.json updated
```
