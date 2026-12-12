# ADR-001: Estrategia de ramas, integración y revisión en Git

- **Estado:** aceptada
- **Fecha:** 2026-12-11

## Contexto
El plan de pulido simula un equipo de ingeniería en GitHub (PM, Dev, Reviewer) operado por una sola persona, con rama `main` protegida, CI obligatorio y commits atómicos. Se requiere definir la estrategia de ramificación, el método de integración y los criterios mínimos de revisión antes de iniciar cambios técnicos.

## Opciones
- **Opción A (Trunk-based con ramas cortas + Squash merge):** una sola rama permanente (`main`). Cada issue se trabaja en una rama corta `tipo/123-descripcion-corta`, con commits atómicos (Conventional Commits), PR menor a ~400 líneas, CI verde y `squash` al integrar en `main`.
  - *Ventajas:* flujo ágil para un desarrollador individual, sin conflictos prolongados entre ramas de integración, historial limpio en `main` (un commit por PR enlazado al issue).
  - *Costos:* exige mantener `main` siempre estable mediante CI y PRs pequeños.
- **Opción B (GitFlow):** ramas permanentes `main` y `develop`, más `feature/*`, `release/*` y `hotfix/*`.
  - *Ventajas:* útil para múltiples versiones en paralelo.
  - *Costos:* sobrecarga operativa innecesaria para un solo mantenedor y mayor fricción al integrar cambios pequeños.

## Experimento
Se configuró la estructura inicial en `main` (`.github/ISSUE_TEMPLATE/task.md`, `.github/PULL_REQUEST_TEMPLATE.md`, `.github/workflows/ci.yml`) y se etiquetó la línea base `v0.3.0`, comprobando que el flujo con ramas cortas desde `main` es directo y compatible con GitHub Projects y milestones por fase.

## Decisión
Se adopta **Trunk-based development** con:
1. Ramas cortas desde `main` con formato `tipo/123-descripcion-corta` (`feat/`, `fix/`, `docs/`, `chore/`, `security/`, `ci/`).
2. Integración mediante **Squash and merge** en GitHub, manteniendo commits atómicos en la rama de trabajo (limpiando con `git rebase -i` si hace falta antes de abrir el PR).
3. Requisitos mínimos de revisión por PR: CI verde (`pytest` y `ruff`), `< ~400` líneas (salvo refactors justificados), issue enlazado (`Closes #123`), documentación/ADR actualizado si hubo decisión y checklist del template completado.

## Consecuencias
- **Se gana:** historial lineal y trazable en `main`, ciclos de feedback rápidos y menor riesgo de conflictos.
- **Se paga:** disciplina al dividir tareas en PRs pequeños y no hacer *push* directo a `main` una vez protegida.
- **Cuándo revisar:** al finalizar la Fase 2 o si se incorpora un segundo desarrollador activo al repositorio.
