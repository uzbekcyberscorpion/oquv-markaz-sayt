#!/usr/bin/env bash
# Yangi Ubuntu/Debian serverga o'rnatish. Loyiha papkasi ichidan ishga tushiring:
#   sudo bash deploy/install.sh
set -euo pipefail
cd "$(dirname "$0")/.."

if [ "$(id -u)" -ne 0 ]; then echo "sudo bilan ishga tushiring: sudo bash deploy/install.sh"; exit 1; fi

if ! command -v docker >/dev/null; then
  echo "==> Docker oʻrnatilmoqda..."
  curl -fsSL https://get.docker.com | sh
fi

if command -v ufw >/dev/null; then
  echo "==> Firewall: 22, 80, 443 portlar ochiladi"
  ufw allow OpenSSH >/dev/null; ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null
  ufw --force enable >/dev/null
fi

if [ ! -f .env ]; then
  echo "==> Sozlamalar (.env) yaratilmoqda"
  read -rp "Domen (masalan markaz.uz). Hali yoʻq boʻlsa Enter bosing: " domain
  read -rsp "Admin panel paroli (kamida 8 belgi): " admin_pw; echo
  if [ ${#admin_pw} -lt 8 ]; then echo "Parol juda qisqa"; exit 1; fi
  if [ -n "$domain" ]; then
    DOMAIN="$domain, www.$domain"; SITE_URL="https://$domain"; COOKIE_SECURE=1
  else
    DOMAIN=":80"; SITE_URL=""; COOKIE_SECURE=0
  fi
  cat > .env <<ENV
DOMAIN=$DOMAIN
SITE_URL=$SITE_URL
COOKIE_SECURE=$COOKIE_SECURE
SECRET_KEY=$(openssl rand -hex 32)
ADMIN_PASSWORD=$admin_pw
POSTGRES_PASSWORD=$(openssl rand -hex 24)
BOT_TOKEN=
CHAT_ID=
BACKUP_KEEP_DAYS=14
ENV
  chmod 600 .env
fi

mkdir -p backups
echo "==> Sayt ishga tushirilmoqda (birinchi marta 2-3 daqiqa)..."
docker compose up -d --build
docker compose ps
echo
echo "Tayyor! Saytni brauzerda oching. Admin panel: /admin/login (login: admin)"
