#!/usr/bin/env bash
# ============================================================
# deploy.sh – Script de despliegue en VPS para AlfabetIA Rural
# ============================================================
# Uso:
#   chmod +x scripts/deploy.sh
#   ./scripts/deploy.sh
#
# Prerrequisitos en el VPS:
#   - Ubuntu 22.04 / Debian 12
#   - Docker + Docker Compose v2 instalados
#   - Git instalado
#   - Archivo .env.production.local rellenado
# ============================================================
set -euo pipefail

# ── Colores ──────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
BLUE='\033[0;34m'; NC='\033[0m'

info()  { echo -e "${BLUE}[INFO]${NC}  $*"; }
ok()    { echo -e "${GREEN}[OK]${NC}    $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
error() { echo -e "${RED}[ERROR]${NC} $*" >&2; exit 1; }

# ── Variables ────────────────────────────────────────────────
ENV_FILE="${ENV_FILE:-.env.production.local}"
COMPOSE_FILE="docker-compose.yml"

# ── Verificaciones ───────────────────────────────────────────
info "Verificando prerrequisitos..."

command -v docker >/dev/null 2>&1 || error "Docker no está instalado. Instálalo con: curl -fsSL https://get.docker.com | sh"
command -v git    >/dev/null 2>&1 || error "Git no está instalado."

# Docker Compose v2 (plugin)
if ! docker compose version >/dev/null 2>&1; then
    error "Docker Compose v2 no está disponible. Actualiza Docker."
fi

[[ -f "$ENV_FILE" ]] || error "No se encontró '$ENV_FILE'. Copia .env.production.example y rellena los valores reales."

# Verificar que los valores placeholder han sido reemplazados
if grep -q "REEMPLAZA_CON" "$ENV_FILE"; then
    error "Aún hay valores placeholder en '$ENV_FILE'. Por favor rellénalos antes de desplegar."
fi

ok "Prerrequisitos OK"

# ── Pull de código ───────────────────────────────────────────
info "Actualizando código del repositorio..."
git pull origin main
ok "Código actualizado"

# ── Build y despliegue ───────────────────────────────────────
info "Construyendo imágenes Docker..."
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" build --no-cache

info "Iniciando servicios..."
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" up -d

# ── Verificación de salud ────────────────────────────────────
info "Esperando que el backend esté listo (hasta 60s)..."
MAX_WAIT=60
ELAPSED=0
until docker compose exec backend python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" 2>/dev/null; do
    sleep 5
    ELAPSED=$((ELAPSED + 5))
    if [[ $ELAPSED -ge $MAX_WAIT ]]; then
        warn "El backend tardó más de ${MAX_WAIT}s en responder. Revisa los logs:"
        docker compose logs backend --tail=30
        break
    fi
    info "Esperando... (${ELAPSED}s)"
done

# ── Resumen ──────────────────────────────────────────────────
echo ""
echo -e "${GREEN}═══════════════════════════════════════${NC}"
echo -e "${GREEN}  AlfabetIA Rural desplegado con éxito  ${NC}"
echo -e "${GREEN}═══════════════════════════════════════${NC}"
echo ""
echo "  Servicios en ejecución:"
docker compose --env-file "$ENV_FILE" ps
echo ""
echo "  Comandos útiles:"
echo "    Ver logs backend:   docker compose logs -f backend"
echo "    Ver logs frontend:  docker compose logs -f frontend"
echo "    Ver logs proxy:     docker compose logs -f proxy"
echo "    Detener todo:       docker compose down"
echo "    Backup DB:          ./scripts/backup-db.sh"
echo ""
