# Event-Driven Automation System

> Automated agent chains triggered by external events (webhooks, schedules, conditions).

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                     Event Sources                                    │
├─────────────┬─────────────┬─────────────┬─────────────┬─────────────┤
│   GitHub    │ Azure DevOps│    Slack    │   Schedule  │   Manual    │
│  Webhooks   │  Webhooks   │   Events    │   (Cron)    │  Triggers   │
└──────┬──────┴──────┬──────┴──────┬──────┴──────┬──────┴──────┬──────┘
       │             │             │             │             │
       └─────────────┴─────────────┴─────────────┴─────────────┘
                                   │
                                   ▼
                    ┌──────────────────────────────┐
                    │      Event Router            │
                    │  (Pattern Matching + Rules)  │
                    └──────────────┬───────────────┘
                                   │
                                   ▼
                    ┌──────────────────────────────┐
                    │    Agent Chain Executor      │
                    │  (Super-Orchestrator)        │
                    └──────────────┬───────────────┘
                                   │
                    ┌──────────────┴───────────────┐
                    ▼                              ▼
          ┌─────────────────┐            ┌─────────────────┐
          │  Agent Chain    │            │   Notification  │
          │  Execution      │            │   (Slack/Email) │
          └─────────────────┘            └─────────────────┘
```

---

## Event Types & Triggers

### GitHub Events

```yaml
github_events:
  pull_request.opened:
    chain: [code-reviewer-agent, self-reflection-agent]
    notify: slack
    conditions:
      - "base == 'main' OR base == 'dev'"
    
  pull_request.synchronize:
    chain: [code-reviewer-agent]
    conditions:
      - "draft == false"
    
  push:
    chain: [devsecops-agent]
    conditions:
      - "branch == 'main'"
    notify: slack
    
  issues.opened:
    chain: [master-planner-agent]
    conditions:
      - "labels contains 'needs-planning'"
    
  release.published:
    chain: [documentation-agent, observability-agent]
    notify: [slack, email]

  workflow_run.completed:
    chain: [sre-agent]
    conditions:
      - "conclusion == 'failure'"
    notify: slack
    priority: high
```

### Azure DevOps Events

```yaml
azuredevops_events:
  git.pullrequest.created:
    chain: [code-reviewer-agent, self-reflection-agent]
    notify: slack
    
  git.pullrequest.updated:
    chain: [code-reviewer-agent]
    conditions:
      - "status == 'active'"
    
  build.complete:
    chain: [observability-agent]
    conditions:
      - "result == 'failed'"
    notify: slack
    
  workitem.created:
    chain: [master-planner-agent]
    conditions:
      - "type == 'User Story' OR type == 'Bug'"

  release.deployment.completed:
    chain: [sre-agent, observability-agent]
    notify: [slack, email]
```

### Scheduled Events (Cron)

```yaml
scheduled_events:
  daily_security_scan:
    schedule: "0 6 * * *"  # 6 AM daily
    chain: [devsecops-agent, compliance-reporter-agent]
    notify: email
    
  weekly_cost_report:
    schedule: "0 9 * * 1"  # Monday 9 AM
    chain: [cost-agent, cost-forecast-agent]
    notify: [slack, email]
    
  weekly_dependency_check:
    schedule: "0 8 * * 3"  # Wednesday 8 AM
    chain: [dependency-manager-agent, supply-chain-security-agent]
    
  monthly_architecture_review:
    schedule: "0 10 1 * *"  # 1st of month, 10 AM
    chain: [architecture-reviewer-agent, repo-health-agent]
    notify: email

  daily_observability_check:
    schedule: "0 7 * * *"  # 7 AM daily
    chain: [observability-agent, sre-agent]
```

---

## Event Chain Definitions

### PR Review Chain
```yaml
chain_pr_review:
  name: "Automated PR Review"
  trigger: pull_request.opened
  steps:
    - agent: code-reviewer-agent
      timeout: 300
      on_failure: notify_and_continue
      
    - agent: devsecops-agent
      timeout: 180
      on_failure: block_pr
      
    - agent: self-reflection-agent
      timeout: 60
      
    - action: post_review_comment
      template: pr_review_template
      
    - action: set_pr_status
      status: "{{ 'approved' if score >= 70 else 'changes_requested' }}"
```

### Auto-Remediation Chain
```yaml
chain_auto_remediation:
  name: "Detect and Fix"
  trigger: security_alert
  steps:
    - agent: devsecops-agent
      task: "analyze_vulnerability"
      output: vulnerability_details
      
    - condition: "severity in ['critical', 'high']"
      then:
        - agent: backend-engineer-agent
          task: "generate_fix"
          input: "{{ vulnerability_details }}"
          output: fix_code
          
        - action: create_branch
          name: "fix/{{ vulnerability_id }}"
          
        - action: commit_changes
          files: "{{ fix_code.files }}"
          message: "fix: {{ vulnerability_details.title }}"
          
        - action: create_pr
          title: "[Auto-Fix] {{ vulnerability_details.title }}"
          body: "{{ fix_code.description }}"
          
        - action: notify
          channel: "#security-alerts"
          message: "Auto-fix PR created for {{ vulnerability_id }}"
```

---

## Webhook Receiver Endpoints

```yaml
webhooks:
  github:
    endpoint: /webhooks/github
    secret: $GITHUB_WEBHOOK_SECRET
    events: [pull_request, push, issues, release, workflow_run]
    
  azuredevops:
    endpoint: /webhooks/azuredevops
    auth: basic
    events: [git.pullrequest.*, build.complete, workitem.*]
    
  slack:
    endpoint: /webhooks/slack
    signing_secret: $SLACK_SIGNING_SECRET
    events: [app_mention, message.channels]
    
  custom:
    endpoint: /webhooks/custom
    auth: bearer
    events: [*]
```

---

## Notification Templates

### Slack Templates

```yaml
slack_templates:
  pr_review_complete:
    blocks:
      - type: header
        text: "🔍 PR Review Complete"
      - type: section
        fields:
          - "*PR:* {{ pr_title }}"
          - "*Score:* {{ score }}/10"
          - "*Critical:* {{ critical_count }}"
          - "*Status:* {{ decision }}"
      - type: actions
        elements:
          - type: button
            text: "View PR"
            url: "{{ pr_url }}"
          - type: button
            text: "View Report"
            url: "{{ report_url }}"

  security_alert:
    blocks:
      - type: header
        text: "🚨 Security Alert"
      - type: section
        text: "{{ vulnerability_title }}"
        fields:
          - "*Severity:* {{ severity }}"
          - "*File:* {{ file_path }}"
      - type: actions
        elements:
          - type: button
            text: "View Details"
            url: "{{ alert_url }}"
            style: danger

  build_failure:
    blocks:
      - type: header
        text: "❌ Build Failed"
      - type: section
        fields:
          - "*Pipeline:* {{ pipeline_name }}"
          - "*Branch:* {{ branch }}"
          - "*Error:* {{ error_summary }}"
```

---

## Condition Expressions

```yaml
conditions:
  # String matching
  - "branch == 'main'"
  - "base in ['main', 'dev', 'release/*']"
  - "title contains '[WIP]'"
  
  # Numeric comparisons
  - "changed_files > 50"
  - "score >= 70"
  - "critical_count == 0"
  
  # Boolean checks
  - "draft == false"
  - "security_sensitive == true"
  
  # List operations
  - "labels contains 'priority:high'"
  - "'security' in changed_paths"
  
  # Complex expressions
  - "(severity == 'critical' OR severity == 'high') AND auto_fix_available == true"
```

---

## Implementation Notes

### Webhook Server (Node.js)
```javascript
// domains/automation/webhooks/server.js
const express = require('express');
const crypto = require('crypto');

app.post('/webhooks/github', (req, res) => {
  // Verify signature
  const signature = req.headers['x-hub-signature-256'];
  const payload = JSON.stringify(req.body);
  const expected = `sha256=${crypto.createHmac('sha256', SECRET).update(payload).digest('hex')}`;
  
  if (signature !== expected) {
    return res.status(401).send('Invalid signature');
  }
  
  // Route to orchestrator
  const event = req.headers['x-github-event'];
  const action = req.body.action;
  
  orchestrator.handleEvent(`github.${event}.${action}`, req.body);
  
  res.status(200).send('OK');
});
```

### Scheduler (Cron)
```javascript
// domains/automation/scheduler/cron.js
const cron = require('node-cron');

// Load scheduled events from config
scheduledEvents.forEach(event => {
  cron.schedule(event.schedule, () => {
    orchestrator.executeChain(event.chain, {
      trigger: 'scheduled',
      event_name: event.name
    });
  });
});
```
