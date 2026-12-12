# ADR-002: Versionado de `uv.lock` y paridad de dependencias con Docker

- **Estado:** aceptada
- **Fecha:** 2026-12-11

## Contexto
Hallazgo `H-16`: el entorno local utiliza `uv`, mientras que `Arquitectura-Multiagente-AlfabetIA/Dockerfile` instala dependencias con `pip install --no-cache-dir .` leyendo únicamente `pyproject.toml` (que declara rangos abiertos). Además, `uv.lock` fue agregado y posteriormente eliminado en el historial previo (`75c175d`), lo que impide garantizar reproducibilidad exacta entre local, CI y contenedores Docker.

## Opciones
- **Opción A (Versionar `uv.lock` y usar `uv` en `Dockerfile`):** incluir `Arquitectura-Multiagente-AlfabetIA/uv.lock` en Git y actualizar el stage `builder` del `Dockerfile` para instalar dependencias fijadas con `uv` (`--frozen --no-dev`), sin alterar `docker-compose.yml`.
  - *Ventajas:* paridad del 100% de versiones entre entorno local, GitHub Actions (CI) y Docker; builds reproducibles y más rápidos.
  - *Costos:* requiere actualizar el stage `builder` del `Dockerfile` y regenerar `uv.lock` cuando cambien dependencias en `pyproject.toml`.
- **Opción B (Versionar `uv.lock` solo para local/CI y mantener `pip` en `Dockerfile`):**
  - *Ventajas:* no modifica el `Dockerfile`.
  - *Costos:* mantiene riesgo de *drift* de versiones entre Docker y las pruebas ejecutadas en CI/local.
- **Opción C (No versionar `uv.lock`):**
  - *Ventajas:* cero mantenimiento de lockfile.
  - *Costos:* pérdida de reproducibilidad en CI y producción.

## Experimento
Se inspeccionaron `Arquitectura-Multiagente-AlfabetIA/pyproject.toml`, `Arquitectura-Multiagente-AlfabetIA/Dockerfile` y `docker-compose.yml`. Se verificó que `pyproject.toml` tiene rangos abiertos (p. ej. `pydantic>=2.12.0,<3.0.0`) y que `docker-compose.yml` delega la instalación completamente al `Dockerfile`, por lo que cambiar el instalador dentro del `Dockerfile` no rompe la interfaz de Compose.

## Decisión
Se elige la **Opción A**: versionar `Arquitectura-Multiagente-AlfabetIA/uv.lock` en el repositorio y migrar el stage `builder` del `Dockerfile` del backend para instalar con `uv` usando el lockfile (`--frozen`), asegurando paridad total entre local, CI y Docker. La implementación técnica del `Dockerfile` y la inclusión de `uv.lock` se ejecutarán en su PR dedicado dentro de la Fase 0 (`H-16`).

## Consecuencias
- **Se gana:** builds deterministas, eliminación de discrepancias "en local funciona pero en Docker falla" y alineación con la regla de uso exclusivo de `uv`.
- **Se paga:** obligación de ejecutar `uv lock` y commitear `uv.lock` cada vez que se modifique `pyproject.toml`.
- **Cuándo revisar:** si se adopta un registry de artefactos/wheels precompilados o se cambia el gestor de paquetes del proyecto.
