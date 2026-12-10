#!/bin/sh
# Har kuni bazaning zaxira nusxasini /backups ga yozadi, KEEP_DAYS kundan eskilarini o'chiradi.
set -e
while true; do
  file="/backups/markaz-$(date +%Y-%m-%d_%H%M).sql.gz"
  if pg_dump --no-owner | gzip > "$file.tmp"; then
    mv "$file.tmp" "$file"
    echo "Zaxira nusxa: $file"
  else
    rm -f "$file.tmp"
    echo "XATO: zaxira nusxa olinmadi" >&2
  fi
  find /backups -name 'markaz-*.sql.gz' -mtime +"${KEEP_DAYS:-14}" -delete
  sleep 86400
done
