# Super Orchestrator Evolution — v3.2

> Mejoras implementadas para hacer el orquestador más útil, preciso y menos burocrático.

---

## 📊 Diagnóstico del Estado Actual

### ✅ Fortalezas Actuales

| Capacidad | Estado | Archivo |
|-----------|--------|---------|
| Routing por keywords | ✅ Funcional | `routing-rules.md` |
| AIP v1 (@invoke/@result) | ✅ Implementado | `workflow.md` |
| State persistence | ✅ Implementado | `memory/executions/` |
| Retry + backoff | ✅ Implementado | `workflow.md` |
| Confidence scoring | ✅ Implementado | `workflow.md` |
| QA Gate mandatory | ✅ Implementado | `workflow.md` |
| PMP synthesis | ✅ Implementado | `workflow.md` |
| Observability/tracing | ✅ Implementado | `workflow.md` |

### ❌ Gaps Identificados

| Gap | Problema | Impacto |
|-----|----------|---------|
| **Memoria operativa** | Re-descubre contexto en cada step | Lento, redundante |
| **Priorización** | Trata igual una tarea simple que una compleja | Overhead innecesario |
| **Síntesis** | Siempre genera output formal largo | Burocrático para tareas simples |
| **Detección de ambigüedad** | Umbral fijo, no adaptativo | Pregunta de más o asume mal |
| **Trazabilidad de decisiones** | No explica POR QUÉ eligió cada agente | Difícil de auditar |
| **Reutilización de artefactos** | No busca si ya existe antes de crear | Duplicación |
| **Validación automática** | Solo QA al final, no incremental | Errores se acumulan |
| **Paralelismo** | Ejecuta secuencial por defecto | Más lento de lo necesario |
| **Criterio de cierre** | No sabe cuándo "ya está bien" | Sobreprocesa |
| **Proactividad útil** | Mejoras genéricas, no contextuales | Ruido, no valor |
| **Modo conversacional** | Respuestas rígidas y documentales | UX pobre |
| **Detección de impacto** | QA y docs siempre, aunque no haga falta | Overhead |

---

## 🎯 Evolución v3.2 — Criterios Implementados

### 1. Memoria Operativa (Context Cache)

**Problema:** Cada step re-lee archivos que ya se leyeron.

**Solución:** Session Context Cache con TTL.

```yaml
session_context_cache:
  enabled: true
  ttl_seconds: 300                    # 5 minutos
  max_entries: 50
  
  cached_items:
    - key: "agents/catalog/agents.yaml"
      hash: "sha256:abc..."
      cached_at: "2026-04-22T08:00:00Z"
      hit_count: 5
    - key: "routing-rules.md"
      hash: "sha256:def..."
      cached_at: "2026-04-22T08:00:01Z"
      hit_count: 3
  
  # Context propagation
  accumulated_context:
    cloud_provider: azure             # Inferido en step 1, reutilizado
    region: eastus
    environment: production
    artifacts_discovered: [...]       # No re-escanear
```

**Regla:** Si un archivo ya fue leído en esta sesión y no ha cambiado (hash match), usar cache.

---

### 2. Priorización Inteligente (Task Complexity Triage)

**Problema:** Una tarea simple pasa por el mismo pipeline que una compleja.

**Solución:** Triage en 3 niveles ANTES del routing.

```yaml
task_complexity_triage:
  # --- Level 1: Direct Response (no orchestration) ---
  level_1_simple:
    triggers:
      - Single-domain question
      - Lookup or explanation request
      - No file creation needed
      - Confidence > 90 for single agent
    action: "Direct delegation to one agent, skip full pipeline"
    skip: [qa-validator, documentation-agent]
    example: "¿Qué es un Service Mesh?"
  
  # --- Level 2: Lightweight Chain (minimal orchestration) ---
  level_2_moderate:
    triggers:
      - 1-2 domains involved
      - Artifact creation but low risk
      - Environment: dev or staging
      - No compliance-sensitive resources
    action: "Short chain, optional QA, brief synthesis"
    skip: [devsecops-agent if dev-only, formal documentation]
    example: "Crea un Dockerfile para Node.js"
  
  # --- Level 3: Full Orchestration (current behavior) ---
  level_3_complex:
    triggers:
      - 3+ domains
      - Production environment
      - Security/compliance sensitive
      - Multi-cloud or multi-team
    action: "Full pipeline with all gates"
    skip: []
    example: "Diseña plataforma AKS con CI/CD, monitoring y seguridad"
```

**Regla:** Evaluar complejidad ANTES de construir execution_plan.

---

### 3. Síntesis Adaptativa

**Problema:** Output siempre largo y formal, incluso para tareas triviales.

**Solución:** Modo de síntesis basado en complejidad.

```yaml
synthesis_modes:
  # Level 1: Conversational
  simple:
    format: "Paragraph with inline mentions"
    include: [answer, one_liner_pmp]
    exclude: [table, qa_report, full_artifacts_list]
    max_words: 200
    example: |
      Aquí está el Dockerfile. Usa multi-stage build para reducir imagen.
      💡 Considera agregar healthcheck.
  
  # Level 2: Structured Brief
  moderate:
    format: "Headers + bullet points"
    include: [summary, artifacts, top_3_pmp]
    exclude: [detailed_qa, full_trace]
    max_words: 500
  
  # Level 3: Full Formal
  complex:
    format: "Full orchestration summary"
    include: [all sections]
    exclude: []
    max_words: unlimited
```

---

### 4. Detección de Ambigüedad Adaptativa

**Problema:** Umbral fijo de confianza dispara clarificación siempre igual.

**Solución:** Scoring dinámico basado en contexto.

```yaml
ambiguity_detection:
  # Factores que REDUCEN necesidad de clarificación
  confidence_boosters:
    - context_from_recent_session: +15
    - repo_has_similar_artifacts: +10
    - user_is_technical: +10
    - request_includes_specific_tech: +10
    - environment_is_dev: +5
  
  # Factores que AUMENTAN necesidad de clarificación
  confidence_reducers:
    - multiple_domains_equally_likely: -20
    - production_environment: -10
    - security_sensitive_keywords: -15
    - vague_verbs_without_object: -25
    - no_target_system_specified: -20
  
  # Thresholds dinámicos
  thresholds:
    skip_clarification: 75            # Antes: fijo 80
    light_clarification: 50-74        # Inferir + declarar assumptions
    full_clarification: <50           # Invocar prompt-architect-agent
  
  # Anti-pattern: No preguntar obviedades
  never_ask_about:
    - environment (default: dev)
    - format (default: standard)
    - language (infer from context)
```

---

### 5. Trazabilidad de Decisiones (Reasoning Log)

**Problema:** No queda claro por qué se eligió cada agente.

**Solución:** Reasoning log obligatorio en execution_plan.

```yaml
execution_plan:
  reasoning_log:
    - step: 0
      decision: "Skip clarification gate"
      reason: "Request contains specific tech (Terraform + AKS), confidence 88"
      alternatives_considered: []
    
    - step: 1
      decision: "Route to cloud-agent"
      reason: "Keywords: 'AKS', 'Azure', 'microservicios' → cloud design needed"
      confidence: 92
      alternatives_considered:
        - agent: infrastructure-agent
          rejected_because: "Cloud design should precede infra implementation"
    
    - step: 2
      decision: "Route to infrastructure-agent"
      reason: "Upstream cloud-agent produced architecture → now implement"
      confidence: 90
      alternatives_considered: []
    
    - step: 3
      decision: "Skip devsecops-agent"
      reason: "Environment: dev, no compliance-sensitive resources, low risk"
      confidence: 85
      risk_accepted: "Dev environment, manual security review later"
```

**Regla:** Cada step DEBE tener `decision`, `reason`, y `alternatives_considered`.

---

### 6. Reutilización de Artefactos (Artifact Discovery)

**Problema:** Crea artefactos nuevos sin verificar si ya existen.

**Solución:** Discovery obligatorio antes de crear.

```yaml
artifact_discovery:
  # ANTES de invocar agent con expected_output: terraform_module
  pre_check:
    - scan: "domains/infrastructure/terraform/modules/"
    - pattern: "**/main.tf"
    - match_criteria:
        provider: azure
        resource_type: kubernetes_cluster
    
  # Si encuentra match
  on_match_found:
    action: "Propose reuse or extension"
    message: |
      Found existing module: domains/infrastructure/terraform/modules/aks-standard/
      Options:
        1. Reuse as-is (if requirements match)
        2. Extend existing module (add features)
        3. Create new module (if fundamentally different)
    default: "Reuse or extend"
  
  # Aplicar a:
  artifact_types_to_check:
    - terraform_module
    - helm_chart
    - github_actions_workflow
    - grafana_dashboard
    - adr
    - runbook
```

**Regla:** Siempre `discover_existing()` antes de `create_new()`.

---

### 7. Validación Incremental

**Problema:** Solo QA al final → errores se acumulan.

**Solución:** Micro-validación después de cada step.

```yaml
incremental_validation:
  enabled: true
  
  # Después de cada @result
  post_step_checks:
    - check: "syntax_valid"
      applies_to: [terraform, yaml, json, dockerfile]
      action: "Validate syntax immediately"
      on_fail: "Re-invoke agent with phase: fix"
    
    - check: "naming_conventions"
      applies_to: [all_files]
      action: "Check against naming-conventions.md"
      on_fail: "Warn, continue (not blocking)"
    
    - check: "security_obvious"
      applies_to: [terraform, kubernetes, dockerfile]
      action: "Check for hardcoded secrets, exposed ports"
      on_fail: "Block, re-invoke agent"
  
  # QA Gate final sigue siendo OBLIGATORIO
  # pero ahora valida menos porque ya se validó incrementalmente
  final_qa_gate:
    mode: "delta"                     # Solo valida lo no validado antes
    skip_if: "all_steps_passed_incremental"
```

---

### 8. Paralelismo Inteligente

**Problema:** Ejecuta secuencial por defecto, aunque agentes sean independientes.

**Solución:** Análisis de dependencias para paralelizar.

```yaml
parallelism_analysis:
  # Detectar automáticamente qué puede correr en paralelo
  dependency_graph:
    cloud-agent: []                   # No dependencies
    cost-agent: []                    # No dependencies
    infrastructure-agent: [cloud-agent]
    devops-agent: [infrastructure-agent]
    observability-agent: [infrastructure-agent]  # Parallel with devops!
    devsecops-agent: [infrastructure-agent, devops-agent]
    documentation-agent: [all]
  
  # Resultado: cloud + cost || infrastructure → devops || observability → devsecops → docs
  
  auto_parallelize:
    enabled: true
    max_parallel: 3                   # No sobrecargar
    
    # Reglas de paralelización
    rules:
      - if: "agents have no shared dependencies"
        then: "run in parallel"
      - if: "agents write to same directory"
        then: "run sequential (conflict risk)"
      - if: "environment is production"
        then: "prefer sequential (safer)"
```

---

### 9. Criterio de Cierre (Definition of Done)

**Problema:** No sabe cuándo parar, sobreprocesa.

**Solución:** DoD explícito por tipo de tarea.

```yaml
definition_of_done:
  # Por nivel de complejidad
  simple:
    criteria:
      - primary_artifact_created: true
      - syntax_valid: true
    skip:
      - qa_formal_report
      - documentation_agent
      - proactive_improvements_detailed
    done_when: "Artifact created and valid"
  
  moderate:
    criteria:
      - primary_artifact_created: true
      - syntax_valid: true
      - basic_security_check: pass
      - one_liner_pmp: included
    skip:
      - full_qa_report
      - formal_adr
    done_when: "Artifact valid + basic security OK"
  
  complex:
    criteria:
      - all_artifacts_created: true
      - qa_gate: pass
      - security_scan: pass
      - documentation_updated: true
      - pmp_synthesized: true
    skip: []
    done_when: "All gates pass"
  
  # Anti-pattern: No seguir iterando si ya está bien
  stop_iterating_when:
    - qa_status == "pass" (not just pass-with-warnings)
    - confidence >= 85
    - no critical findings
    - user_intent satisfied
```

---

### 10. Proactividad Contextual

**Problema:** Mejoras genéricas que no aportan valor real.

**Solución:** Filtrar PMP por relevancia contextual.

```yaml
contextual_proactivity:
  # Filtrar mejoras antes de sintetizar
  relevance_filter:
    include_if:
      - directly_related_to_task: true
      - actionable_now: true
      - effort <= current_scope_effort
      - not_already_addressed: true
    
    exclude_if:
      - generic_advice: true          # "Consider using tests" sin contexto
      - out_of_scope: true            # Mejora para otro dominio
      - already_exists_in_repo: true  # Ya hay un health check
      - low_value_high_effort: true
  
  # Límites por nivel
  max_improvements:
    simple: 1                         # Solo la más importante
    moderate: 3
    complex: 10
  
  # Formato
  format:
    simple: "One-liner inline"        # 💡 Considera agregar healthcheck.
    moderate: "Bullet list"
    complex: "Full table with effort/value"
```

---

### 11. Modo Conversacional

**Problema:** Respuestas rígidas y documentales, no naturales.

**Solución:** Tono adaptativo según contexto.

```yaml
conversational_mode:
  # Detectar contexto
  context_signals:
    formal:
      - production environment
      - compliance request
      - multi-stakeholder audience
      - explicit "formal" or "documento"
    casual:
      - dev environment
      - exploration/learning request
      - single developer audience
      - implicit "rápido" or "simple"
  
  # Ajustar tono
  tone_adaptation:
    formal:
      style: "Technical documentation"
      pronouns: "El sistema", "Se recomienda"
      structure: "Headers, tables, bullet points"
    
    casual:
      style: "Helpful colleague"
      pronouns: "Yo", "Vos/Tú", "Nosotros"
      structure: "Paragraphs, inline code, minimal headers"
      example: |
        Listo, te creé el Terraform para el Key Vault. 
        Usé private endpoint porque mencionaste seguridad.
        Si querés cambiar la región, editá la variable `location`.
  
  # Nunca sacrificar claridad por casualidad
  guardrails:
    - always_include: artifact_paths
    - always_include: critical_warnings
    - never_omit: security_issues
```

---

### 12. Detección de Impacto (Impact-Based Gating)

**Problema:** QA y docs siempre, aunque el cambio sea trivial.

**Solución:** Gates condicionales basados en impacto.

```yaml
impact_based_gating:
  # Calcular impacto del cambio
  impact_score:
    factors:
      - files_created: count * 2
      - files_modified: count * 3
      - production_resources: count * 10
      - security_sensitive: bool * 20
      - public_facing: bool * 15
      - data_handling: bool * 10
  
  # Thresholds
  thresholds:
    low_impact: 0-10                  # Skip formal QA, skip docs
    medium_impact: 11-30              # Light QA, brief docs
    high_impact: 31+                  # Full QA, full docs
  
  # Gate conditions
  conditional_gates:
    qa-validator:
      required_when: "impact_score > 10 OR production = true"
      skip_when: "impact_score <= 10 AND environment = dev"
    
    documentation-agent:
      required_when: "impact_score > 20 OR creates_new_pattern = true"
      skip_when: "impact_score <= 20 AND is_modification = true"
    
    devsecops-agent:
      required_when: "security_sensitive = true OR production = true"
      skip_when: "dev_only = true AND no_secrets = true"
  
  # Diagrams
  diagram_generation:
    required_when:
      - new_architecture = true
      - infrastructure_topology_changed = true
      - "user explicitly requests"
    skip_when:
      - code_only_change = true
      - documentation_only = true
      - single_file_modification = true
```

---

## 📁 Archivos Afectados

| Archivo | Cambio |
|---------|--------|
| `agents/orchestration/super-orchestrator/workflow.md` | +12 secciones de evolución |
| `agents/orchestration/super-orchestrator/evolution-v3.2.md` | Este documento (nuevo) |
| `.github/agents/super-orchestrator.agent.md` | Actualizar con nuevas reglas |
| `agents/catalog/agents.yaml` | Agregar referencia a evolution doc |

---

## ⚠️ Riesgos y Tradeoffs

| Mejora | Riesgo | Mitigación |
|--------|--------|------------|
| Skip QA para tareas simples | Errores pasan a prod | Solo skip en dev, mantener incremental validation |
| Modo conversacional | Perder información crítica | Guardrails que siempre incluyen paths y warnings |
| Paralelismo agresivo | Race conditions | Detectar escrituras al mismo directorio |
| Context cache | Datos stale | TTL corto (5 min), invalidar en cambios |
| Skip docs | Conocimiento no documentado | Solo skip si no crea patrones nuevos |

---

## 🚀 Próximos Pasos Recomendados

1. **Implementar context cache** en memory/session/
2. **Agregar triage automático** al inicio del workflow
3. **Crear tests** para los 12 criterios de evolución
4. **Medir** reducción de tiempo y overhead después de implementar
5. **Iterar** basado en feedback real de uso

---

## Compatibilidad

- ✅ Compatible con AIP v1
- ✅ Compatible con agents/catalog/agents.yaml schema v2
- ✅ Compatible con memory/executions/ state store
- ✅ No rompe flujos existentes (mejoras son opt-in vía flags)
