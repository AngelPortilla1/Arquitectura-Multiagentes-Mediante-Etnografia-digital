# ADR-003: Inyección de configuración y dependencias por petición en FastAPI

- **Estado:** aceptada
- **Fecha:** 2026-12-16

## Contexto
Hallazgo `H-04`: `api/app.py` instanciaba `store` y `orchestrator` a nivel de módulo (*import-time*) y los endpoints `/demo/cold-start` y `/segments/recalculate` mutaban `global orchestrator` al recibir `use_stub`. Esto producía condiciones de carrera entre peticiones concurrentes e impedía configurar el entorno dinámicamente en pruebas.

## Opciones
- **Opción A (`lifespan` en `app.state` + `Depends` + orquestador por llamada para `use_stub`):**
  - `lifespan` inicializa `settings`, `store` y el `orchestrator` base en `app.state`.
  - Los endpoints reciben dependencias vía `Depends(get_store)` y `Depends(get_orchestrator)`.
  - Los endpoints con `use_stub` usan `Depends(get_orchestrator_for_request)`, que construye un `Orchestrator` efímero para esa petición si `use_stub != settings.force_stub_llm`, sin mutar `app.state.orchestrator`.
  - *Ventajas:* cero estado global mutable, reutiliza `store` y YAMLs en el flujo normal, soporta `app.dependency_overrides` y respeta variables de entorno en `TestClient(app)`.
  - *Costos:* en peticiones con `use_stub` distinto al valor por defecto se instancia un `Orchestrator` en memoria por llamada.
- **Opción B (Construir `Settings`, `SQLiteStore` y `Orchestrator` desde cero en cada petición):**
  - *Ventajas:* aislamiento completo por request.
  - *Costos:* reabre `SQLiteStore` y relee los archivos YAML en cada petición HTTP.

## Experimento
Se escribió `tests/test_api_concurrency.py` antes del cambio y se confirmó la falla en `v0.3.0`: una llamada a `POST /demo/cold-start?use_stub=true` mutó el proveedor reportado por `GET /health` de `cloud_api` a `stub`, y el módulo ignoró las variables de entorno configuradas por `monkeypatch` tras el import.

## Decisión
Se adopta la **Opción A**: inicialización mediante `lifespan` en `app.state`, inyección por `Depends` en todos los endpoints y construcción por llamada en `get_orchestrator_for_request` sin mutar estado compartido.

## Consecuencias
- **Se gana:** seguridad bajo concurrencia, pruebas aisladas sin efectos colaterales y cumplimiento de las prácticas estándar de FastAPI.
- **Se paga:** los tests que reemplazan dependencias deben usar `app.dependency_overrides` y `with TestClient(app)` para ejecutar el `lifespan`.
- **Cuándo revisar:** en la Fase 3 si se introduce un *pool* de conexiones o sesiones por transacción (por ejemplo con SQLAlchemy/Alembic o PostgreSQL).
