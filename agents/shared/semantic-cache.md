# Semantic Cache Protocol

> **Version:** 1.0 · **Status:** Active · **Owner:** super-orchestrator
> Caches routing decisions and agent results to reduce redundant computation.

---

## 1. Cache Key Generation

Every inbound request is normalized before cache lookup:

1. **Normalize** — lowercase, strip filler words, collapse whitespace, remove punctuation.
2. **Extract Intent** — identify primary verb + object (e.g., `deploy infrastructure`, `review security`).
3. **Hash** — SHA-256 of the normalized intent string → `intent_hash`.

```
raw: "Can you please deploy the infrastructure for the new staging environment?"
normalized: "deploy infrastructure new staging environment"
intent: "deploy infrastructure"
intent_hash: sha256("deploy infrastructure") → a3f7c9...
```

---

## 2. Cache Layers

| Layer | Key | Value | TTL | Storage |
|-------|-----|-------|-----|---------|
| **L1 — Routing** | `normalized_intent` | `agent_name` | 24 h | `memory/cache/routing-cache.yaml` |
| **L2 — Result** | `(agent_name, intent_hash)` | `@result` packet | 1 h mutable / 7 d docs | `memory/cache/result-cache.yaml` |
| **L3 — Handoff** | `(chain_pattern, intent)` | Full chain `@result` | 30 min | `memory/cache/result-cache.yaml` |

### Lookup Order

```
L3 (chain) → L2 (result) → L1 (routing) → full execution
```

If L3 hits, skip the entire chain. If L2 hits for a specific agent, skip that agent only. If L1 hits, skip the routing classification step.

---

## 3. Similarity Matching

Since the platform does not use vector embeddings, similarity is approximated via **keyword overlap**:

```
similarity(a, b) = |keywords(a) ∩ keywords(b)| / |keywords(a) ∪ keywords(b)|
```

- **Cache hit threshold:** similarity ≥ 0.85
- Keywords are extracted after normalization (stop-word removal, stemming).
- Ties resolve to the most recent cache entry.

---

## 4. Invalidation Rules

Cache entries are invalidated when any of these events occur:

| Event | Layers Invalidated |
|-------|--------------------|
| Agent spec change (`internal-agents/*.agent.md`) | L1, L2 for that agent |
| Policy change (`domains/security/enterprise-policies/`) | L2, L3 (all) |
| Catalog change (`agents/catalog/agents.yaml`) | L1 (all) |
| Routing rules change (`domains/control-plane/orchestrator/routing-rules.md`) | L1 (all) |
| Manual flush (`cache: flush` directive) | L1, L2, L3 (all) |
| TTL expiry | Affected entry only |

---

## 5. Integration with workflow.md

### Step 0.75 — Cache Check (before routing)

Insert between request intake and domain classification:

```yaml
- step: 0.75
  name: cache_lookup
  action: |
    1. Normalize request → extract intent → compute intent_hash.
    2. Check L3 → L2 → L1 in order.
    3. If HIT: return cached result, log cache_hit metric, skip to Step 4.
    4. If MISS: proceed to Step 1 (classification).
```

### Post-Agent — Cache Write (after each @result)

```yaml
- step: post_agent
  action: |
    1. If @result.status == "success":
       a. Write L1 entry: intent → agent_name.
       b. Write L2 entry: (agent, intent_hash) → @result.
    2. After full chain completes with status "success":
       a. Write L3 entry: (chain_pattern, intent) → aggregated @result.
```

---

## 6. Cache Metrics

Emit the following counters for the telemetry dashboard:

| Metric | Type | Labels |
|--------|------|--------|
| `cache.hit.total` | counter | `layer={L1,L2,L3}` |
| `cache.miss.total` | counter | `layer={L1,L2,L3}` |
| `cache.eviction.total` | counter | `reason={ttl,invalidation,flush}` |
| `cache.hit_rate` | gauge | `layer={L1,L2,L3}` |
| `cache.size_entries` | gauge | `layer={L1,L2,L3}` |

---

## 7. Storage Format

```yaml
# memory/cache/routing-cache.yaml
entries:
  - intent: "deploy infrastructure"
    agent: cloud-agent
    created_at: "2026-05-01T10:00:00Z"
    expires_at: "2026-05-02T10:00:00Z"
    hits: 4
```

```yaml
# memory/cache/result-cache.yaml
entries:
  - agent: cloud-agent
    intent_hash: "a3f7c9..."
    result:
      status: success
      scope: "AKS cluster design for staging"
      artifacts: [...]
      handoff: { provider: azure, region: eastus }
    created_at: "2026-05-01T10:05:00Z"
    expires_at: "2026-05-01T11:05:00Z"
    hits: 1
```

---

## 8. Anti-Patterns

- ❌ **Never cache failed results** — `status: failed | blocked` must not be stored.
- ❌ **Never cache security-sensitive requests** — anything involving secrets, credentials, or `vault://` refs.
- ❌ **Never cache requests containing inline secrets** — reject and log a warning.
- ❌ **Never serve stale cache after invalidation events** — always flush first.
- ❌ **Never skip cache writes for successful results** — every success improves future hit rate.
- ❌ **Never use cache hits to bypass policy enforcement** — policies are evaluated post-cache.
