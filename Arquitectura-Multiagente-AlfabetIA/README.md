<<<<<<< HEAD
# AlfabetIA Rural — implementación Python optimizada, Ollama-local y human-in-the-loop

Este repositorio es una implementación instalable de referencia para **AlfabetIA Rural**: una arquitectura offline-first, auditable y human-in-the-loop para transformar narrativas rurales consentidas en modelos mentales, segmentos comunitarios, rutas de alfabetización y briefs curriculares revisables.

El sistema **no es un chatbot monolítico** y **no usa LangChain/LangGraph como columna vertebral**. El núcleo conserva control explícito del dominio: contratos Pydantic, agentes deterministas para gobernanza, persistencia SQLite, cola offline, bitácora hash-chain, revisión humana y rutas pedagógicas trazables. Los LLM quedan encapsulados detrás de adaptadores; por defecto se programa el consumo local vía **Ollama**.

## Qué quedó implementado

- Eventos tipados `EventEnvelope` con consentimiento granular, proveniencia, incertidumbre, versión y hash de contenido.
- `AGOV`, `ASUP`, `AFAIR` y `ASYNC` deterministas y auditables.
- `AETHNO`, `ACODE` y `AEXPL` con interfaz LLM local, sin contaminar el dominio.
- Adaptador `OllamaLLMClient` vía HTTP local y adaptador opcional `LangChainOllamaClient`.
- Memorias separadas: `M_raw`, `M_sem`, `M_graph`, `M_policy`, `M_audit`, `M_curr`.
- SQLite con hash-chain de auditoría, colas de deltas firmables, tombstones de revocación y versiones de `M_graph`/`M_curr`.
- Modelo mental `Mi=(Gi, vi, li, qi)` con evidencia directa/inferida, incertidumbre y contradicciones.
- Agrupamiento por distancia híbrida: sustituto de edición de grafo + valores + Fisher-Rao para alfabetización composicional.
- Planificador pedagógico determinista sobre `L0`, con trazas necesidad-competencia-módulo-mediación-actividad-evaluación.
- API FastAPI, CLI Typer, datos semilla, demo cold-start y pruebas.

## Estado epistemológico

| Capa | Estado | Nota |
|---|---|---|
| Eventos, consentimiento, auditoría, cola offline | Implementado | Núcleo determinista listo para MVP técnico. |
| Cifrado local | Implementado opcional | Requiere `alfabetia_FERNET_KEY`; sin llave opera en modo desarrollo. |
| Codificación cualitativa | Heurística + LLM opcional | Debe calibrarse con codebook co-diseñado e intercodificación humana. |
| Modelo mental y grafos | Implementado como hipótesis computacional | No debe tratarse como diagnóstico psicológico ni evidencia primaria. |
| Agrupamiento | Heurístico transparente | Requiere análisis de sensibilidad y validación participativa. |
| Rutas pedagógicas | Borradores revisables | Cualquier modificación de `M_curr` requiere aprobación humana. |
| Evidencia empírica | Pendiente | El piloto longitudinal debe medir aprendizaje, confianza, gobernanza y validez ecológica. |

## Instalación

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,ollama]"
```

## Configuración local con Ollama

```bash
ollama serve
ollama pull qwen3:8b
export alfabetia_LLM_PROVIDER=ollama
export alfabetia_OLLAMA_MODEL=qwen3:8b
export alfabetia_OLLAMA_BASE_URL=http://localhost:11434
```

Para demos reproducibles sin invocar ningún modelo:

```bash
export alfabetia_FORCE_STUB_LLM=1
```

## Seguridad local mínima

```bash
# Generar llave Fernet para cifrado local
AlfabetIA gen-key
export alfabetia_FERNET_KEY="<llave>"
export alfabetia_AUDIT_SECRET="<secreto-largo-para-firmas-hmac>"
```

## Uso rápido

```bash
AlfabetIA init-db
AlfabetIA seed
AlfabetIA demo-cold-start --output examples/cold_start_output.json
AlfabetIA inspect
AlfabetIA run-api --host 127.0.0.1 --port 8000
```

Endpoints principales:

```text
POST /events
GET  /participants/{pid}/mental-model
GET  /participants/{pid}/route
POST /participants/{pid}/revoke
GET  /reviews
POST /reviews/{review_id}/approve
GET  /audit
GET  /deltas
POST /demo/cold-start
```

## Pruebas

```bash
pytest
```

La suite cubre consentimiento granular, revocación/tombstones, hash-chain de auditoría, deltas firmados, distancia híbrida, agrupamiento, planeación pedagógica y flujo de orquestación.

## Estructura

```text
src/alfabetia_rural/
  agents/        # ASUP, AGOV, AING, AETHNO, ACODE, AMIND, AFAIR, APLAN, AEXPL, ASYNC
  api/           # FastAPI
  domain/        # contratos Pydantic y enums
  llm/           # Stub, Ollama local y adaptador LangChain-Ollama opcional
  services/      # orquestación, agrupamiento y corrida en frío
  storage/       # SQLite, cifrado local, hash-chain, deltas y revocaciones
  utils/         # serialización, hashing, distancias de grafos

data/            # L0, C0 y Pi0 semilla
docs/            # auditoría, roadmap, validación, seguridad y Ollama local
tests/           # pruebas automatizadas
examples/        # salida cold-start generada
```

## Decisión de diseño sobre LangChain/LangGraph

LangChain `1.2.15`, LangGraph `1.1.8` y `langchain-ollama 1.1.0` están declarados como extras opcionales para laboratorio y adaptadores periféricos. El backbone permanece en Python explícito porque consentimiento, revocación, auditoría, revisión humana y sincronización offline no deben depender de magia agentic ni de conversación libre entre agentes.
=======
# Arquitectura Multiagente Para caracterizacion algabetizacional en comunidades rurales

## Tesis operacional

AlfabetIA Rural es un sistema de apoyo decisional human-in-the-loop. El sistema sugiere, organiza, alerta y documenta; comunidad, facilitador, auditor y equipo curricular retienen autoridad final.

## Capas

1. **Adquisición territorial:** AING captura y normaliza narrativas.
2. **Control normativo:** AGOV, ASUP, AFAIR y ASYNC aplican compuertas, revisión, persistencia y sincronización.
3. **Interpretación netnográfica:** AETHNO, ACODE y AMIND reconstruyen hipótesis de modelo mental.
4. **Apoyo pedagógico-curricular:** APLAN y AEXPL proponen rutas y explicaciones.

## Contrato entre agentes

No hay conversación libre entre agentes. El flujo usa eventos tipados, memorias separadas y compuertas:

```text
relato consentido -> AGOV -> AING -> AETHNO -> ACODE -> AMIND -> AFAIR -> APLAN -> AEXPL -> ASUP/ASYNC
```

## Memorias

| Memoria | Implementación | Control |
|---|---|---|
| M_raw | `events` | cifrado opcional, tombstone, retención |
| M_sem | `normalized_segments`, códigos en auditoría | evidencia permitida, incertidumbre |
| M_graph | `mental_models` versionados | revisión por contradicción |
| M_policy | settings + revocations | AGOV/auditor |
| M_audit | `audit` hash-chain | append-only lógico |
| M_curr | `routes` y reviews | aprobación humana obligatoria |

## Revisión humana

Toda ruta candidata abre review `M_CURR`. Los estados de revisión no son decorativos: sin aprobación humana, las rutas permanecen como borradores revisables.
>>>>>>> origin/main
