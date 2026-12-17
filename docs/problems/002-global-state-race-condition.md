# Problema: Estado global mutable bajo concurrencia en la API (H-04)

## Situación
En la línea base (`v0.3.0`, hallazgo `H-04`), `Arquitectura-Multiagente-AlfabetIA/src/alfabetia_rural/api/app.py` creaba `store` y `orchestrator` al importar el módulo, y los endpoints `POST /demo/cold-start` y `POST /segments/recalculate` reasignaban `global orchestrator` según el parámetro `use_stub`.

Al reproducir el escenario con `tests/test_api_concurrency.py`:
- `GET /health` cambió de `cloud_api` a `stub` tras una llamada concurrente a `POST /demo/cold-start?use_stub=true` (`AssertionError: assert 'stub' == 'cloud_api'`).
- Las variables `ALFABETIA_DB_PATH` y `ALFABETIA_LLM_PROVIDER` configuradas antes de `TestClient(app)` eran ignoradas porque el estado se había fijado en tiempo de importación.

## Tarea
Eliminar el estado global mutable en `api/app.py`, inicializar dependencias en el ciclo de vida de la aplicación (`lifespan`) y pasar `force_stub` por petición sin afectar a otros clientes concurrentes.

## Acción
1. Se reprodujo la falla en `tests/test_api_concurrency.py` antes de tocar el código de producción.
2. Se evaluaron opciones y se documentó la decisión en `docs/adr/003-request-dependency-injection.md`.
3. Se migró `api/app.py` a `lifespan` (`app.state.settings`, `app.state.store`, `app.state.orchestrator`) e inyección vía `Depends(get_store)`, `Depends(get_orchestrator)` y `Depends(get_orchestrator_for_request)`.
4. Se actualizó `tests/test_segment_recalculation.py` para usar `app.dependency_overrides` en lugar de mutar atributos globales.

## Resultado
- `tests/test_api_concurrency.py` pasó de fallar (`'stub' == 'cloud_api'`) a pasar consistentemente bajo ejecución concurrente con `ThreadPoolExecutor`.
- Toda la suite de pruebas (`uv run pytest`) y `uv run ruff check .` pasaron en verde.
- **Aprendizaje:** nunca instanciar clientes, stores ni configuraciones al importar un módulo FastAPI, y jamás usar `global` para variar comportamiento por petición.
