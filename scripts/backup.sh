#!/bin/sh
# build.md 14 step 6: nightly pg_dump. Cron on the VM:  15 2 * * * cd /opt/sonasetu && sh scripts/backup.sh
# Keeps 14 days in ./backups; copy that folder to object storage with your provider's CLI (e.g. `aws s3 sync`).
set -eu
mkdir -p backups
f="backups/sonasetu-$(date +%Y%m%d-%H%M).sql.gz"
docker compose exec -T db pg_dump -U sonasetu sonasetu | gzip > "$f"
find backups -name 'sonasetu-*.sql.gz' -mtime +14 -delete
echo "$f"
