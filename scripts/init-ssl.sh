#!/usr/bin/env bash
# ============================================================
# init-ssl.sh – Obtener certificado SSL con Let's Encrypt
# ============================================================
# Uso:
#   chmod +x scripts/init-ssl.sh
#   DOMAIN=tu-dominio.com EMAIL=tu@email.com ./scripts/init-ssl.sh
#
# IMPORTANTE: Este script debe correr DESPUÉS de que el proxy
# esté levantado (sin HTTPS) para que el challenge HTTP funcione.
# ============================================================
set -euo pipefail

DOMAIN="${DOMAIN:-}"
EMAIL="${EMAIL:-}"

[[ -z "$DOMAIN" ]] && { echo "ERROR: Variable DOMAIN no definida."; echo "Uso: DOMAIN=tu-dominio.com EMAIL=tu@email.com ./scripts/init-ssl.sh"; exit 1; }
[[ -z "$EMAIL" ]]  && { echo "ERROR: Variable EMAIL no definida."; exit 1; }

echo "Obteniendo certificado SSL para: $DOMAIN"
echo "Email de notificaciones: $EMAIL"
echo ""

# 1. Arrancar servicios sin SSL primero (con config temporal)
echo "[1/3] Asegurando que el proxy está levantado..."
docker compose up -d proxy

# 2. Obtener certificado
echo "[2/3] Solicitando certificado a Let's Encrypt..."
docker compose run --rm certbot certonly \
    --webroot \
    --webroot-path /var/www/certbot \
    --email "$EMAIL" \
    --agree-tos \
    --no-eff-email \
    -d "$DOMAIN" \
    -d "www.$DOMAIN"

echo ""
echo "[3/3] Certificado obtenido. Ahora:"
echo "  1. Edita nginx-proxy/conf.d/alfabetia.conf:"
echo "     - Reemplaza TU_DOMINIO.COM con: $DOMAIN"
echo "     - Descomenta el bloque HTTPS"
echo "     - Comenta o elimina el bloque HTTP sin SSL"
echo "  2. Reinicia el proxy: docker compose restart proxy"
echo ""
echo "Renovación automática ya configurada vía el servicio 'certbot'."
echo "Actívalo con: docker compose --profile ssl up -d certbot"
