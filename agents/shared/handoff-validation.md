# Handoff Validation

> **Purpose:** Pre-invocation field contract checks. Before invoking agent B, validate that agent A's
> `handoff_data` contains all required fields for B's INPUT Contract.
> **Who uses this:** `agents/orchestrator.md` Step 2.5 (between every agent invocation).
> **Related:** `agents/shared/handoff-schemas.md` for field type definitions.

---

## Why This Exists

Agents fail silently when invoked with incomplete handoffs:
- infrastructure-agent invoked without `region` → produces wrong resource group names
- devops-agent invoked without `module_path` → cannot reference correct Terraform modules
- documentation-agent invoked without `artifacts` → produces empty documentation

Validation at orchestrator level catches these before wasting agent calls.

---

## Validation Step (Step 2.5)

Before invoking ANY agent, run this check:

```
FOR each transition (agent_A → agent_B):
  required_fields = HANDOFF_CONTRACTS[agent_A][agent_B]
  missing = [f for f in required_fields if f not in handoff_data]
  
  IF missing:
    → Re-invoke agent_A with phase: fix, missing_fields: [list]
    → Max 1 re-invocation
    IF still missing after fix:
      → Log in DLQ: {source: agent_A, target: agent_B, missing_fields: [...]}
      → Escalate via escalation-protocol.md Level 2
  ELSE:
    → Proceed to invoke agent_B
```

---

## Handoff Contracts per Agent Pair

### cloud-agent → infrastructure-agent

**Required fields:**
```yaml
region:          string   # e.g. "eastus"
provider:        string   # azure | aws | gcp | multi
services:        list     # e.g. [aks, acr, keyvault]
environment:     string   # dev | staging | prod
resource_group:  string   # naming-conventions compliant name
```

**Optional but enriches result:**
```yaml
network_topology: string
compliance_requirements: list
cost_budget: string
```

### infrastructure-agent → devops-agent

**Required fields:**
```yaml
module_path:      string   # repo-relative path to Terraform module
resource_names:   list     # names of created/planned resources
provider:         string
environment:      string
```

### infrastructure-agent → devsecops-agent

**Required fields:**
```yaml
module_path:      string
provider:         string
iac_type:         string   # terraform | helm | bicep | pulumi
```

### devops-agent → devsecops-agent

**Required fields:**
```yaml
pipeline_path:    string   # repo-relative path to pipeline file
registry:         string   # container registry URL or name
environment:      string
```

### api-designer-agent → backend-engineer-agent

**Required fields:**
```yaml
openapi_spec_path: string   # path to OpenAPI/AsyncAPI spec
api_style:         string   # REST | GraphQL | gRPC | WebSocket
endpoints:         list     # endpoint names/paths
authentication:    string   # JWT | OAuth2 | API-Key | mTLS
```

### backend-engineer-agent → test-engineer-agent

**Required fields:**
```yaml
source_path:       string   # path to generated code
language:          string   # python | java | typescript | go | etc.
framework:         string   # fastapi | django | spring | express | etc.
api_style:         string
```

### backend-engineer-agent → devsecops-agent

**Required fields:**
```yaml
source_path:       string
language:          string
dependencies:      list     # package names used
```

### ANY agent → qa-validator

**Required fields:**
```yaml
produced_artifacts: list   # all artifact paths to validate
task_id:            string
```

**Optional but used when available:**
```yaml
endpoints:          list   # HTTP endpoints to test with curl
expected_schemas:   list   # JSON schema paths for contract testing
```

### qa-validator → documentation-agent

**Required fields:**
```yaml
qa_status:          string   # pass | pass-with-warnings | fail
produced_artifacts: list
task_id:            string
```

### ANY agent → documentation-agent (final step)

**Required fields:**
```yaml
artifacts:          list   # non-empty — documentation cannot generate without artifacts
scope:              string
```

---

## Validation Helper (Pseudo-code Reference)

```python
HANDOFF_CONTRACTS = {
    ("cloud-agent", "infrastructure-agent"):   ["region", "provider", "services", "environment"],
    ("infrastructure-agent", "devops-agent"):  ["module_path", "resource_names", "provider", "environment"],
    ("infrastructure-agent", "devsecops-agent"): ["module_path", "provider", "iac_type"],
    ("devops-agent", "devsecops-agent"):       ["pipeline_path", "registry", "environment"],
    ("api-designer-agent", "backend-engineer-agent"): ["openapi_spec_path", "api_style", "endpoints", "authentication"],
    ("backend-engineer-agent", "test-engineer-agent"): ["source_path", "language", "framework", "api_style"],
    ("backend-engineer-agent", "devsecops-agent"):     ["source_path", "language", "dependencies"],
    ("*", "qa-validator"):                     ["produced_artifacts", "task_id"],
    ("qa-validator", "documentation-agent"):  ["qa_status", "produced_artifacts", "task_id"],
    ("*", "documentation-agent"):             ["artifacts", "scope"],
}

def validate_handoff(source_agent, target_agent, handoff_data):
    required = HANDOFF_CONTRACTS.get(
        (source_agent, target_agent),
        HANDOFF_CONTRACTS.get(("*", target_agent), [])
    )
    missing = [f for f in required if f not in handoff_data]
    return missing
```

---

## Handling Missing Fields

| Missing field | Auto-resolve strategy |
|---|---|
| `region` | Infer from `task_brief.cloud_provider` + request text; default `eastus` for Azure, `us-east-1` for AWS |
| `environment` | Default to `dev` from `task_brief.environment` |
| `provider` | Infer from agent domain and request keywords |
| `source_path` | Check last artifact in `memory/state.json` artifacts registry |
| `produced_artifacts` | Collect all artifact paths from previous `@result` blocks |
| `task_id` | Use current `execution.task_id` from state.json |

If auto-resolve produces a value → proceed (log assumption in state.json decisions[]).
If cannot auto-resolve → re-invoke source agent with `phase: fix, missing_fields: [list]`.

---

## Anti-Patterns

- ❌ Invoking agent B without checking the contract for (A→B) first
- ❌ Using `*` wildcard contracts as the only check for specific pairs
- ❌ Considering `null` / empty string as "field present" — validate non-empty
- ❌ Skipping validation when chain length > 5 (more agents = more risk of missing fields)
- ❌ Auto-resolving with wrong defaults for prod environments (always log assumption)

---

## Protocol Reference

- Field type definitions: `agents/shared/handoff-schemas.md`
- Escalation when validation fails: `agents/shared/escalation-protocol.md`
- Enrichment to fill gaps: `agents/shared/handoff-enrichment.md` Layer 1 (Repo Context)
