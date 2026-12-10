#!/usr/bin/env bash
# Bazani zaxira nusxadan tiklash: sudo bash deploy/restore.sh backups/markaz-2026-01-01_0300.sql.gz
# DIQQAT: hozirgi bazadagi barcha ma'lumotlar zaxira nusxadagisi bilan almashtiriladi.
set -euo pipefail
cd "$(dirname "$0")/.."
file="${1:?Zaxira fayl yoʻlini yozing}"
read -rp "Hozirgi baza o'chirilib, $file dan tiklanadi. Davom etilsinmi? (ha/yoʻq): " ok
[ "$ok" = "ha" ] || exit 1
docker compose stop app
docker compose exec -T db psql -U markaz -d markaz -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
gunzip -c "$file" | docker compose exec -T db psql -U markaz -d markaz -q
docker compose start app
echo "Tiklandi."
