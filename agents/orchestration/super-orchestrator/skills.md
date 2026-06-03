# Super Orchestrator — Skills

## Core Orchestration Skills

- **intent-classification**: Classify user requests into platform-core domains using routing-rules.md
- **execution-graph-planning**: Build sequential, parallel, fan-out, and review-fix execution graphs
- **agent-invocation (aip-v1)**: Issue `@invoke` task packets and collect `@result` packets
- **context-propagation**: Merge `handoff_data` across agents in a session context
- **result-aggregation**: Synthesize multiple `@result` packets into a coherent final response
- **policy-enforcement**: Apply enterprise-policies before agent execution
- **catalog-lookup**: Discover agents and skills from agents/catalog/agents.yaml and .atl registries
- **diagram-coordination**: Request draw.io diagrams when architecture or workflow changes occur
- **inventory-sync**: Keep super-orchestrator-inventory.md synchronized after agent ecosystem changes

## Delegated Skills (via @invoke)

The super-orchestrator delegates ALL domain-specific skills to specialist agents:

| Skill Area | Delegated To |
|---|---|
| Cloud architecture & landing zones | cloud-agent |
| Terraform, Kubernetes, networking | infrastructure-agent |
| CI/CD, containers, releases | devops-agent |
| Security scanning, compliance | devsecops-agent |
| Dashboards, alerts, metrics, logs | observability-agent / observability-engineer |
| SLOs, reliability, runbooks | sre-agent |
| ETL, streaming, data warehouse | data-agent |
| MLOps, model serving, LLMOps | ai-agent |
| Linux, shell, hardening | sysadmin-agent |
| Database design, backup, tuning | dba-agent |
| FinOps, cost optimization | cost-agent |
| ADRs, runbooks, onboarding | documentation-agent |
| Azure DevOps pipelines, boards | azure-devops-delivery-orchestrator |
