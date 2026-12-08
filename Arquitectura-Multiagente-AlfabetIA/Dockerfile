# ============================================================
# Dockerfile – Backend AlfabetIA Rural (FastAPI + SQLite)
# ============================================================
# Multi-stage: build instala deps, runtime es imagen mínima.
# ============================================================

# ---------- Stage 1: builder ----------
FROM python:3.12-slim AS builder

WORKDIR /build

# Herramientas de compilación mínimas
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copiar solo los archivos de metadatos primero (mejor cache layer)
COPY pyproject.toml ./
COPY src/ ./src/

# Instalar en directorio temporal con pip wheel cache
RUN pip install --upgrade pip \
    && pip install --no-cache-dir build \
    && pip install --no-cache-dir .

# ---------- Stage 2: runtime ----------
FROM python:3.12-slim AS runtime

LABEL maintainer="AlfabetIA Rural Engineering Committee"
LABEL version="0.3.0"
LABEL description="Backend AlfabetIA Rural - FastAPI + SQLite"

# Usuario no-root para seguridad
RUN groupadd --gid 1001 alfabetia \
    && useradd --uid 1001 --gid 1001 --no-create-home --shell /bin/false alfabetia

WORKDIR /app

# Copiar dependencias instaladas desde el builder
COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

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
ENV alfabetia_DB_PATH=/app/runtime/alfabetia_rural.db
ENV alfabetia_LLM_PROVIDER=openai
ENV alfabetia_OPENAI_BASE_URL=https://api.deepseek.com/v1
ENV alfabetia_OPENAI_MODEL=deepseek-chat
ENV PYTHONPATH=/app/src
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

USER alfabetia

# Comando de arranque (respeta $PORT en PaaS gratuitos como Render, o 8000 por defecto)
CMD ["sh", "-c", "uvicorn alfabetia_rural.api.app:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --no-access-log"]
