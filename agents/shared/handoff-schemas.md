# Handoff Data Schemas

Central typed reference for all `handoff_data` fields exchanged between platform-core agents.  
Protocol: AIP v1 | Source of truth: `agents/catalog/agents.yaml`

**Schema version: 2.0** (2026-04-15)

> **Versioning**: This schema uses semantic versioning. Increment MAJOR for breaking field removals/renames, MINOR for new optional fields. All agents should declare `handoff_schema_version: "2.0"` in their @result.

**Rules:**
- All field names use `snake_case`.
- Secret values are NEVER placed in handoff — only `*_ref` keys (e.g. `connection_string_ref: vault://path`).
- Array fields always use YAML lists, never comma-separated strings.
- Paths are always repo-relative (never absolute filesystem paths).
- Use `null` for unknown optional fields — do not omit required fields.

## Handoff Envelope (Required Wrapper)

Every `@result` handoff block MUST include these envelope fields:

| Field | Type | Required | Example | Description |
|---|---|---|---|---|
| `handoff_schema_version` | string | ✅ | `"2.0"` | Schema version this handoff conforms to |
| `agent_spec_version` | string | ✅ | `"2026-05-01"` | Date of the agent spec that produced this |
| `produced_by` | string | ✅ | `"cloud-agent"` | Agent name that produced this handoff |
| `consumed_by` | string[] | ❌ | `["infrastructure-agent"]` | Expected downstream consumers |

**Validation rule:** If `handoff_schema_version` in received handoff doesn't match current schema version, log a warning but continue (backward compatible). If MAJOR version differs (e.g., "1.x" vs "2.x"), block and escalate.

Example envelope:
```yaml
handoff:
  # Envelope (always present)
  handoff_schema_version: "2.0"
  agent_spec_version: "2026-05-01"
  produced_by: cloud-agent
  consumed_by: [infrastructure-agent, cost-agent]

  # Payload (agent-specific fields below)
  region: eastus
  provider: azure
  services: [aks, acr, keyvault]
```

---

## cloud-agent → downstream

Fields produced by `cloud-agent` and consumed by `infrastructure-agent`, `cost-agent`.

| Field | Type | Required | Example | Description |
|---|---|---|---|---|
| `region` | string | ✅ | `eastus` | Primary cloud region |
| `provider` | enum: `azure`\|`aws`\|`gcp` | ✅ | `azure` | Cloud provider |
| `services` | string[] | ✅ | `["aks","acr","keyvault","vnet"]` | Selected cloud services |
| `network_topology` | enum: `hub-spoke`\|`vnet`\|`vpc`\|`vwan` | ✅ | `hub-spoke` | Network design pattern |
| `availability_zones` | string[] | ✅ | `["1","2","3"]` | Target availability zones |
| `subscription_id_ref` | secret-ref | ❌ | `vault://subs/prod` | Reference to subscription/account ID (never value) |
| `compliance_scope` | string[] | ❌ | `["pci","hipaa"]` | Active compliance frameworks |
| `adr_path` | string | ❌ | `domains/knowledge/docs/decisions/ADR-2026-001.md` | Architecture Decision Record path |
| `secondary_region` | string | ❌ | `westus2` | Secondary region for geo-redundancy |

---

## infrastructure-agent → downstream

Fields produced by `infrastructure-agent` and consumed by `devops-agent`, `devsecops-agent`, `sre-agent`, `cost-agent`.

| Field | Type | Required | Example | Description |
|---|---|---|---|---|
| `module_path` | string | ✅ | `domains/infrastructure/modules/aks` | Terraform module root path |
| `cluster_name` | string | ❌ | `prod-eastus-aks-001` | Kubernetes cluster name |
| `namespace` | string | ❌ | `platform` | Default Kubernetes namespace |
| `helm_chart` | string | ❌ | `domains/delivery/helm/myservice` | Helm chart path |
| `vnet_name` | string | ❌ | `vnet-prod-eastus-001` | VNet/VPC name |
| `registry` | string | ❌ | `prodacreastus.azurecr.io` | Container registry URL |
| `resource_group` | string | ❌ | `rg-prod-eastus-001` | Azure resource group name |
| `tf_outputs` | object | ❌ | `{resource_group: rg-prod-eastus-001}` | Key Terraform output values |
| `state_backend` | string | ❌ | `stprodtfstate/prod` | State backend storage location |

---

## devops-agent → downstream

Fields produced by `devops-agent` and consumed by `devsecops-agent`, `observability-agent`.

| Field | Type | Required | Example | Description |
|---|---|---|---|---|
| `pipeline_path` | string | ✅ | `.github/workflows/deploy-prod.yml` | CI/CD pipeline file path |
| `registry` | string | ✅ | `prodacreastus.azurecr.io` | Container registry URL |
| `deploy_target` | string | ✅ | `prod-eastus-aks-001/platform` | `cluster/namespace` deploy destination |
| `image_tag_strategy` | enum: `sha`\|`semver`\|`latest` | ✅ | `sha` | Container image tagging strategy |
| `secrets_ref` | string[] | ✅ | `["AZURE_CREDENTIALS","ACR_TOKEN"]` | Secret names referenced (never values) |
| `pipeline_platform` | enum: `github-actions`\|`azure-devops`\|`gitlab-ci` | ❌ | `github-actions` | CI/CD platform used |
| `environments` | string[] | ❌ | `["dev","staging","prod"]` | Deployment environments defined |

---

## devsecops-agent → downstream

Fields produced by `devsecops-agent` and consumed by `infrastructure-agent` (fix), `documentation-agent`.

| Field | Type | Required | Example | Description |
|---|---|---|---|---|
| `compliance_status` | enum: `pass`\|`fail`\|`exception-required` | ✅ | `pass` | Overall security compliance verdict |
| `critical_findings` | number | ✅ | `0` | Count of critical severity findings |
| `high_findings` | number | ✅ | `2` | Count of high severity findings |
| `remediation_required` | string[] | ❌ | `["CVE-2024-001","SEC-005"]` | Finding IDs requiring fix before proceed |
| `exception_refs` | string[] | ❌ | `["exc-2026-001"]` | Approved policy exception document refs |
| `scan_artifacts` | string[] | ✅ | `["domains/security/reports/scan-001.md"]` | Paths to produced scan reports |

---

## sre-agent → downstream

Fields produced by `sre-agent` and consumed by `documentation-agent`.

| Field | Type | Required | Example | Description |
|---|---|---|---|---|
| `slo_target` | string | ✅ | `99.9%` | Service availability SLO target |
| `error_budget` | string | ✅ | `43.2 minutes/month` | Error budget for the SLO period |
| `on_call_doc` | string | ✅ | `domains/sre/runbooks/api-service-runbook.md` | On-call runbook path |
| `mttr_target` | string | ❌ | `30m` | Mean time to recover target |
| `alert_channels` | string[] | ✅ | `["pagerduty","slack-#platform-ops"]` | Alert routing destinations |
| `slo_path` | string | ❌ | `domains/sre/slos/api-service-slos.yaml` | SLO definition file path |

---

## observability-agent / observability-engineer → downstream

Fields produced by observability agents and consumed by `sre-agent`, `documentation-agent`.

| Field | Type | Required | Example | Description |
|---|---|---|---|---|
| `dashboard_uid` | string | ❌ | `abc123def` | Grafana dashboard UID |
| `datasource_name` | string | ✅ | `Prometheus-prod` | Primary metrics datasource name |
| `alert_rules_path` | string | ❌ | `domains/observability/alerts/service.yaml` | Alert rules definition path |
| `dashboard_url` | string | ❌ | `https://grafana.example.com/d/abc123` | Dashboard URL |

---

## cost-agent → downstream

Fields produced by `cost-agent` and consumed by `documentation-agent`.

| Field | Type | Required | Example | Description |
|---|---|---|---|---|
| `estimated_monthly_cost` | string | ✅ | `$1,240/month` | Estimated total monthly cloud cost |
| `optimization_potential` | string | ✅ | `$340/month (27%)` | Identified savings with percentage |
| `reserved_instances_recommended` | boolean | ✅ | `true` | Whether Reserved Instances are cost-beneficial |
| `report_path` | string | ✅ | `domains/cost/reports/2026-q1-finops.md` | FinOps report file path |

---

## data-agent → downstream

Fields produced by `data-agent` and consumed by `devsecops-agent`, `observability-agent`, `documentation-agent`.

| Field | Type | Required | Example | Description |
|---|---|---|---|---|
| `pipeline_type` | enum: `batch`\|`streaming`\|`hybrid` | ✅ | `streaming` | Pipeline execution model |
| `source` | string | ✅ | `kafka:events-prod` | Data source reference |
| `destination` | string | ✅ | `synapse:dw-prod` | Data destination reference |
| `pipeline_path` | string | ✅ | `domains/data/pipelines/events/` | Pipeline definition directory path |
| `has_pii` | boolean | ✅ | `true` | Whether pipeline handles PII data |

---

## dba-agent → downstream

Fields produced by `dba-agent` and consumed by `devsecops-agent`, `documentation-agent`.

| Field | Type | Required | Example | Description |
|---|---|---|---|---|
| `db_engine` | enum: `postgres`\|`mysql`\|`mssql`\|`cosmosdb` | ✅ | `postgres` | Database engine |
| `connection_string_ref` | secret-ref | ✅ | `vault://db/prod-connection` | Vault reference to connection string (NEVER actual value) |
| `backup_schedule` | string | ✅ | `0 2 * * *` | Backup cron expression (UTC) |
| `migration_path` | string | ✅ | `domains/dba/migrations/` | Migration scripts directory path |
| `ha_config` | enum: `zone-redundant`\|`geo-redundant`\|`single` | ✅ | `zone-redundant` | High availability configuration |

---

## ai-agent → downstream

Fields produced by `ai-agent` and consumed by `devsecops-agent`, `observability-agent`, `documentation-agent`.

| Field | Type | Required | Example | Description |
|---|---|---|---|---|
| `model_endpoint` | string | ✅ | `https://mymodel.azureml.net/score` | Model inference endpoint URL |
| `framework` | enum: `pytorch`\|`tensorflow`\|`onnx`\|`langchain`\|`semantic-kernel` | ✅ | `langchain` | ML/AI framework |
| `serving_type` | enum: `batch`\|`realtime`\|`serverless` | ✅ | `realtime` | Model serving pattern |
| `training_pipeline_path` | string | ❌ | `domains/ai/pipelines/train.py` | Training pipeline file path |

---

## sysadmin-agent → downstream

Fields produced by `sysadmin-agent` and consumed by `devsecops-agent`, `documentation-agent`.

| Field | Type | Required | Example | Description |
|---|---|---|---|---|
| `target_host` | string | ✅ | `vm-prod-eastus-001` | Target hostname |
| `os_distribution` | string | ✅ | `ubuntu-22.04` | OS name and version |
| `hardening_applied` | string[] | ✅ | `["CIS-L1","auditd","fail2ban","ufw"]` | Security controls applied |
| `automation_script` | string | ✅ | `domains/sysadmin/hardening-ubuntu.sh` | Idempotent automation script path |

---

## qa-validator → downstream

Fields consumed and produced by `qa-validator` (invoked by orchestrator with full `accumulated_handoff`).

### Input (consumed from `accumulated_handoff`)

| Field | Type | Source | Required | Usage |
|---|---|---|---|---|
| `produced_artifacts` | `{type, path}[]` | all upstream agents | ✅ | Lista de artefactos a validar |
| `task_id` | string | orchestrator session | ✅ | Nombre del reporte: `domains/qa/reports/qa-<task_id>.md` |
| `endpoints` | string[] | any upstream agent | ❌ | URLs HTTP/HTTPS a verificar con curl |
| `commands_to_verify` | string[] | any upstream agent | ❌ | Comandos a verificar en seco |

### Output (handoff_data producido)

| Field | Type | Required | Example | Description |
|---|---|---|---|---|
| `qa_status` | enum: `pass`\|`pass-with-warnings`\|`fail` | ✅ | `pass` | Resultado global del gate de calidad |
| `broken_items` | `{artifact, check, error, fix_hint}[]` | ✅ | `[]` | Artefactos que fallaron validación (bloquean entrega) |
| `warnings` | `{artifact, check, note}[]` | ✅ | `[]` | Items con checks skipped o lints menores |
| `passed_items` | `{artifact, check}[]` | ✅ | `[...]` | Artefactos validados sin error |
| `validation_evidence` | `{artifact, check, command, exit_code, result, output}[]` | ✅ | `[...]` | Evidencia completa de cada check ejecutado |
| `qa_report_path` | string | ✅ | `domains/qa/reports/qa-exec-20260408-001.md` | Path al reporte de QA generado |

---

## documentation-agent → downstream

Fields produced by `documentation-agent` (terminal agent — typically no downstream consumers).

| Field | Type | Required | Example | Description |
|---|---|---|---|---|
| `docs_produced` | string[] | ✅ | `["domains/knowledge/docs/adr-001.md"]` | All documentation file paths |
| `adr_ids` | string[] | ❌ | `["ADR-2026-001"]` | Architecture Decision Record IDs |
| `runbook_paths` | string[] | ❌ | `["domains/sre/runbooks/api-service.md"]` | Runbook file paths |

---

## Definition of Done (DoD) per Agent

Each agent MUST self-evaluate these criteria before returning `status: success`. If any criterion fails, the agent returns `status: partial` with explanation.

| Agent | DoD Criteria |
|---|---|
| `cloud-agent` | ✅ `region` + `provider` + `services` all populated; ADR produced if scope > 2 services; network_topology selected |
| `infrastructure-agent` | ✅ All `.tf` files pass `terraform fmt` + `terraform validate` mentally; outputs match handoff contract; naming conventions applied |
| `devops-agent` | ✅ Pipeline YAML is valid; no `@latest` tags; secrets use `secrets.*` refs; rollback mechanism present; environments defined |
| `devsecops-agent` | ✅ All artifacts scanned; 0 critical findings (or approved exception); compliance_status populated; scan report produced |
| `sre-agent` | ✅ SLO/SLI defined; error budget calculated; runbook produced; alert channels configured |
| `observability-agent` | ✅ Dashboard provisioned or defined; datasource verified; alert rules with thresholds |
| `cost-agent` | ✅ Estimated monthly cost calculated; optimization opportunities listed; RI recommendation made |
| `data-agent` | ✅ Pipeline definition valid; source/destination verified; PII flag evaluated |
| `dba-agent` | ✅ Schema defined; backup schedule set; HA config selected; connection_string uses vault ref |
| `ai-agent` | ✅ Model endpoint defined; framework selected; serving pattern chosen |
| `documentation-agent` | ✅ At least 1 doc artifact produced; references all upstream artifacts; ADR follows template |
| `qa-validator` | ✅ Every artifact in `produced_artifacts` has a validation_evidence entry; qa_status populated |

**Self-evaluation rule:** Before returning `@result`, every agent MUST check its DoD row. If ≥1 criterion is unmet and cannot be fixed, set `status: partial` and list unmet criteria in `risks[]`.

---

## Parallel Execution Contract

When agents are marked `parallel_with: [...]` in the execution plan, they MUST follow these rules:

### Output Isolation
- Parallel agents MUST NOT write to the same directory.
- If conflict is detected, the orchestrator serializes execution for those agents.

### Handoff Merge Rules
When parallel agents complete, the orchestrator merges their `handoff` fields:
```yaml
merge_rules:
  same_key_different_value: "last_wins with warning"
  array_fields: "concatenate and deduplicate"
  object_fields: "deep_merge"
  conflicts: "log to open_risks, prefer higher-confidence agent"
```

### Runtime Capabilities

| Runtime | Parallel Support | Mechanism |
|---------|-----------------|-----------|
| Copilot CLI | Sequential only | Skills invoked one at a time |
| OpenCode | Limited parallel | `@mention` can spawn concurrent |
| Codex | Background agents | `mode: background` for independent tasks |
| Gemini | Sequential only | Single-thread execution |
| VS Code Chat | Sequential only | Single chat flow |

**Auto-parallel rule:** When the runtime supports parallelism AND agents have no shared dependencies (no overlapping `receives_from`), execute in parallel. Otherwise, serialize but maintain the declared dependency graph.

---

## Chain Field Mapping Reference

Exact fields flowing between agents in standard chain patterns. Use this to validate handoff compatibility.

### cloud → infrastructure → devops → devsecops

```
cloud-agent produces:
  region, provider, services, network_topology, availability_zones → infrastructure-agent consumes all

infrastructure-agent produces:
  module_path, resource_names, cluster_name, namespace,
  helm_chart, registry, tfstate_backend → devops-agent consumes all

devops-agent produces:
  pipeline_path, registry, image_tag, deploy_strategy,
  environments → devsecops-agent consumes pipeline_path, registry
```

### any agent → qa-validator

```
All agents produce: artifacts[] (list of file paths)
qa-validator consumes: produced_artifacts[] (accumulated list from all prior @results)
```

### any agent → documentation-agent

```
All agents produce: artifacts[] with paths
documentation-agent consumes: accumulated artifacts[] from all prior steps
```
