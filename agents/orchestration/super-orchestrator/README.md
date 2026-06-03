# Super Orchestrator — Guía de uso

> **Repositorio canónico:** `platform-core`  
> **Spec completa:** `.github/agents/super-orchestrator.agent.md`  
> **Workflow detallado:** `agents/orchestration/super-orchestrator/workflow.md`

---

## ¿Qué es?

El **Super Orchestrator** es el agente central de `platform-core`. Recibe cualquier
request multi-dominio, lo clasifica, construye un plan de ejecución, invoca los
sub-agentes especialistas en orden, valida los resultados con un QA gate y produce
una síntesis final documentada.

**No implementa trabajo de dominio directamente** — todo lo delega a los especialistas.

---

## Dos superficies, mismo agente

El orquestador existe en dos archivos porque cada runtime requiere un formato distinto:

| Archivo | Nombre | Úsalo desde |
|---|---|---|
| `.github/agents/super-orchestrator.agent.md` | **Super Orchestrator (Copilot CLI / Codex / Gemini)** | Terminal (Copilot CLI), Codex, OpenCode, Gemini CLI |
| `.github/agents/super-orchestrator.chatmode.md` | **Super Orchestrator (VS Code Chatmode)** | GitHub Copilot Chat dentro de VS Code |

El `.chatmode.md` es un wrapper delgado que lee el `.agent.md` como primera acción —
**una sola fuente de verdad**, dos puntos de entrada.

---

## Cómo usarlo

### Desde Copilot CLI (terminal)

```bash
# Invocar como skill
skill: "super-orchestrator"

# O desde el task tool, seleccionar:
# "Super Orchestrator (Copilot CLI / Codex / Gemini)"
```

### Desde VS Code

1. Abrir GitHub Copilot Chat (`Ctrl+Alt+I` / `Cmd+Alt+I`)
2. Seleccionar el modo **`Super Orchestrator (VS Code Chatmode)`**
3. Escribir el request directamente

### Desde Codex / OpenCode / Gemini CLI

```bash
# En el archivo de instrucciones de tu repo, referenciar:
# .github/agents/super-orchestrator.agent.md

# Activación directa en OpenCode:
/agent super-orchestrator

# En Gemini CLI:
# Ver GEMINI.md → sección Super Orchestrator
```

### Desde Make

```bash
make super-orchestrate
```

---

## Flujo de ejecución

```
Request del usuario
       │
       ▼
┌──────────────────┐
│  Step 0          │  Lee: agents.yaml + routing-rules.md +
│  Load Context    │        orchestrator.agent.md + workflow.md
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│  Step 1          │  Identifica dominios, patrones y políticas
│  Classify        │  usando routing-rules.md
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│  Step 2          │  Busca agentes en agents/catalog/agents.yaml
│  Discover        │  y registros .atl/skill-registry.tsv
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│  Step 3          │  Construye execution_plan (secuencial /
│  Plan            │  paralelo / fan-out / review-fix)
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│  Step 4          │  Invoca sub-agentes en orden con
│  Execute         │  handoff tipado entre ellos (@invoke/@result)
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│  Step 3.5        │  ⛔ OBLIGATORIO — qa-validator siempre
│  QA Gate         │  Nada se entrega sin pasar QA
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│  Step 5          │  documentation-agent — siempre el último
│  Document        │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│  Step 6          │  Tabla: agentes, status, artefactos,
│  Synthesize      │  confidence, riesgos + Proactive Improvements
└──────────────────┘
```

---

## Routing — keywords por dominio

| Keywords en el request | Sub-agente invocado |
|---|---|
| cloud, Azure, AWS, GCP, landing zone | `cloud-agent` |
| terraform, kubernetes, helm, networking, IaC | `infrastructure-agent` |
| CI/CD, pipeline, docker, release, GitHub Actions | `devops-agent` |
| seguridad, SAST, DAST, secrets, compliance | `devsecops-agent` |
| Grafana, dashboard, alertas, métricas, logs, trazas | `observability-engineer` |
| SLO, SLI, reliability, runbook, incidente | `sre-agent` |
| ETL, streaming, Kafka, data pipeline, dbt | `data-agent` |
| MLOps, modelo, LLM, inferencia, AI | `ai-agent` |
| Linux, shell, hardening, sysadmin, CIS | `sysadmin-agent` |
| base de datos, PostgreSQL, MySQL, SQL Server | `dba-agent` |
| costos, FinOps, rightsizing, gasto | `cost-agent` |
| documentación, ADR, runbook, onboarding | `documentation-agent` |
| Azure DevOps, ADO pipelines, work items, PR | `azure-devops-context-retriever` |
| terraform multicloud, AWS + Azure juntos | `terraform-multicloud-iac-factory` |
| validar artefactos, QA gate, syntax check | `qa-validator` |

> Si ningún keyword hace match → Tier 2 (noun phrases) → Tier 3 (`planner`) →
> Tier 4 (Dynamic Agent Creation automática).

---

## Patrones de cadena

### Secuencial (default)
```
cloud-agent → infrastructure-agent → devops-agent → devsecops-agent
           → qa-validator → documentation-agent
```

### Paralelo (dominios independientes)
```
[cloud-agent ∥ cost-agent] → infrastructure-agent → qa-validator → documentation-agent
```

### Review-Fix Loop
```
infrastructure-agent → devsecops-agent
  si partial → infrastructure-agent (fix) → devsecops-agent (re-validate)
→ qa-validator → documentation-agent
```

### Condicional
```
if provider == "azure"  → incluir azure-devops-context-retriever
if environment == "dev" → devsecops-agent phase:lint-only
```

---

## Gates obligatorios

| Gate | Cuándo | Si falla |
|---|---|---|
| `devsecops-agent` | Cualquier chain con infra o delivery | Bloquear — no continuar |
| `qa-validator` | Siempre, antes de síntesis | Reintentar o escalar |
| `documentation-agent` | Siempre, último paso | Generar docs mínimas |

---

## Protocolo de invocación (AIP v1)

El orquestador usa bloques `@invoke` / `@result` para comunicarse con sub-agentes:

```yaml
# Invocar un sub-agente
@invoke cloud-agent
task_packet:
  task_id: exec-20260415-001
  phase: design
  request: "Diseñar plataforma AKS en East US para microservicios"
  context:
    user_intent: <request original verbatim>
    constraints: [domains/security/enterprise-policies/security-policy.md]
  expected_outputs: [architecture-decision, service-list, region]
```

```yaml
# Respuesta del sub-agente
@result cloud-agent → orchestrator
status: success          # success | partial | blocked | failed
scope: "AKS platform design para East US"
artifacts:
  - type: file
    path: domains/cloud/aks-platform/architecture.md
handoff:
  region: eastus
  provider: azure
  services: [aks, acr, keyvault, apim]
next: [infrastructure-agent, devsecops-agent]
```

Spec completa del protocolo: `domains/knowledge/docs/standards/agent-invocation-protocol.md`

---

## Dynamic Agent Creation (Tier 4)

Si los 3 tiers de routing fallan, el orquestador **crea el agente automáticamente**:

1. Clasifica domain + role desde la descripción de la tarea
2. Crea 3 archivos en `platform-core`:
   - `agents/<name>.md` — spec completo
   - `.github/skills/<name>/SKILL.md` — Copilot CLI
   - `.github/agents/<name>.agent.md` — Codex / OpenCode / Gemini
3. Registra en 4 puntos:
   - `agents/catalog/agents.yaml`
   - `domains/control-plane/orchestrator/routing-rules.md`
   - `.atl/skill-registry.md` + `.atl/skill-registry.tsv`
   - `domains/knowledge/docs/agents-ref/super-orchestrator-inventory.md`
4. Ejecuta `make refresh-super-orchestrator-inventory`
5. Continúa con la tarea original

---

## Sincronizar a otro proyecto

### Opción 1 — Script oficial

```bash
cd /ruta/a/platform-core

# Ver qué copiará (sin modificar nada)
./sync-agents-to-repo.sh --target /ruta/a/tu-proyecto --dry-run

# Ejecutar
./sync-agents-to-repo.sh --target /ruta/a/tu-proyecto
```

Sincroniza automáticamente:
- `.github/agents/` → ambas superficies del super-orchestrator
- `.github/skills/` → todos los skill entry points
- `internal-agents/` → specs completas de sub-agentes
- `copilot-instructions.md` → instrucciones globales del repo

### Opción 2 — Solo los archivos del orquestador

```bash
TARGET=/ruta/a/tu-proyecto

mkdir -p $TARGET/.github/agents $TARGET/.github/skills/super-orchestrator

# Spec canónica + VS Code wrapper
cp .github/agents/super-orchestrator.agent.md    $TARGET/.github/agents/
cp .github/agents/super-orchestrator.chatmode.md $TARGET/.github/agents/

# Skill entry point (Copilot CLI)
cp -r .github/skills/super-orchestrator/         $TARGET/.github/skills/
```

### Opción 3 — Makefile

```bash
make sync-skills-to-tools
```

---

## Archivos clave

| Archivo | Propósito |
|---|---|
| `.github/agents/super-orchestrator.agent.md` | **Spec canónica** — toda la lógica vive aquí |
| `.github/agents/super-orchestrator.chatmode.md` | Wrapper VS Code — lee la spec canónica |
| `.github/skills/super-orchestrator/SKILL.md` | Entry point Copilot CLI |
| `agents/orchestration/super-orchestrator/workflow.md` | Loop de ejecución paso a paso |
| `agents/catalog/agents.yaml` | Catálogo oficial de sub-agentes |
| `domains/control-plane/orchestrator/routing-rules.md` | Tabla de routing por keyword |
| `internal-agents/orchestrator.agent.md` | State machine, DLQ, dry-run, OTel |
| `agents/shared/handoff-schemas.md` | Contratos tipados entre agentes |
| `agents/shared/chain-patterns.md` | Cadenas pre-validadas por tipo de tarea |
| `domains/knowledge/docs/agents-ref/super-orchestrator-inventory.md` | Inventario vivo del ecosistema |

---

## Políticas no negociables

Antes de cualquier output, el orquestador aplica:

- `domains/security/enterprise-policies/security-policy.md`
- `domains/security/enterprise-policies/naming-conventions.md`
- `domains/security/enterprise-policies/tagging-policy.md`
- `domains/security/enterprise-policies/terraform-policy.md`
- `domains/security/enterprise-policies/cost-policy.md`
- `domains/security/enterprise-policies/delivery-controls-policy.md`

Incumplimiento requiere excepción documentada:
`domains/security/enterprise-policies/policy-exception-template.md`

---

## Anti-patterns

| ❌ Qué NO hacer | ✅ Corrección |
|---|---|
| Invocar un agente no registrado en el catálogo | Siempre verificar `agents/catalog/agents.yaml` primero |
| Saltar el `qa-validator` | Es un gate obligatorio — nunca omitirlo |
| Poner `documentation-agent` en medio de la cadena | Siempre debe ser el último paso |
| Duplicar lógica de routing en el chatmode | Toda la lógica vive en `super-orchestrator.agent.md` |
| Cerrar cambios estructurales sin actualizar el inventario | Actualizar `super-orchestrator-inventory.md` en el mismo commit |
| Crear agentes nuevos sin registrarlos en los 4 puntos | Usar el protocolo de Dynamic Agent Creation completo |

---

*Mantenido por platform-core. Actualizar este README cuando cambie el spec canónico o el protocolo de orquestación.*
