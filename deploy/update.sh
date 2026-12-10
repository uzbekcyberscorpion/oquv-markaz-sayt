#!/usr/bin/env bash
# GitHub'dagi yangi versiyani serverga o'rnatish: sudo bash deploy/update.sh
set -euo pipefail
cd "$(dirname "$0")/.."
git pull --ff-only
docker compose up -d --build
docker image prune -f >/dev/null
docker compose ps
