#!/usr/bin/env bash
# ============================================================
# backup-db.sh – Backup de la base de datos SQLite
# ============================================================
# Copia la DB desde el volumen Docker a un archivo local
# con timestamp. Ideal para ejecutar con cron.
#
# Uso:
#   chmod +x scripts/backup-db.sh
#   ./scripts/backup-db.sh
#
# Cron (backup diario a las 2am):
#   0 2 * * * /ruta/al/proyecto/scripts/backup-db.sh >> /var/log/alfabetia-backup.log 2>&1
# ============================================================
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_FILE="${BACKUP_DIR}/alfabetia_rural_${TIMESTAMP}.db"

mkdir -p "$BACKUP_DIR"

echo "[$(date)] Iniciando backup de la base de datos..."

# Copiar DB desde el contenedor usando sqlite3 .backup
# (método seguro que no requiere detener el servicio)
docker compose exec -T backend sqlite3 /app/runtime/alfabetia_rural.db ".backup '/tmp/backup_${TIMESTAMP}.db'"
docker compose cp "backend:/tmp/backup_${TIMESTAMP}.db" "$BACKUP_FILE"
docker compose exec -T backend rm -f "/tmp/backup_${TIMESTAMP}.db"

SIZE=$(du -sh "$BACKUP_FILE" | cut -f1)
echo "[$(date)] Backup completado: $BACKUP_FILE ($SIZE)"

# Mantener solo los últimos 7 backups
echo "[$(date)] Limpiando backups antiguos (manteniendo 7)..."
ls -t "${BACKUP_DIR}"/alfabetia_rural_*.db 2>/dev/null | tail -n +8 | xargs -r rm -f
echo "[$(date)] Backups disponibles:"
ls -lh "${BACKUP_DIR}"/alfabetia_rural_*.db 2>/dev/null || echo "  (ninguno)"
