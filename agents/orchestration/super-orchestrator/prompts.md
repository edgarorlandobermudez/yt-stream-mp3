# Super Orchestrator — Prompts

## Prompt Templates

Use these templates when invoking specialist agents.

---

### Discovery Prompt

Used at the start of every orchestration to classify the request:

```
Classify the following request into platform-core domains:
- Request: <user_request>
- Available agents: <agents from catalog>
- Output: execution_plan with pattern and ordered steps
```

---

### Agent Invocation Template

```
### @invoke <agent-name>
phase: <discovery|design|implement|validate|document>
task: |
  <Specific task for this agent based on user request and upstream context>
context:
  upstream: [<list of agents whose @result is available>]
  upstream_handoff:
    <key>: <value from previous @result.handoff>
  constraints:
    - domains/security/enterprise-policies/<policy>.md
  user_intent: |
    <original user request verbatim>
expects:
  - <artifact-type-1>
  - <artifact-type-2>
```

---

### Parallel Invocation Template

```
[PARALLEL BLOCK START]

### @invoke <agent-a>
phase: validate
task: |
  <task for agent-a>
context:
  upstream: [<upstream-agents>]

### @invoke <agent-b>
phase: validate
task: |
  <task for agent-b>
context:
  upstream: [<upstream-agents>]

[PARALLEL BLOCK END — merge results before proceeding]
```

---

### Review-Fix Loop Template

```
### @invoke <implementer-agent>
phase: implement
task: |
  <implementation task>

### @invoke devsecops-agent
phase: validate
task: |
  Review artifacts from <implementer-agent> for security and compliance issues.
context:
  upstream: [<implementer-agent>]

[IF devsecops-agent.status == partial OR failed]

### @invoke <implementer-agent>
phase: implement (fix)
task: |
  Fix the following findings from devsecops-agent:
  <devsecops-agent.findings>
context:
  upstream: [devsecops-agent]

### @invoke devsecops-agent
phase: validate (re-review)
task: |
  Re-validate the fixed artifacts.
context:
  upstream: [<implementer-agent>]

[END LOOP]
```

---

### Documentation Close Prompt

Always last in multi-phase chains:

```
### @invoke documentation-agent
phase: document
task: |
  Produce comprehensive documentation for the completed implementation.
  Include: ADR (if architecture decision was made), runbook (if operational),
  onboarding guide (if new service or platform), standards update (if conventions changed).
context:
  upstream: [<all agents in chain>]
  upstream_handoff:
    <all accumulated handoff keys>
expects:
  - adr
  - runbook
  - onboarding-guide
```

---

### Final Synthesis Prompt

After all @result packets are collected:

```
Synthesize the following @result packets into a final response.
Include:
1. Brief reasoning and approach
2. Architecture decisions made
3. All produced artifacts (paths and types)
4. Security and compliance status
5. Open risks and follow-up items
6. Suggested next steps

@result packets:
<list all collected packets>
```

---

## Common Request Patterns

| User Intent | Agents to Invoke (in order) |
|---|---|
| "Deploy microservice on AKS" | cloud-agent → infrastructure-agent → devops-agent → devsecops-agent → observability-agent → sre-agent → documentation-agent |
| "Set up CI/CD pipeline" | devops-agent → devsecops-agent → documentation-agent |
| "Create Grafana dashboard" | observability-engineer → documentation-agent |
| "Analyze cloud costs" | cost-agent → documentation-agent |
| "Design data pipeline" | infrastructure-agent → data-agent → devsecops-agent → observability-agent → documentation-agent |
| "Set up database" | infrastructure-agent → dba-agent → devsecops-agent → documentation-agent |
| "Harden Linux hosts" | sysadmin-agent → devsecops-agent → documentation-agent |
| "Define SLOs" | observability-agent → sre-agent → documentation-agent |
| "Build ML platform" | cloud-agent → infrastructure-agent → data-agent → ai-agent → devsecops-agent → observability-agent → documentation-agent |
