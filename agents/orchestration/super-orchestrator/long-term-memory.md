# Long-Term Memory System

> Persistent memory for the orchestrator to learn from past decisions, patterns, and user preferences.

---

## Memory Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                      Memory Layers                                   │
├─────────────────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐│
│  │  Session    │  │  Project    │  │  User       │  │  Global     ││
│  │  Memory     │  │  Memory     │  │  Preferences│  │  Patterns   ││
│  │  (temp)     │  │  (per repo) │  │  (per user) │  │  (learned)  ││
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘│
│        │               │                │                │          │
│        └───────────────┴────────────────┴────────────────┘          │
│                                │                                     │
│                                ▼                                     │
│                    ┌─────────────────────┐                          │
│                    │   SQLite/PostgreSQL │                          │
│                    │   Memory Store      │                          │
│                    └─────────────────────┘                          │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Memory Schema

### Sessions Table
```sql
CREATE TABLE sessions (
  id TEXT PRIMARY KEY,
  user_id TEXT,
  repo_path TEXT,
  started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  ended_at TIMESTAMP,
  summary TEXT,
  outcome TEXT  -- success, partial, failed, abandoned
);
```

### Decisions Table
```sql
CREATE TABLE decisions (
  id TEXT PRIMARY KEY,
  session_id TEXT REFERENCES sessions(id),
  timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  request_summary TEXT,
  agents_used TEXT[],  -- JSON array
  decision_type TEXT,  -- architecture, code, security, etc.
  decision_made TEXT,
  rationale TEXT,
  confidence_score INTEGER,
  outcome TEXT,  -- applied, rejected, modified
  feedback TEXT
);
```

### Patterns Table
```sql
CREATE TABLE patterns (
  id TEXT PRIMARY KEY,
  pattern_type TEXT,  -- error, success, preference, antipattern
  description TEXT,
  frequency INTEGER DEFAULT 1,
  first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  repos TEXT[],  -- where this pattern was seen
  agents TEXT[],  -- which agents involved
  confidence FLOAT,  -- how confident we are in this pattern
  action TEXT  -- what to do when pattern detected
);
```

### User Preferences Table
```sql
CREATE TABLE user_preferences (
  user_id TEXT PRIMARY KEY,
  preferred_language TEXT,
  code_style TEXT,  -- JSON: {indent: 2, quotes: 'single', etc.}
  verbosity TEXT DEFAULT 'normal',  -- minimal, normal, verbose
  auto_apply BOOLEAN DEFAULT false,
  notification_channel TEXT,
  timezone TEXT,
  custom_rules TEXT  -- JSON array of custom rules
);
```

### Project Context Table
```sql
CREATE TABLE project_context (
  repo_path TEXT PRIMARY KEY,
  tech_stack TEXT[],  -- detected technologies
  architecture_type TEXT,  -- monolith, microservices, serverless
  team_conventions TEXT,  -- JSON of coding conventions
  known_issues TEXT[],  -- recurring problems
  dependencies TEXT[],  -- key dependencies
  last_analyzed TIMESTAMP,
  health_score INTEGER
);
```

---

## Memory Operations

### Store Decision
```yaml
store_decision:
  input:
    session_id: "session-123"
    request: "Implement user authentication"
    agents_used: [backend-engineer-agent, devsecops-agent]
    decision: "JWT-based auth with refresh tokens"
    rationale: "Stateless, scalable, industry standard"
    confidence: 92
  
  action: |
    INSERT INTO decisions (id, session_id, request_summary, agents_used, 
                          decision_made, rationale, confidence_score)
    VALUES (uuid(), $session_id, $request, $agents_used, 
            $decision, $rationale, $confidence);
```

### Query Similar Decisions
```yaml
query_similar:
  input:
    request: "Add authentication to API"
    repo: "my-service"
  
  query: |
    SELECT d.*, s.repo_path
    FROM decisions d
    JOIN sessions s ON d.session_id = s.id
    WHERE d.decision_type = 'authentication'
      AND d.outcome = 'applied'
      AND d.confidence_score >= 80
    ORDER BY d.timestamp DESC
    LIMIT 5;
  
  output:
    - decision: "JWT with refresh tokens"
      confidence: 92
      applied_in: ["api-service", "auth-service"]
    - decision: "OAuth2 with Azure AD"
      confidence: 88
      applied_in: ["enterprise-app"]
```

### Learn Pattern
```yaml
learn_pattern:
  trigger: "Same error occurs 3+ times"
  
  action: |
    -- Check if pattern exists
    SELECT * FROM patterns WHERE description LIKE '%{error_signature}%';
    
    -- If exists, increment
    UPDATE patterns 
    SET frequency = frequency + 1, 
        last_seen = NOW()
    WHERE id = $pattern_id;
    
    -- If new, create
    INSERT INTO patterns (id, pattern_type, description, repos, agents, action)
    VALUES (uuid(), 'error', $description, $repos, $agents, $recommended_action);
```

### Get User Context
```yaml
get_user_context:
  input:
    user_id: "edgar"
  
  query: |
    SELECT 
      up.*,
      (SELECT COUNT(*) FROM sessions WHERE user_id = up.user_id) as total_sessions,
      (SELECT json_agg(DISTINCT decision_type) FROM decisions d 
       JOIN sessions s ON d.session_id = s.id 
       WHERE s.user_id = up.user_id) as common_tasks
    FROM user_preferences up
    WHERE up.user_id = $user_id;
  
  output:
    preferred_language: "python"
    code_style: {indent: 4, quotes: "double"}
    verbosity: "normal"
    total_sessions: 147
    common_tasks: ["code_review", "infrastructure", "security"]
```

---

## Pattern Learning

### Error Patterns
```yaml
error_patterns:
  - pattern: "SQL injection in execute_sp"
    frequency: 5
    repos: ["service-a", "service-b", "service-c"]
    action: "Always validate procedure names against allowlist"
    
  - pattern: "Hardcoded secrets in config"
    frequency: 12
    repos: ["*"]
    action: "Scan for patterns: password=, api_key=, token="
    
  - pattern: "Missing error handling in async functions"
    frequency: 8
    repos: ["frontend-*"]
    action: "Wrap async calls in try-catch"
```

### Success Patterns
```yaml
success_patterns:
  - pattern: "Hexagonal architecture for Python services"
    confidence: 0.89
    repos: ["data-service", "api-gateway"]
    recommendation: "Use this architecture for new Python services"
    
  - pattern: "Kustomize overlays for K8s"
    confidence: 0.92
    repos: ["*"]
    recommendation: "Always use base + overlays, never inline values"
```

### Anti-Patterns Detected
```yaml
antipatterns:
  - pattern: "God class in services"
    frequency: 4
    action: "Suggest SRP refactoring"
    severity: "major"
    
  - pattern: "--break-system-packages in CI"
    frequency: 2
    action: "Recommend proper Docker venv"
    severity: "minor"
```

---

## Integration with Orchestrator

### Before Agent Invocation
```python
def invoke_agent(agent_name, request):
    # 1. Load relevant memory
    similar_decisions = memory.query_similar(request)
    user_prefs = memory.get_user_preferences(current_user)
    project_ctx = memory.get_project_context(current_repo)
    
    # 2. Enhance request with context
    enhanced_request = {
        **request,
        "similar_past_decisions": similar_decisions,
        "user_preferences": user_prefs,
        "project_conventions": project_ctx.team_conventions,
        "known_issues": project_ctx.known_issues
    }
    
    # 3. Invoke agent
    result = agent.execute(enhanced_request)
    
    # 4. Store decision
    memory.store_decision(session_id, request, result)
    
    return result
```

### Pattern Detection
```python
def detect_patterns(findings):
    for finding in findings:
        # Check if this is a known pattern
        known = memory.find_pattern(finding.signature)
        
        if known:
            # Increment frequency
            memory.update_pattern_frequency(known.id)
            
            # If high frequency, suggest action
            if known.frequency >= 5:
                suggest_action(known.action)
        else:
            # New pattern - track it
            memory.create_pattern(finding)
```

---

## Memory Retention Policy

```yaml
retention:
  session_memory:
    duration: "end_of_session"
    
  decisions:
    duration: "2 years"
    archive_after: "6 months"
    
  patterns:
    duration: "permanent"
    prune_if: "frequency < 2 AND last_seen > 1 year"
    
  user_preferences:
    duration: "permanent"
    update_on: "explicit_change OR inferred_from_behavior"
    
  project_context:
    duration: "permanent"
    refresh: "weekly OR on_major_change"
```
