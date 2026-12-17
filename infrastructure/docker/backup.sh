#!/bin/sh
# Back up the database and uploaded media from a running install (NAS, Linux, macOS).
# Usage: infrastructure/docker/backup.sh [backup-folder]   (default: $BACKUP_DIR or ./backups)
set -eu
cd "$(dirname "$0")/../.."
if [ -z "${BACKUP_DIR:-}" ] && [ -f .env ]; then
  BACKUP_DIR=$(sed -n 's/^BACKUP_DIR=//p' .env | tail -n 1)
fi
case "${BACKUP_DIR:-}" in *:\\*) BACKUP_DIR="" ;; esac   # ignore the Windows example path
dir="${1:-${BACKUP_DIR:-./backups}}"
mkdir -p "$dir"
stamp=$(date +%Y%m%d-%H%M%S)
db="$dir/brewing-$stamp.dump"
media="$dir/brewing-$stamp-media.tar"

[ -n "$(docker compose ps -q db)" ] || { echo "The database container is not running." >&2; exit 1; }
[ -n "$(docker compose ps -q api)" ] || { echo "The API container is not running." >&2; exit 1; }

docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$db.part"
mv "$db.part" "$db"
docker compose exec -T api sh -c 'mkdir -p /var/lib/brewing/media && tar -C /var/lib/brewing/media -cf - .' > "$media.part"
mv "$media.part" "$media"

echo "Database backup: $db"
echo "Media backup:    $media"
