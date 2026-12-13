# ============================================================
# Dockerfile – Backend AlfabetIA Rural (FastAPI + SQLite)
# ============================================================
# Multi-stage: build instala deps, runtime es imagen mínima.
# ============================================================

# ---------- Stage 1: builder ----------
FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /build

# Herramientas de compilación mínimas
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copiar metadatos y lockfile primero (mejor cache layer)
COPY pyproject.toml uv.lock ./

# Instalar dependencias fijadas en uv.lock sin dev dependencies
RUN uv sync --frozen --no-dev --no-install-project

# Copiar código fuente e instalar el proyecto en /build/.venv
COPY src/ ./src/
RUN uv sync --frozen --no-dev --no-editable

# ---------- Stage 2: runtime ----------
FROM python:3.12-slim AS runtime

LABEL maintainer="AlfabetIA Rural Engineering Committee"
LABEL version="0.3.0"
LABEL description="Backend AlfabetIA Rural - FastAPI + SQLite"

# Usuario no-root para seguridad
RUN groupadd --gid 1001 alfabetia \
    && useradd --uid 1001 --gid 1001 --no-create-home --shell /bin/false alfabetia

WORKDIR /app

# Copiar entorno virtual construido con uv desde el builder
COPY --from=builder /build/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH"

# Copiar código fuente y datos
COPY src/ ./src/
COPY data/ ./data/

# Crear directorio runtime con permisos correctos
# (el volumen de Docker lo montará aquí)
RUN mkdir -p /app/runtime \
    && chown -R alfabetia:alfabetia /app

# Exponer el puerto de FastAPI
EXPOSE 8000

# Variables de entorno con defaults seguros
ENV ALFABETIA_DB_PATH=/app/runtime/alfabetia_rural.db
ENV ALFABETIA_LLM_PROVIDER=openai
ENV ALFABETIA_OPENAI_BASE_URL=https://api.deepseek.com/v1
ENV ALFABETIA_OPENAI_MODEL=deepseek-chat
ENV PYTHONPATH=/app/src
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

USER alfabetia

# Comando de arranque (respeta $PORT en PaaS gratuitos como Render, o 8000 por defecto)
CMD ["sh", "-c", "uvicorn alfabetia_rural.api.app:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --no-access-log"]
