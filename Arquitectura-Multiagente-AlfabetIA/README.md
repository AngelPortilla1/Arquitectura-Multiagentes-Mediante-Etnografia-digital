# AlfabetIA Rural — Caracterización Alfabetizacional en Comunidades Rurales

Este repositorio es una implementación optimizada e instalable de referencia para **AlfabetIA Rural**: una arquitectura multiagente, offline-first, auditable y human-in-the-loop diseñada para transformar narrativas rurales consentidas en modelos mentales, segmentos comunitarios, rutas de alfabetización y briefs curriculares revisables.

El sistema **no es un chatbot monolítico** y **no usa LangChain/LangGraph como columna vertebral**. El núcleo conserva control explícito del dominio: contratos Pydantic, agentes deterministas para gobernanza, persistencia SQLite, cola offline, bitácora hash-chain, revisión humana y rutas pedagógicas trazables. Los LLM quedan encapsulados detrás de adaptadores; por defecto se programa el consumo local vía **Ollama**.

---

## Tesis Operacional

AlfabetIA Rural es un sistema de apoyo decisional human-in-the-loop. El sistema sugiere, organiza, alerta y documenta; la comunidad, el facilitador, el auditor y el equipo curricular retienen la autoridad final.

---

## Capas y Flujo del Sistema

1. **Adquisición territorial:** El agente `AING` captura y normaliza las narrativas locales.
2. **Control normativo:** Los agentes `AGOV`, `ASUP`, `AFAIR` y `ASYNC` aplican compuertas de consentimiento, revisión, persistencia local y sincronización.
3. **Interpretación netnográfica:** Los agentes `AETHNO`, `ACODE` y `AMIND` reconstruyen la hipótesis de modelo mental en base a un codebook semilla y LLM local.
4. **Apoyo pedagógico-curricular:** Los agentes `APLAN` y `AEXPL` proponen rutas pedagógicas y explicaciones estructuradas.

### Contrato entre agentes

No hay conversación libre entre agentes. El flujo usa eventos tipados, memorias separadas y compuertas deterministas:

```text
relato consentido -> AGOV -> AING -> AETHNO -> ACODE -> AMIND -> AFAIR -> APLAN -> AEXPL -> ASUP/ASYNC
```

---

## Memorias

| Memoria | Implementación | Control |
|---|---|---|
| **M_raw** | Tabla `events` | Cifrado local opcional, tombstones de revocación, política de retención. |
| **M_sem** | Tabla `normalized_segments` y códigos | Evidencia permitida, mapeo de codebook, cálculo de incertidumbre. |
| **M_graph** | Tabla `mental_models` versionados | Grafo causal y vectorial, revisión por contradicción. |
| **M_policy** | Ajustes y revocaciones físicas | Controlado por `AGOV` y el Auditor. |
| **M_audit** | Tabla `audit` (hash-chain) | Registro inmutable de solo adición (append-only). |
| **M_curr** | Tabla `routes` y revisiones de planes | Aprobación humana obligatoria del equipo curricular. |

---

## Qué quedó implementado

- Eventos tipados `EventEnvelope` con consentimiento granular, proveniencia, incertidumbre, versión y hash de contenido.
- Agentes deterministas y auditables: `AGOV` (gobernanza), `ASUP` (supervisión), `AFAIR` (equidad) y `ASYNC` (sincronización).
- Adaptadores encapsulados para LLM: `AETHNO`, `ACODE` y `AEXPL` con cliente local Ollama (vía HTTP) o Stub para desarrollo.
- Memorias desacopladas y estructuradas (`M_raw`, `M_sem`, `M_graph`, `M_policy`, `M_audit`, `M_curr`) en SQLite.
- Bitácora inmutable con hash-chain, deltas firmados digitalmente (HMAC) y tombstones para revocación del derecho al olvido.
- Modelo mental estructurado $M_i = (G_i, v_i, \ell_i, q_i)$ que captura relaciones causales, valores, nivel de alfabetización digital e incertidumbre.
- Algoritmo de agrupamiento comunitario mediante distancia híbrida (grafo + valores + vector de alfabetización) para generación de segmentos.
- Planificador pedagógico determinista con trazas completas de necesidad-competencia-módulo-mediación-actividad-evaluación.
- API FastAPI, CLI Typer para administración del sistema, datos semilla y suite de pruebas automatizadas.

---

## Estado Epistemológico

| Capa | Estado | Nota |
|---|---|---|
| Eventos, consentimiento, auditoría, cola offline | Implementado | Núcleo determinista listo para MVP técnico. |
| Cifrado local | Implementado opcional | Requiere `ALFABETIA_FERNET_KEY`; sin llave opera en modo desarrollo. |
| Codificación cualitativa | Heurística + LLM opcional | Debe calibrarse con codebook co-diseñado e intercodificación humana. |
| Modelo mental y grafos | Hipótesis computacional | No debe tratarse como diagnóstico psicológico ni evidencia primaria. |
| Agrupamiento | Heurístico transparente | Requiere análisis de sensibilidad y validación participativa. |
| Rutas pedagógicas | Borradores revisables | Cualquier modificación de `M_curr` requiere aprobación humana obligatoria. |
| Evidencia empírica | Pendiente | El piloto longitudinal debe medir aprendizaje, confianza, gobernanza y validez ecológica. |

---

## Instalación y Configuración

```bash
uv sync --frozen --extra dev
# Opcional: incluir adaptadores Ollama/LangChain
# uv sync --frozen --extra dev --extra ollama
```

### Configuración de Ollama Local

```bash
ollama serve
ollama pull qwen3:8b
export ALFABETIA_LLM_PROVIDER=ollama
export ALFABETIA_OLLAMA_MODEL=qwen3:8b
export ALFABETIA_OLLAMA_BASE_URL=http://localhost:11434
```

Para demostraciones y pruebas rápidas sin invocar modelos generativos reales:
```bash
export ALFABETIA_FORCE_STUB_LLM=1
```

### Seguridad y Llaves Locales

```bash
# Generar llave Fernet para cifrado local
uv run alfabetia gen-key
export ALFABETIA_FERNET_KEY="<llave-generada>"
export ALFABETIA_AUDIT_SECRET="<secreto-para-firmas-hmac>"
```

---

## Uso del CLI

```bash
# Inicializar Base de Datos SQLite
uv run alfabetia init-db

# Cargar datos semilla
uv run alfabetia seed

# Ejecutar demostración de arranque en frío
uv run alfabetia demo-cold-start --output cold_start_output.json

# Inspeccionar estado de la base de datos
uv run alfabetia inspect

# Iniciar servidor API FastAPI
uv run alfabetia run-api --host 127.0.0.1 --port 8000
```

### Endpoints principales de la API:

> Todos los endpoints de negocio están versionados bajo `/api/v1` con `response_model` explícito y paginación acotada (`limit` en `[1, 200]`, por defecto `50`; `offset >= 0`) en los listados. Los alias sin prefijo siguen disponibles temporalmente con cabeceras `Deprecation` y `Link` mientras se migra el frontend (ver `../docs/adr/004-api-versioning-pagination-and-compatibility.md`).

| Método | Endpoint | Descripción |
|--------|----------|-------------|
| `GET` | `/health` | Estado del sistema y proveedor LLM activo |
| `GET` | `/api/v1/agents/status` | Estado de observabilidad de los 10 agentes |
| `GET` | `/api/v1/dashboard/summary` | Métricas consolidadas del sistema |
| `POST` | `/api/v1/events` | Ingestar relato con consentimiento granular |
| `POST` | `/api/v1/participants/{pid}/chat` | Turno de chat etnográfico |
| `GET` | `/api/v1/participants/{pid}/chat/history` | Historial de conversación (paginado) |
| `GET` | `/api/v1/participants` | Listar participantes con modelo mental activo (paginado) |
| `GET` | `/api/v1/participants/{pid}/mental-model` | Modelo mental actual del participante |
| `GET` | `/api/v1/participants/{pid}/route` | Ruta de aprendizaje propuesta |
| `POST` | `/api/v1/participants/{pid}/route/generate` | Generar propuesta de ruta pedagógica evaluando riesgos |
| `POST` | `/api/v1/participants/{pid}/revoke` | Revocación de consentimiento (parcial o total) |
| `GET` | `/api/v1/participants/consents` | Listar todos los consentimientos (paginado) |
| `GET` | `/api/v1/segments` | Segmentos comunitarios calculados (paginado) |
| `POST` | `/api/v1/segments/recalculate` | Recalcular agrupamiento comunitario |
| `GET` | `/api/v1/reviews` | Cola de revisiones pedagógicas (paginado) |
| `POST` | `/api/v1/reviews/{review_id}/approve` | Aprobar revisión humana |
| `POST` | `/api/v1/reviews/{review_id}/reject` | Rechazar revisión humana |
| `GET` | `/api/v1/audit` | Bitácora hash-chain inmutable (paginado) |
| `GET` | `/api/v1/deltas` | Deltas pendientes para sincronización offline (paginado) |
| `POST` | `/api/v1/demo/cold-start` | Ejecutar demostración de arranque en frío |

---

## Estructura del Proyecto

```text
src/alfabetia_rural/
  agents/        # AGOV, ASUP, AING, AETHNO, ACODE, AMIND, AFAIR, APLAN, AEXPL, ASYNC
  api/           # FastAPI
  domain/        # Contratos Pydantic, modelos y enums de dominio
  llm/           # Adaptadores y clientes LLM (Stub, Ollama, LangChain opcional)
  services/      # Servicios de orquestación, agrupamiento y cold-start
  storage/       # SQLite, cifrado Fernet, auditoría hash-chain y revocaciones
  utils/         # Hashing y cálculo de distancias híbridas de grafos

data/            # L0, C0 y Pi0 semilla (YAMLs)
../docs/         # Documentación técnica, diagramas, seguridad y validación
tests/           # Suite de pruebas unitarias y de integración
```

---

## Decisión de diseño sobre LangChain/LangGraph

LangChain, LangGraph y `langchain-ollama` están declarados como dependencias de extras opcionales para pruebas de laboratorio. El núcleo de AlfabetIA Rural permanece escrito en Python y Pydantic explícito porque la gestión de consentimiento, auditorías inmutables, revocación física y reconciliación offline son lógica de negocio crítica del dominio que no debe delegarse en la magia o caja negra de frameworks agentic.
