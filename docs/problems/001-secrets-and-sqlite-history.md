# Problema: Secretos locales y binarios SQLite en historial de Git (H-15)

## Situación
Durante la auditoría de línea base (`v0.3.0`, hallazgo `H-15`) se identificaron dos riesgos de higiene y seguridad en el repositorio:
1. En commits de junio de 2026 se versionaron binarios temporales de SQLite (`alfabetia_rural.db-shm`, `alfabetia_rural.db-wal`, `etno_ia_rural.db-shm`, `etno_ia_rural.db-wal`).
2. El entorno local utiliza un archivo `.env` con API key LLM y llave Fernet que debían rotarse y confirmarse fuera del historial de Git, además de unificar el prefijo de variables a `ALFABETIA_*`.

## Tarea
- Verificar mediante historial completo de Git si `.env` fue expuesto en algún commit.
- Evitar de forma definitiva que archivos `.env*` (salvo `.example`) o binarios `*.db*` / `*.sqlite*` vuelvan a ser rastreados en el repositorio.
- Rotar las credenciales locales (`ALFABETIA_OPENAI_API_KEY`, `ALFABETIA_FERNET_KEY`, `ALFABETIA_AUDIT_SECRET`).

## Acción
1. Se auditó el historial completo con `git log --all --full-history --stat -- "**/.env"`, confirmando **0 commits** con `.env` (siempre estuvo ignorado por `Arquitectura-Multiagente-AlfabetIA/.gitignore`).
2. Se generalizaron las reglas en `.gitignore` raíz para ignorar `*.db`, `*.db-shm`, `*.db-wal`, `*.sqlite` y `*.sqlite3` en cualquier directorio.
3. Se añadió una verificación automática en `.github/workflows/ci.yml` que falla el build si `git ls-files` detecta archivos `.env*` (no `.example`) o binarios SQLite.
4. Se documentó la rotación de llaves locales con `uv run alfabetia gen-key` y actualización de `.env` al prefijo `ALFABETIA_*`. (El historial antiguo de `.db-shm`/`.db-wal` queda registrado en este caso STAR; una reescritura con `git filter-repo` se evaluará solo si se requiere limpiar commits históricos previos a `v0.3.0`.)

## Resultado
- `.env` confirmado fuera del historial de Git.
- Protección preventiva activa tanto en `.gitignore` como en CI ante cada PR.
- **Aprendizaje:** ignorar solo `runtime/` no basta si se generan bases de datos en otras rutas; las reglas globales por extensión y el guardrail en CI cierran la brecha desde la raíz.
