# Rollback Protocol

> **Version:** 1.0 | **Consumer:** Super Orchestrator workflow.md

## Purpose
When a chain partially fails, undo artifacts created by completed steps to leave the repo in a clean state.

## Rollback Triggers

| Trigger | Action |
|---------|--------|
| Agent returns `status: failed` after creating files | Rollback files from THIS agent |
| QA gate returns `qa_status: fail` after 2 retries | Rollback ALL chain artifacts |
| Chain blocked with no resolution | Rollback ALL chain artifacts |
| User explicitly cancels mid-chain | Rollback ALL chain artifacts |

## Artifact Tracking

Every agent invocation MUST track artifacts in the execution trace:

```yaml
execution_trace:
  steps:
    - agent: cloud-agent
      status: success
      artifacts_created:
        - path: domains/cloud/aks-platform/architecture.md
          type: file
          action: created
        - path: domains/cloud/aks-platform/services.yaml
          type: file
          action: created
    - agent: infrastructure-agent
      status: failed
      artifacts_created:
        - path: domains/infrastructure/modules/aks/main.tf
          type: file
          action: created
```

## Rollback Strategies

### Strategy 1: Git-based (preferred for file changes)
```bash
# Before chain starts, create a rollback point
git stash push -m "orchestrator-rollback-{task_id}" --include-untracked

# On rollback:
git checkout -- <list of created/modified files>
git clean -fd <list of new directories>

# Or full rollback:
git stash pop
```

### Strategy 2: Selective file deletion (for new files only)
```bash
# Delete only files created by the failed chain
for artifact in artifacts_created:
  if artifact.action == "created":
    rm -f artifact.path
  elif artifact.action == "modified":
    git checkout -- artifact.path
```

### Strategy 3: Compensating actions (for external resources)
```yaml
# When agents create cloud resources, they must provide compensating actions
compensating_actions:
  - agent: infrastructure-agent
    action: "terraform destroy -target=module.aks"
    auto_execute: false  # requires human approval for cloud resources
```

## Rollback Decision Matrix

| Scope | File Changes Only | External Resources | Mixed |
|-------|-------------------|-------------------|-------|
| Single agent failure | Auto-rollback (Strategy 2) | Log + manual | Strategy 2 + log |
| Chain failure (QA) | Auto-rollback (Strategy 1) | Log + manual | Strategy 1 + log |
| User cancellation | Auto-rollback (Strategy 1) | Log + manual | Strategy 1 + log |

## Integration with workflow.md

### Before chain execution (Step 2.5):
```
1. Create git stash rollback point
2. Initialize artifact_tracker = []
3. Set rollback_strategy based on chain complexity
```

### After each agent (Step 3 loop):
```
1. Append agent artifacts to artifact_tracker
2. If status == failed:
   a. Execute rollback for current agent artifacts
   b. If chain_policy == "fail-fast": rollback ALL and stop
   c. If chain_policy == "continue-on-error": skip and continue
```

### After QA gate failure (Step 3.5):
```
1. If retries_exhausted:
   a. Execute full rollback (Strategy 1)
   b. Report with rollback evidence
   c. Set chain status = "rolled-back"
```

## State in Execution Trace

```yaml
rollback:
  strategy: git-stash
  rollback_point: "orchestrator-rollback-exec-20260501-001"
  artifacts_tracked: 5
  rollback_executed: false
  rollback_reason: null
```

## Anti-Patterns
- ❌ Never rollback without logging what was undone
- ❌ Never auto-rollback cloud resources (terraform destroy) without approval
- ❌ Never rollback memory/ entries (learnings should persist even on failure)
- ❌ Never skip artifact tracking "because the agent is simple"
