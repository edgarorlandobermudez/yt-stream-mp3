# Orchestrator Examples — Templates for Auditable Execution

> Standard templates for `execution_plan`, `@invoke`, and `@result` blocks.
> Use these as reference for consistent, auditable orchestration.

---

## 1. Execution Plan Template

```yaml
execution_plan:
  # --- Identity ---
  task_id: exec-YYYYMMDD-NNN              # Unique task identifier
  created_at: "2026-04-22T08:00:00Z"
  
  # --- Routing ---
  user_intent: |
    <Original user request verbatim>
  canonical_request: |
    <Normalized request after prompt-architect-agent, if activated>
  routing_confidence: 85                   # 0-100
  
  # --- Pattern ---
  pattern: sequential                      # sequential | parallel | fan-out | review-fix
  
  # --- Steps ---
  total_steps: 5
  steps:
    - step: 1
      agent: cloud-agent
      invoke_as: cloud-agent               # Exact name for @invoke
      phase: design                        # design | implement | validate | document
      match_confidence: 90
      depends_on: []
      parallel_with: []
      timeout_ms: 300000
      retry_policy: default
      expected_outputs:
        - architecture_decision
        - service_list
        - region
    
    - step: 2
      agent: infrastructure-agent
      invoke_as: infrastructure-agent
      phase: implement
      match_confidence: 88
      depends_on: [cloud-agent]
      parallel_with: []
      timeout_ms: 600000                   # Longer for Terraform
      retry_policy:
        max_attempts: 3
        backoff: exponential
      expected_outputs:
        - terraform_module
        - helm_charts
    
    - step: 3
      agent: devsecops-agent
      invoke_as: devsecops-agent
      phase: validate
      match_confidence: 95
      depends_on: [infrastructure-agent]
      parallel_with: []
      mandatory: true                      # Cannot skip
      timeout_ms: 180000
      expected_outputs:
        - security_report
        - compliance_status
    
    - step: 4
      agent: qa-validator
      invoke_as: qa-validator
      phase: validate
      mandatory: true                      # ALWAYS required
      depends_on: [devsecops-agent]
      timeout_ms: 120000
      expected_outputs:
        - qa_status
        - broken_items
    
    - step: 5
      agent: documentation-agent
      invoke_as: documentation-agent
      phase: document
      depends_on: [qa-validator]           # Always after QA
      timeout_ms: 180000
      expected_outputs:
        - adr
        - runbook
  
  # --- Policies ---
  policies_applied:
    - domains/security/enterprise-policies/security-policy.md
    - domains/security/enterprise-policies/naming-conventions.md
    - domains/security/enterprise-policies/tagging-policy.md
```

---

## 2. @invoke Template

Standard format for invoking an agent:

```yaml
@invoke <agent-name>
# --- Trace Context ---
trace_id: "abc123def456..."               # 32-char hex, same for entire chain
span_id: "span-003"                       # Unique per invocation
parent_span_id: "span-001"                # Orchestrator's span

# --- Task Packet ---
task_packet:
  task_id: exec-20260422-001
  step: 2
  phase: implement                        # design | implement | validate | document
  
  # --- Request ---
  request: |
    <Clear, specific task description>
  
  # --- Context from Previous Agents ---
  context:
    upstream_agent: cloud-agent
    upstream_handoff:
      region: eastus
      provider: azure
      services: [aks, acr, keyvault]
    user_intent: |
      <Original user request>
    constraints:
      - domains/security/enterprise-policies/terraform-policy.md
  
  # --- Expected Outputs ---
  expected_outputs:
    - terraform_module
    - helm_charts
    - variables_file
  
  # --- Retry Context (if retry) ---
  retry_attempt: 1                        # Omit if first attempt
  previous_error: ""                      # Error from previous attempt
  adjusted_context:
    reduce_scope: false
    add_hints: false

# --- Timeout ---
timeout_ms: 600000

# --- Flags ---
dry_run: false                            # true = validate without writing files
```

---

## 3. @result Template

Standard format for agent responses:

```yaml
@result <agent-name> → orchestrator
# --- Trace Context ---
trace_id: "abc123def456..."
span_id: "span-003"
parent_span_id: "span-001"

# --- Status ---
status: success                           # success | partial | blocked | failed
confidence: 88                            # 0-100: Agent's confidence in output

# --- Timing ---
started_at: "2026-04-22T08:02:16.000Z"
completed_at: "2026-04-22T08:05:45.000Z"
duration_ms: 209000

# --- Scope ---
scope: "Created Terraform module for AKS with 3 node pools"

# --- Artifacts Produced ---
artifacts:
  - type: terraform
    path: domains/infrastructure/terraform/modules/aks-platform/main.tf
    checksum: "sha256:abc123..."
  - type: terraform
    path: domains/infrastructure/terraform/modules/aks-platform/variables.tf
    checksum: "sha256:def456..."
  - type: helm
    path: domains/infrastructure/helm/aks-platform/Chart.yaml
    checksum: "sha256:789xyz..."

# --- Findings ---
findings:
  - severity: info
    message: "Created 3 node pools: system, workload, spot"
  - severity: warning
    message: "Consider adding autoscaling for workload pool"

# --- Risks ---
risks:
  - risk: "Spot instances may be evicted"
    mitigation: "Pod disruption budgets configured"
    severity: low

# --- Compliance ---
compliance:
  checked:
    - policy: security-policy.md
      status: pass
    - policy: naming-conventions.md
      status: pass
  critical_findings: 0
  warnings: 1

# --- Handoff Data (for next agent) ---
handoff:
  module_path: "domains/infrastructure/terraform/modules/aks-platform"
  provider: azure
  region: eastus
  k8s_version: "1.29"
  node_pools:
    - name: system
      vm_size: Standard_D4s_v3
      count: 3
    - name: workload
      vm_size: Standard_D8s_v3
      min_count: 2
      max_count: 10
    - name: spot
      vm_size: Standard_D4s_v3
      priority: Spot
  networking:
    type: azure-cni-overlay
    service_cidr: "10.0.0.0/16"
    pod_cidr: "10.244.0.0/16"

# --- Proactive Improvements (PMP) ---
proactive_improvements:
  - id: PMP-INFRA-001
    dimension: cost
    severity: medium
    title: "Add spot instance fallback for cost savings"
    context: "Workload pool uses on-demand instances only"
    finding: "Could reduce costs 60-90% with spot instances"
    recommendation: |
      Add spot node pool with fallback to on-demand:
      ```hcl
      resource "azurerm_kubernetes_cluster_node_pool" "spot" {
        priority        = "Spot"
        eviction_policy = "Delete"
        spot_max_price  = -1
      }
      ```
    effort: s
    value: high
  
  - id: PMP-INFRA-002
    dimension: rel
    severity: low
    title: "Configure pod disruption budgets"
    context: "No PDBs defined for workloads"
    finding: "Workloads may be disrupted during node upgrades"
    recommendation: "Add PDB with minAvailable: 1 for critical services"
    effort: xs
    value: medium

# --- Next Agent(s) ---
next: [devops-agent, observability-agent]

# --- Confidence Factors ---
confidence_factors:
  - factor: "All required inputs present"
    impact: +15
  - factor: "Terraform validated successfully"
    impact: +20
  - factor: "Matches established patterns"
    impact: +10
  - factor: "Missing cost estimates"
    impact: -7
```

---

## 4. QA Validator @result Template

Special template for mandatory QA gate:

```yaml
@result qa-validator → orchestrator
trace_id: "abc123def456..."
span_id: "span-006"

status: pass                              # pass | pass-with-warnings | fail
qa_status: pass-with-warnings

# --- Validation Summary ---
validation_summary:
  total_artifacts: 8
  validated: 8
  passed: 7
  warnings: 1
  broken: 0

# --- Detailed Results ---
validation_results:
  - artifact: domains/infrastructure/terraform/modules/aks-platform/main.tf
    checks:
      - check: syntax
        status: pass
      - check: security_scan
        status: pass
      - check: naming_conventions
        status: pass
  
  - artifact: .github/workflows/deploy.yaml
    checks:
      - check: syntax
        status: pass
      - check: security_scan
        status: warning
        message: "Consider pinning action versions"

# --- Broken Items (if any) ---
broken_items: []
# Example if failing:
# broken_items:
#   - artifact: main.tf
#     check: syntax
#     error: "Line 45: unexpected token"
#     originating_agent: infrastructure-agent

# --- QA Report ---
artifacts:
  - type: qa_report
    path: domains/qa/reports/qa-exec-20260422-001.md

handoff:
  qa_status: pass-with-warnings
  ready_for_synthesis: true

next: [documentation-agent]
```

---

## 5. Error @result Template

When an agent fails:

```yaml
@result <agent-name> → orchestrator
trace_id: "abc123def456..."
span_id: "span-003"

status: failed
confidence: 0

# --- Error Details ---
error:
  type: validation_failed
  message: "Terraform plan failed: invalid resource reference"
  code: "TF_INVALID_REF"
  retryable: true
  
  # --- Stack Trace ---
  stack_trace: |
    Error: Reference to undeclared resource
    
      on main.tf line 45, in resource "azurerm_private_endpoint" "kv":
      45:   subnet_id = azurerm_subnet.private.id
    
    A managed resource "azurerm_subnet" "private" has not been declared.

# --- Partial Work (if any) ---
partial_artifacts:
  - type: terraform
    path: domains/infrastructure/terraform/modules/aks-platform/main.tf
    status: incomplete
    note: "Missing subnet dependency"

# --- Suggested Fix ---
suggested_fix: |
  Add subnet resource before private endpoint:
  ```hcl
  resource "azurerm_subnet" "private" {
    name                 = "snet-private"
    resource_group_name  = azurerm_resource_group.main.name
    virtual_network_name = azurerm_virtual_network.main.name
    address_prefixes     = ["10.0.1.0/24"]
  }
  ```

# --- Retry Hint ---
retry_hint:
  should_retry: true
  adjusted_context:
    add_hints: true
    hint: "Ensure subnet resource is declared before private endpoint"

handoff: {}
next: []
```

---

## 6. Naming Clarification

| User-Facing Name | Internal Catalog Name | Same Orchestrator? |
|------------------|----------------------|-------------------|
| `super-orchestrator` | `platform-orchestrator` | ✅ Yes |
| `/agent super-orchestrator` | `invoke_as: platform-orchestrator` | ✅ Yes |
| `skill: "super-orchestrator"` | `skill_file: .github/skills/super-orchestrator/SKILL.md` | ✅ Yes |

**Rule:** Always use `super-orchestrator` when invoking from CLI/Codex/VS Code.
The internal catalog uses `platform-orchestrator` for historical reasons, but both route to the same workflow.

---

## Usage

Copy these templates when:

1. **Building execution plans** — Use Template 1
2. **Invoking agents** — Use Template 2
3. **Returning results** — Use Template 3
4. **QA validation** — Use Template 4
5. **Handling errors** — Use Template 5
