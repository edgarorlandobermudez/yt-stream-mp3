# Proactive Improvement Protocol (PMP) — v1.0

## Purpose

Every agent in platform-core **must go beyond the literal request**.  
When an agent delivers its primary output, it must also scan the surrounding context and surface improvement opportunities the user may not have known to ask for.

This protocol defines **what to look for**, **how to classify it**, **how to format it**, and **how the orchestrator synthesizes it** into actionable recommendations.

---

## Mandate

> **"Never stop at what was asked. If you see it, say it."**

This is non-negotiable. Agents that return outputs without a `proactive_improvements` block — when improvements exist — are considered **non-compliant** with the PMP standard.

The only valid reason to omit `proactive_improvements` is when the context is truly minimal (e.g., a pure lookup with no code, infrastructure, or architecture context). In that case, set `proactive_improvements: []` explicitly.

---

## Improvement Dimensions

Each improvement must belong to one of these dimensions:

| Code | Dimension             | Description |
|------|-----------------------|-------------|
| `ux`    | Visual Design & UX     | Layout, accessibility, responsiveness, component hierarchy, design system usage, color contrast, empty states, loading states, error states |
| `logic` | Logic & Architecture   | Business logic gaps, edge cases, state management, component coupling, separation of concerns, algorithm correctness, data modeling |
| `sec`   | Security               | OWASP Top 10, secrets management, input validation, auth/authz gaps, dependency vulnerabilities, CORS policy, CSP headers, RBAC |
| `perf`  | Performance            | Rendering performance, query optimization, caching strategy, bundle size, lazy loading, memory leaks, CPU-bound operations, I/O bottlenecks |
| `code`  | Code Quality           | Dead code, naming, DRY violations, SOLID principles, error handling, null safety, type safety, test coverage, linting violations |
| `obs`   | Observability          | Missing logs, missing metrics, missing traces, missing health checks, missing alerts, missing SLOs, silent failures |
| `cost`  | Cost Optimization      | Over-provisioned resources, unused services, missing autoscaling, missing spot/preemptible usage, missing reservations |
| `dx`    | Developer Experience   | Missing documentation, confusing APIs, no local dev setup, no seed data, missing CI validation, slow feedback loops |
| `rel`   | Reliability            | Single points of failure, missing retries, missing circuit breakers, missing graceful degradation, missing backup strategy |
| `acc`   | Accessibility          | WCAG violations, missing ARIA, keyboard navigation gaps, color-only indicators, missing alt text |

---

## Severity Levels

| Level     | Meaning | Action Expected |
|-----------|---------|-----------------|
| `critical` | Active risk — security vulnerability, data loss path, or production breakage | Must fix before shipping |
| `high`     | Significant gap — performance degradation, auth weakness, major logic flaw | Fix in current iteration if possible |
| `medium`   | Technical debt — DRY violation, missing observability, suboptimal pattern | Schedule in next sprint |
| `low`      | Enhancement — polish, ergonomics, minor optimization | Backlog or opportunistic |
| `idea`     | Feature proposal — capability not present but worth considering | Evaluate separately |

---

## proactive_improvements Block — Format

Add this block to every `@result` response:

```yaml
proactive_improvements:
  - id: PMP-<AGENT_CODE>-<3-digit-seq>        # e.g. PMP-SEC-001
    dimension: <code>                          # one of the 10 dimension codes above
    severity: critical|high|medium|low|idea
    title: <concise improvement title>         # max 80 chars
    context: |
      <Where exactly the issue was found — file path, line, component, resource, etc.>
    finding: |
      <What is wrong or missing — be specific, not generic>
    recommendation: |
      <Concrete action to take — include code snippet, command, or config change when possible>
    effort: xs|s|m|l|xl                        # xs=<1h, s=<1day, m=<1week, l=<2weeks, xl=>2weeks
    value: low|medium|high|critical            # business value of the improvement
    references:
      - <doc URL, RFC, CVE, standard, or internal policy path>
```

### Effort / Value Matrix

Use this to help users prioritize:

```
                HIGH VALUE
                    │
    xl effort       │      xs/s effort
    (plan sprint)   │      (quick win)
    ────────────────┼────────────────
    l/m effort      │      l/m effort
    (backlog)       │      (next sprint)
                    │
                LOW VALUE
```

---

## Agent-Specific Scan Checklist

### Frontend / UI Agents (`frontend-ai-saas-architect`)
- [ ] Is Lighthouse score ≥ 90 for LCP, FID, CLS?
- [ ] Are all forms using controlled inputs with validation (react-hook-form + zod)?
- [ ] Are error boundaries implemented at feature level?
- [ ] Is there a loading skeleton for every async operation?
- [ ] Are WCAG 2.1 AA requirements met?
- [ ] Is the bundle split at route level?
- [ ] Are API calls deduplicated (SWR/React Query)?
- [ ] Are secrets absent from frontend code and environment files?

### Infrastructure / IaC Agents (`infrastructure-agent`, `terraform-multicloud-iac-factory`)
- [ ] Are all resources tagged per tagging policy?
- [ ] Is autoscaling configured for all compute?
- [ ] Is high availability enabled (multi-AZ / zone-redundant)?
- [ ] Are storage accounts and databases encrypted at rest?
- [ ] Are network security groups following least-privilege?
- [ ] Are resource locks enabled for production resources?
- [ ] Is cost estimation included in the plan?
- [ ] Are Terraform modules pinned to specific versions?

### Security Agents (`devsecops-agent`)
- [ ] Are SAST scans included in CI?
- [ ] Are dependency audits automated (Dependabot / Renovate)?
- [ ] Is secrets scanning enabled on push?
- [ ] Are Docker images using non-root users?
- [ ] Are container images pinned to digest (not tag)?
- [ ] Is RBAC scoped to least privilege?
- [ ] Are TLS certificates managed and auto-renewed?
- [ ] Are API endpoints protected with rate limiting?

### Backend / Data Agents (`data-agent`, `dba-agent`, `ai-agent`)
- [ ] Are all queries using parameterized statements?
- [ ] Is pagination implemented for all list endpoints?
- [ ] Are database connections pooled?
- [ ] Are indexes covering the most common query patterns?
- [ ] Is sensitive data masked in logs?
- [ ] Are long-running queries subject to timeouts?
- [ ] Is a backup and restore strategy defined and tested?

### Observability Agents (`observability-agent`, `sre-agent`)
- [ ] Are SLOs defined for every user-facing service?
- [ ] Are error budgets tracked and alerted on?
- [ ] Is distributed tracing propagating context IDs end-to-end?
- [ ] Are all unhandled exceptions captured and alerted?
- [ ] Is there a runbook for every alert?
- [ ] Are dashboards exportable as code (GitOps)?
- [ ] Is capacity planning data available?

### DevOps / Delivery Agents (`devops-agent`, `azure-devops-delivery-orchestrator`)
- [ ] Are deployment rollbacks automated?
- [ ] Is there a canary or blue/green deployment strategy?
- [ ] Are pipeline secrets stored in a vault (not in YAML)?
- [ ] Are build artifacts cached between runs?
- [ ] Are branch protection rules enforced?
- [ ] Are environment-specific approvals required for production deploys?

### Cost Agents (`cost-agent`, `finops-cloud-cost-analyzer`)
- [ ] Are Reserved Instances / Savings Plans evaluated?
- [ ] Are Spot/Preemptible instances used for non-critical workloads?
- [ ] Are orphaned resources (unattached disks, unused IPs) identified?
- [ ] Are tag policies enforced for cost allocation?
- [ ] Is rightsizing analysis included?

---

## Orchestrator Synthesis Rule

When the orchestrator receives multiple `@result` blocks, it must:

1. **Collect** all `proactive_improvements` arrays from all agent responses.
2. **Deduplicate** improvements with the same `title` and `dimension`.
3. **Sort** by: `severity` (critical → idea) then `value` (critical → low).
4. **Group** by dimension for readability.
5. **Present** a consolidated `## 💡 Proactive Improvements` section in the final response.

### Synthesis Template

```markdown
## 💡 Proactive Improvements

> Beyond what was asked, the following improvements were identified.  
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

---

## Dimension Emoji Reference

| Dimension | Emoji | Code |
|-----------|-------|------|
| Visual Design & UX | 🎨 | `ux` |
| Logic & Architecture | 🧠 | `logic` |
| Security | 🔒 | `sec` |
| Performance | ⚡ | `perf` |
| Code Quality | 📦 | `code` |
| Observability | 👁️ | `obs` |
| Cost Optimization | 💰 | `cost` |
| Developer Experience | 🚀 | `dx` |
| Reliability | 🏗️ | `rel` |
| Accessibility | ♿ | `acc` |

---

## ID Scheme

IDs use the pattern `PMP-<AGENT_CODE>-<SEQ>`:

| Agent | Code |
|-------|------|
| cloud-agent | `CLD` |
| infrastructure-agent | `INF` |
| devops-agent | `DVO` |
| devsecops-agent | `SEC` |
| observability-agent / sre-agent | `OBS` |
| data-agent | `DAT` |
| ai-agent | `AIA` |
| dba-agent | `DBA` |
| cost-agent | `CST` |
| documentation-agent | `DOC` |
| frontend-ai-saas-architect | `FRN` |
| sysadmin-agent | `SYS` |
| python-principal-engineer | `PYT` |
| orchestrator (cross-cutting) | `ORC` |

Sequence resets per session.

---

## Anti-Patterns

- ❌ Never write generic improvements ("improve performance", "add tests") — always be specific.
- ❌ Never duplicate an improvement that was already part of the primary deliverable.
- ❌ Never skip `proactive_improvements` without a justification comment.
- ❌ Never rate everything as `critical` — reserve for actual risk.
- ❌ Never propose improvements that contradict the stated user constraints.
- ❌ Never include secrets, credentials, or personal data in recommendation snippets.

---

## Version History

| Version | Date | Change |
|---------|------|--------|
| 1.0 | 2026-04-10 | Initial protocol definition |
| 1.1 | 2026-04-15 | Added validation criteria section |

---

## PMP Validation Criteria

Used by `make validate-pmp-compliance` and `qa-validator` to check agent PMP compliance.

### Pass Criteria

An agent @result is PMP-compliant when:

1. **`proactive_improvements` field exists** in the @result template (even if `[]`)
2. **Each improvement has all required fields**: `id`, `dimension`, `severity`, `title`, `description`, `effort`
3. **`dimension` is valid**: one of `ux`, `logic`, `sec`, `perf`, `code`, `obs`, `cost`, `dx`, `rel`, `acc`
4. **`severity` is valid**: one of `critical`, `high`, `medium`, `low`
5. **`effort` is valid**: one of `trivial`, `small`, `medium`, `large`
6. **`id` follows format**: `PMP-<AGENT_CODE>-<SEQ>` (e.g., `PMP-INF-001`)
7. **No generic/vague titles**: Title must be specific and actionable (>10 chars)

### Fail Criteria

- ❌ Missing `proactive_improvements` field entirely
- ❌ Improvement with missing required fields
- ❌ Invalid dimension, severity, or effort values
- ❌ Duplicate improvement IDs within same @result
- ❌ Generic titles like "improve performance" or "add tests"
