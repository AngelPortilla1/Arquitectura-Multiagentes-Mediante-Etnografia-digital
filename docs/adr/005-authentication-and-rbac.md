# ADR-005: Autenticación JWT propia, roles de la v1 (P2) y matriz RBAC (D1)

- **Estado:** aceptada
- **Fecha:** 2026-12-31

## Contexto
Hallazgos críticos `H-01` (ausencia total de autenticación y autorización en la API, incluida la exposición pública de `POST /demo/cold-start`) y `H-08` (`resolved_by` aceptado como parámetro controlado por el cliente en aprobación/rechazo de revisiones). El proyecto maneja relatos de comunidades rurales y posibles menores en entornos con conectividad intermitente (*offline-first*), por lo que la solución de identidad debe operar sin depender de servicios en la nube y ofrecer trazabilidad estricta por actor.

Decisiones previas resueltas por el dueño del proyecto:
- **P2 (Actores en v1):** cuentas/roles para operadores y participantes: `participant`, `facilitator`, `curriculum_team`, `data_auditor`, `community_delegate` y `admin`.
- **D1 (Método de autenticación):** JWT propio (`access` + `refresh` tokens revocables) con hashing seguro de contraseñas.
- **Política `/demo/cold-start`:** restringido exclusivamente al rol `admin` y deshabilitado en `ALFABETIA_ENV=production` salvo habilitación explícita por bandera (`ALFABETIA_ENABLE_DEMO_ENDPOINTS=1`).

## Opciones
- **Opción A (JWT propio `HS256` con `access` corto + `refresh` rotativo/revocable en SQLite + Argon2id):**
  - *Ventajas:* 100% autocontenido y compatible con operación *offline-first* en campo; revocación real en logout y detección de reutilización de refresh tokens; hashing Argon2id resistente a GPU/ASIC (`argon2-cffi`); estándar con `PyJWT` sin reinventar criptografía.
  - *Costos:* responsabilidad propia de gestionar contraseñas, rotación de tokens, secreto `ALFABETIA_JWT_SECRET` y bloqueo ante fuerza bruta en login.
- **Opción B (Proveedor externo OIDC/OAuth2: Auth0, Keycloak, Clerk):**
  - *Ventajas:* delega gestión de credenciales y MFA.
  - *Costos:* rompe el modo *offline-first* si depende de nube o introduce infraestructura pesada adicional (Keycloak + JVM/DB) desproporcionada para el prototipo.
- **Opción C (Esquema híbrido con contraseña para operadores y código/enlace temporal para participantes):**
  - *Ventajas:* reduce fricción para participantes en campo.
  - *Costos:* duplica flujos de emisión, expiración y revocación de credenciales; puede añadirse posteriormente sobre el rol `participant` ya existente.

## Experimento
Se verificó la compatibilidad de `pyjwt` y `argon2-cffi` con Python 3.11+/3.12 y `uv.lock`, confirmando instalación sin compilación nativa en Windows y Linux. Asimismo se revisaron los 20 endpoints actuales de `api/app.py` para definir una matriz de privilegio mínimo con verificación de propiedad (*anti-BOLA*, OWASP API1) sobre el `pid` asociado a cuentas `participant`.

## Decisión
Se adopta la **Opción A** con los siguientes controles:
1. **Roles (`UserRole`):** `participant`, `facilitator`, `curriculum_team`, `data_auditor`, `community_delegate` y `admin`. Las cuentas con rol `participant` se vinculan a un `participant_pid` específico para aplicar control de propiedad.
2. **Hashing de contraseñas:** Argon2id mediante `argon2-cffi`, con verificación de tiempo constante (incluyendo hash simulado ante usuarios inexistentes para mitigar enumeración).
3. **Tokens JWT (`PyJWT`, `HS256`):**
   - `access_token` de corta duración (`15 min` por defecto, `ALFABETIA_ACCESS_TOKEN_TTL_MINUTES`), con claims `sub`, `username`, `role`, `pid`, `type="access"`, `jti`, `iat`, `exp`.
   - `refresh_token` de duración configurable (`7 días` por defecto, `ALFABETIA_REFRESH_TOKEN_TTL_DAYS`), almacenado en SQLite (`refresh_tokens`) únicamente como hash SHA-256.
   - **Rotación y detección de reuso:** `POST /api/v1/auth/refresh` invalida el refresh token usado y emite un nuevo par; si se presenta un refresh token ya revocado, se revocan todos los tokens activos del usuario y se responde `401`.
   - **Secreto obligatorio en producción:** si `ALFABETIA_ENV=production`, el arranque falla rápidamente si `ALFABETIA_JWT_SECRET` falta o tiene menos de 32 caracteres. En desarrollo/pruebas sin variable definida, se genera un secreto efímero por proceso con CSPRNG.
4. **Límite de intentos en login:** persistido en `login_attempts` (por defecto `5` fallos en una ventana de `15 min` bloquean la cuenta durante `15 min` con HTTP `429` y cabecera `Retry-After`).
5. **Auditoría sin fugas:** eventos de autenticación (`login_success`, `login_failed`, `login_locked`, `token_refresh`, `token_reuse_detected`, `logout`, `user_created`) se registran en `audit` sin guardar contraseñas ni tokens en texto plano.
6. **Integridad de `resolved_by` (`H-08`):** los endpoints de aprobación/rechazo de revisiones eliminan el parámetro controlado por el cliente y obtienen `resolved_by` exclusivamente del usuario autenticado.
7. **Protección de `/demo/cold-start`:** exige rol `admin` y responde `403` si `ALFABETIA_ENV=production` y `ALFABETIA_ENABLE_DEMO_ENDPOINTS != 1`.

### Matriz de autorización RBAC (endpoint × rol)

| Endpoint | Público | `participant` | `facilitator` | `curriculum_team` | `data_auditor` | `community_delegate` | `admin` | Regla adicional |
|---|---|---|---|---|---|---|---|---|
| `GET /health` | Sí | Sí | Sí | Sí | Sí | Sí | Sí | Sonda pública |
| `POST /api/v1/auth/login` | Sí | Sí | Sí | Sí | Sí | Sí | Sí | Lockout por intentos fallidos |
| `POST /api/v1/auth/refresh` | Sí* | Sí | Sí | Sí | Sí | Sí | Sí | Exige refresh token válido |
| `POST /api/v1/auth/logout` | No | Sí | Sí | Sí | Sí | Sí | Sí | Bearer obligatorio |
| `GET /api/v1/auth/me` | No | Sí | Sí | Sí | Sí | Sí | Sí | Identidad propia |
| `GET /api/v1/agents/status` | No | No | Sí | Sí | Sí | Sí | Sí | — |
| `GET /api/v1/dashboard/summary` | No | No | Sí | Sí | Sí | Sí | Sí | — |
| `POST /api/v1/events` | No | Propio `pid` | Sí | No | No | No | Sí | Anti-BOLA en `event.pid` |
| `POST /api/v1/participants/{pid}/chat` | No | Propio `pid` | Sí | No | No | No | Sí | Anti-BOLA en `pid` |
| `GET /api/v1/participants/{pid}/chat/history` | No | Propio `pid` | Sí | No | Sí | No | Sí | Anti-BOLA en `pid` |
| `GET /api/v1/participants` | No | No | Sí | Sí | Sí | Sí | Sí | — |
| `GET /api/v1/participants/consents` | No | No | Sí | No | Sí | Sí | Sí | — |
| `GET /api/v1/participants/{pid}/mental-model` | No | Propio `pid` | Sí | Sí | Sí | No | Sí | Anti-BOLA en `pid` |
| `GET /api/v1/participants/{pid}/route` | No | Propio `pid` | Sí | Sí | Sí | Sí | Sí | Anti-BOLA en `pid` |
| `POST /api/v1/participants/{pid}/route/generate` | No | No | Sí | Sí | No | No | Sí | — |
| `POST /api/v1/participants/{pid}/revoke` | No | Propio `pid` | Sí | No | Sí | No | Sí | Anti-BOLA en `pid` |
| `GET /api/v1/segments` | No | No | Sí | Sí | Sí | Sí | Sí | — |
| `POST /api/v1/segments/recalculate` | No | No | Sí | Sí | No | No | Sí | — |
| `GET /api/v1/reviews` | No | No | Sí | Sí | Sí | Sí | Sí | — |
| `POST /api/v1/reviews/{review_id}/approve` | No | No | Sí | Sí | Sí | Sí | Sí | `resolved_by` desde token |
| `POST /api/v1/reviews/{review_id}/reject` | No | No | Sí | Sí | Sí | Sí | Sí | `resolved_by` desde token |
| `GET /api/v1/audit` | No | No | No | No | Sí | Sí | Sí | — |
| `GET /api/v1/deltas` | No | No | Sí | No | Sí | No | Sí | — |
| `POST /api/v1/demo/cold-start` | No | No | No | No | No | No | Sí* | Bloqueado en `production` salvo flag |

## Consecuencias
- **Se gana:** autenticación auditable, revocable y compatible con operación offline, mitigación de OWASP API1/API2/API5 y trazabilidad real de acciones humanas (`resolved_by`).
- **Se paga:** necesidad de aprovisionar el primer usuario (`alfabetia create-user`) y enviar cabecera `Authorization: Bearer <token>` desde el frontend al migrarlo.
- **Cuándo revisar:** al escalar a múltiples instancias/nodos o si un piloto institucional exige federación SSO/OIDC o códigos temporales de un solo uso para participantes.
