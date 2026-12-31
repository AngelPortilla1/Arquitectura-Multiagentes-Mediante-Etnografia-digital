# ADR-004: Versionado `/api/v1`, paginación acotada y compatibilidad temporal legacy

- **Estado:** aceptada
- **Fecha:** 2026-12-30

## Contexto
Hallazgo `H-12` (Issue `#13`): la API FastAPI exponía sus ~20 endpoints directamente en la raíz sin prefijo de versión, devolvía listados sin límite (`GET /participants`, `/participants/consents`, `/participants/{pid}/chat/history`, `/segments`, `/reviews`, `/audit`, `/deltas`) y no declaraba `response_model` explícito en ninguna ruta, dejando el esquema OpenAPI incompleto. Al mismo tiempo, el cliente React existente (`fronted-alfabetia/src/api/client.js`) consume aún las rutas raíz y espera arreglos JSON en los listados mientras se planifica su migración.

## Opciones
- **Opción A (Solo `/api/v1` rompiendo rutas raíz de inmediato):** mover todas las rutas de negocio bajo `/api/v1` y eliminar las rutas raíz en el mismo cambio.
  - *Ventajas:* código mínimo en `api/app.py`, una única superficie HTTP.
  - *Costos:* rompe el cliente `fronted-alfabetia` hasta que se actualicen simultáneamente todas sus páginas y llamadas de listado.
- **Opción B (`/api/v1` canónico con `PaginatedResponse[T]` + alias legacy temporales ocultos de OpenAPI):**
  - Mantener `GET /health` en la raíz como endpoint de infraestructura/sonda y exponer los 19 endpoints de negocio bajo `APIRouter(prefix="/api/v1")`, todos con `response_model` tipado y paginación acotada (`limit` por defecto `50`, rango `[1, 200]`; `offset >= 0`) en sobre `PaginatedResponse[T]` (`items`, `total`, `limit`, `offset`, `has_more`).
  - Mantener temporalmente un `legacy_router` con `include_in_schema=False` que reutiliza los mismos handlers de negocio, aplica los mismos límites de paginación (`limit <= 200`), conserva el formato arreglo en los 7 listados raíz para `fronted-alfabetia` y emite cabeceras `Deprecation: true`, `Link: </api/v1/...>; rel="successor-version"` y `X-Total-Count`.
  - *Ventajas:* contrato OpenAPI 100% versionado y tipado, listados acotados en SQLite (`LIMIT`/`OFFSET` + `COUNT`), cero ruptura del frontend actual y señal estándar de deprecación para migrar el cliente de forma desacoplada.
  - *Costos:* requiere mantener 7 wrappers finos de compatibilidad hasta retirar el router legacy tras la migración del frontend.
- **Opción C (Listados como arreglo plano + cabecera `X-Total-Count` también en `/api/v1`):**
  - *Ventajas:* los alias legacy y `/api/v1` comparten exactamente la misma forma JSON.
  - *Costos:* oculta `total` y `has_more` fuera del contrato JSON/OpenAPI y complica el tipado de clientes generados.

## Experimento
Se inspeccionaron las páginas del frontend (`P0_Home.jsx`, `P_DashboardResumen.jsx`, `P_GestionConsentimiento.jsx`, `P_ChatEtnografico.jsx`) confirmando que esperan arreglos JSON en las rutas actuales. Se implementó la Opción B en `api/schemas.py`, `storage/sqlite_store.py` y `api/app.py`, y se validó con `tests/test_api_v1_contract.py` que `/openapi.json` solo expone `/health` y `/api/v1/*`, todos con `response_model` tipado y paginación acotada, mientras las rutas legacy continúan sirviendo al frontend con cabeceras `Deprecation`, `Link` y `X-Total-Count`.

## Decisión
Se adopta la **Opción B**:
1. `GET /health` permanece en la raíz; los 19 endpoints de negocio se versionan bajo `/api/v1`.
2. Todos los endpoints declaran `response_model` explícito en Pydantic (`api/schemas.py` y modelos de `domain/`).
3. Los 7 endpoints de listado implementan paginación SQL acotada (`limit` entre `1` y `200`, por defecto `50`; `offset >= 0`) y devuelven `PaginatedResponse[T]` en `/api/v1`.
4. Los alias legacy sin prefijo permanecen temporalmente con `include_in_schema=False`, límites de paginación activos y cabeceras `Deprecation` + `Link` + `X-Total-Count`.

## Consecuencias
- **Se gana:** esquema OpenAPI completo y verificable por test, protección contra respuestas sin cota de tamaño y desacoplamiento seguro entre la evolución del backend y la migración del frontend.
- **Se paga:** deuda temporal acotada en `legacy_router` dentro de `api/app.py`.
- **Cuándo revisar:** eliminar `legacy_router` en cuanto `fronted-alfabetia/src/api/client.js` y sus vistas migren a `/api/v1` (Fase 6 o PR dedicado de frontend).
